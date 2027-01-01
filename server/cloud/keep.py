"""Sao lưu mỗi ngày ngay trên máy chủ, và khôi phục.

nguoi/<mã>/2027-01-01.db.gz                          sổ của từng người, không kèm khóa AI
nguoi/<mã>/truoc-khoi-phuc-2027-01-01-101500.db.gz   sổ ngay trước mỗi lần khôi phục, giữ ba bản gần nhất
chung/2027-01-01.db.gz                               bot đấu, tin tức, biên bản họp. Giá thì tải lại được nên không kèm
tai-khoan/2027-01-01.db.gz                           tài khoản

File người dùng gửi lên là dữ liệu lạ: chỉ đọc đúng những bảng và cột đã biết, xét từng ô, sai một ô là không nhận cả file và sổ đang có giữ nguyên.
"""
from __future__ import annotations

import gzip
import json
import math
import os
import re
import sqlite3
import threading
import time
import zlib
from datetime import datetime

from core import ledger, sheet, tidy, vault
from core.fmt import APP
from core.lab import Lab
from core.learn import READY
from core.market import now_vn
from core.service import Bad

DAYS, MONTHS, BEFORE = 30, 12, 3              # giữ từng ngày trong 30 bản, rồi mỗi tháng một bản trong một năm
MOST, UNPACKED = 25_000_000, 120_000_000      # file gửi lên, và sau khi giải nén
DAY, NAME = re.compile(r"\d{4}-\d\d-\d\d"), re.compile(r"(?:truoc-khoi-phuc-\d{4}-\d\d-\d\d-\d{6}|\d{4}-\d\d-\d\d)")
NOT_OURS, BROKEN = f"File này không phải bản sao lưu của {APP}.", "Bản sao lưu này bị hỏng, không đọc được."
TURN = threading.BoundedSemaphore(1)          # khôi phục cần nhiều bộ nhớ nên làm từng người một


# ---------- cất ----------

def _open(raw):
    """Mở một cơ sở dữ liệu nằm trong bộ nhớ, không tin bất cứ thứ gì viết trong đó."""
    if not raw.startswith(b"SQLite format 3\0"):
        raise ValueError(NOT_OURS)
    con = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
    con.deserialize(raw[:18] + b"\x01\x01" + raw[20:])      # file chép thẳng từ máy có thể còn ở chế độ WAL, trong bộ nhớ không dùng được
    for k in ("TRUSTED_SCHEMA", "ENABLE_TRIGGER", "ENABLE_VIEW", "DQS_DML", "DQS_DDL"):
        con.setconfig(getattr(sqlite3, "SQLITE_DBCONFIG_" + k), False)
    con.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE, True)
    con.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 5_000_000)
    con.execute("PRAGMA query_only=ON")
    con.execute("PRAGMA cell_size_check=ON")
    end = time.monotonic() + 30
    con.set_progress_handler(lambda: time.monotonic() > end, 100_000)
    return con


def sound(raw):
    """Đọc lại một bản sao xem có lành không. Trả về số lệnh hoặc số tài khoản trong đó."""
    con = _open(raw)
    try:
        if con.execute("PRAGMA quick_check(1)").fetchone()[0] != "ok":
            raise ValueError(BROKEN)
        have = {r[0] for r in con.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
        return con.execute(f"SELECT COUNT(*) FROM {'person' if 'person' in have else 'tx'}").fetchone()[0]
    except sqlite3.DatabaseError:
        raise ValueError(BROKEN)
    finally:
        con.close()


def unpack(raw):
    """Bản sao đã nén hay chưa nén đều nhận."""
    if raw[:2] == b"\x1f\x8b":
        try:
            raw = zlib.decompressobj(31).decompress(raw, UNPACKED + 1)
        except zlib.error:
            raise ValueError(BROKEN)
    if len(raw) > UNPACKED:
        raise ValueError("Bản sao lưu này quá lớn.")
    return raw


def put(folder, name, raw):
    """Nén, ghi xong đọc lại kiểm tra rồi mới đổi sang tên thật, nên file có tên đúng thì luôn là bản lành."""
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / "dang-chep.tmp"
    with open(tmp, "wb") as f:
        f.write(gzip.compress(raw, 6))
        f.flush()
        os.fsync(f.fileno())
    sound(unpack(tmp.read_bytes()))
    os.replace(tmp, folder / f"{name}.db.gz")


def files(folder):
    """{tên: đường dẫn} các bản sao, mới trước."""
    try:
        got = {p.name[:-6]: p for p in folder.iterdir() if p.name.endswith(".db.gz") and NAME.fullmatch(p.name[:-6])}
    except FileNotFoundError:
        return {}
    return dict(sorted(got.items(), key=lambda x: x[0][-17:] if x[0].startswith("t") else x[0], reverse=True))


def thin(folder):
    """Bỏ bớt bản cũ."""
    days, before = [k for k in files(folder) if DAY.fullmatch(k)], [k for k in files(folder) if not DAY.fullmatch(k)]
    months = {}
    for d in days[DAYS:]:
        months[d[:7]] = d            # bản cũ nhất của mỗi tháng
    stay = set(days[:DAYS]) | {months[m] for m in sorted(months, reverse=True)[:MONTHS]} | set(before[:BEFORE])
    for k in set(days + before) - stay:
        (folder / f"{k}.db.gz").unlink(missing_ok=True)


def plain(con, lock):
    """Chép nguyên một cơ sở dữ liệu đang chạy, dùng cho tài khoản."""
    out = sqlite3.connect(":memory:")
    try:
        with lock:
            con.backup(out)
        return out.serialize()
    finally:
        out.close()


class Keep:
    def __init__(self, house, accounts, saves):
        self.house, self.accounts, self.saves = house, accounts, saves
        self.last, self.error, self.count, self.busy = None, None, 0, threading.Lock()

    def folder(self, pid):
        return self.saves / "nguoi" / self.house.folder(pid).name

    def due(self):
        """Mỗi ngày một lần, sau 0 giờ 30 phút. Lỡ giờ vì máy chủ tắt thì làm ngay khi mở lại."""
        n = now_vn()
        return (n.hour, n.minute) >= (0, 30) and n.date().isoformat() not in files(self.saves / "tai-khoan")

    def all(self, skip=()):
        """Sao lưu mọi người, rồi phần chung, cuối cùng là tài khoản. Một sổ lỗi thì những sổ khác vẫn được sao lưu. skip: loại lỗi coi như người đó chưa có gì để cất."""
        if not self.busy.acquire(blocking=False):
            return
        try:
            day, bad, n = now_vn().date().isoformat(), [], 0
            for pid in self.accounts.actives():
                try:
                    with self.house.use(pid) as p:
                        put(self.folder(pid), day, vault.copy(p.db))
                    thin(self.folder(pid))
                    n += 1
                except skip:
                    pass
                except Exception as e:
                    if self.accounts.active(pid):
                        bad.append(type(e).__name__)
            try:
                if self.house.hub.db:
                    put(self.saves / "chung", day, vault.copy(self.house.hub.db))
                    thin(self.saves / "chung")
            except Exception as e:
                bad.append(type(e).__name__)
            put(self.saves / "tai-khoan", day, plain(self.accounts.con, self.accounts.lock))      # ghi sau cùng: có file này nghĩa là cả lượt đã xong
            thin(self.saves / "tai-khoan")
            self.last, self.count, self.error = now_vn().isoformat()[:16], n, f"{len(bad)} phần chưa sao lưu được: {', '.join(sorted(set(bad)))}" if bad else None
        except Exception as e:
            self.error = type(e).__name__
            raise
        finally:
            self.busy.release()

    def mine(self, pid):
        """Các bản sao của một người, cho chính người đó chọn."""
        return [{"id": k, "day": k if DAY.fullmatch(k) else k[16:26], "before": not DAY.fullmatch(k), "size": p.stat().st_size} for k, p in files(self.folder(pid)).items()]

    def read(self, pid, name):
        p = files(self.folder(pid)).get(str(name))
        if not p:
            raise Bad("Không còn bản sao này.")
        return p.read_bytes()

    def restore(self, person, raw):
        """Thay sổ của một người bằng một bản sao, sau khi đã kiểm tra xong và cất sổ đang có. Trả về số lệnh."""
        if not TURN.acquire(timeout=60):
            raise Bad("Máy chủ đang khôi phục sổ của người khác. Thử lại sau ít phút.")
        try:
            rows = check(unpack(raw))
            put(self.folder(person.pid), f"truoc-khoi-phuc-{now_vn():%Y-%m-%d-%H%M%S}", vault.copy(person.db))
            write(person.db, rows)
            thin(self.folder(person.pid))
        except ValueError as e:
            raise Bad(str(e))
        finally:
            TURN.release()
        person.prepare()
        person.guard.changed()
        person.hub.live.fresh()
        return len(rows["tx"])


# ---------- xét từng ô của file lạ ----------

def text(most, rx=None, need=False):
    rx = rx and re.compile(rx)
    return lambda v: not need if v is None else isinstance(v, str) and len(v) <= most and (not rx or bool(rx.fullmatch(v)))


def number(low=0.0, need=False):
    return lambda v: not need if v is None else isinstance(v, (int, float)) and math.isfinite(v) and low <= v <= 1e18


def moment(need=False):
    """Ngày, có thể kèm giờ. Phần mềm tính toán trên các ô này nên phải là ngày có thật."""
    def f(v):
        if v is None:
            return not need
        try:
            return isinstance(v, str) and bool(re.fullmatch(r"\d{4}-\d\d-\d\d(T\d\d:\d\d(:\d\d)?(\+07:00)?)?", v)) and 1990 <= datetime.fromisoformat(v).year <= 2100
        except ValueError:
            return False
    return f


def packed(shape, most):
    """Ô chứa JSON có đúng khuôn."""
    def f(v):
        if v is None:
            return True
        try:
            return isinstance(v, str) and len(v) <= most and fits(json.loads(v), shape)
        except (ValueError, RecursionError):
            return False
    return f


def fits(v, shape):
    """shape: một hàm, [khuôn của từng phần tử], hoặc {khóa: khuôn}. Khóa có dấu ? thì được thiếu, khóa * là mọi khóa còn lại."""
    if callable(shape):
        return bool(shape(v))
    if isinstance(shape, list):
        return isinstance(v, list) and len(v) <= 5000 and all(fits(x, shape[0]) for x in v)
    if not isinstance(v, dict) or len(v) > 200:
        return False
    rest = set(v) - {k.rstrip("?") for k in shape}
    return all(fits(v[k.rstrip("?")], s) if k.rstrip("?") in v else k.endswith("?") for k, s in shape.items() if k != "*") and (not rest or "*" in shape and all(len(k) <= 200 and fits(v[k], shape["*"]) for k in rest))


def loose(v, deep=7):
    """Nội dung chỉ để đọc lại, như lời bot: số, chữ, danh sách, không quá sâu."""
    if v is None or isinstance(v, (bool, str)):
        return True
    if isinstance(v, (int, float)):
        return math.isfinite(v)
    return deep > 0 and all(loose(x, deep - 1) for x in (v.values() if isinstance(v, dict) else v))


SYMBOL, MARKET = r"[A-Z0-9]{1,20}", r"(vn|crypto)(\.paper(#\d{1,6})?)?"
LINES = [text(4000)]
PAIRS = [lambda p: isinstance(p, list) and len(p) == 2 and all(isinstance(x, str) for x in p)]


def _verdict(v):
    """Kết luận của hội đồng bot, đủ những ô mà trang Phân tích đọc. Bản đã dọn (slim) thì chỉ còn điểm của từng bot."""
    after = lambda x: isinstance(x, dict) and all(re.fullmatch(r"[0-9]{1,3}", k) and (g is None or fits(g, [number(-1e9, True)]) and len(g) == 2) for k, g in x.items())
    if isinstance(v, dict) and v.get("slim"):
        return fits(v, {"bots": {"*": {"stance?": text(20), "*": loose}}, "after?": after, "*": loose})
    return fits(v, {"bots": {"*": {"stance?": text(20), "points": LINES, "odd?": LINES, "*": loose}}, "names": {"*": text(200)}, "after?": after, "sides?": PAIRS, "*": loose,
                    "final": {"call?": text(20), "brief?": text(20_000), **{k: LINES for k in ("why?", "wrong?", "do?", "odd?")}, "*": loose}})


TABLES = {      # bảng: (số dòng tối đa, {cột: cách xét})
    "tx": (50_000, {"id": number(1, True), "market": text(40, MARKET, True), "kind": text(10, "|".join(sheet.KINDS), True), "symbol": text(20, SYMBOL), "ts": moment(True), **{k: number() for k in ("qty", "price", "amount", "fee", "tax", "stop", "target")},
                    "tag": text(200), "note": text(2000), "demo": number()}),
    "plan": (5000, {"market": text(40, MARKET, True), "symbol": text(20, SYMBOL, True), "stop": number(), "target": number()}),
    "watch": (1000, {"market": text(6, "vn|crypto", True), "symbol": text(20, SYMBOL, True), "pos": number(-1e9)}),
    "alert": (2000, {"id": number(1, True), "market": text(6, "vn|crypto", True), "symbol": text(20, SYMBOL, True), "op": text(2, ">=|<=", True), "price": number(0, True), "made": moment(), "hit": moment()}),
    "seen": (5000, {"market": text(6, "vn|crypto", True), "symbol": text(20, SYMBOL, True), "at": number(0, True)}),
    "log": (200_000, {"id": number(1, True), "market": text(40, MARKET, True), "at": moment(True), "kind": text(20, "[a-z-]+", True), "symbol": text(20, SYMBOL), "text": text(2000), "change": number(-1e18), "free": number(-1e18), "body": packed({"stop?": number(), "*": loose}, 20_000), "key": text(200)}),
    "orders": (20_000, {"id": number(1, True), "market": text(40, MARKET, True), "made": moment(True), "kind": text(4, "buy|sell", True), "symbol": text(20, SYMBOL, True), **{k: number() for k in ("qty", "near", "stop", "target", "noon", "hold", "price", "tx")}, "tag": text(200), "note": text(2000),
                        "day": moment(), "state": text(10, "wait|fill|done|cancel|fail", True), "done": moment(), "change": number(-1e18), "why": text(2000)}),
    "round": (5000, {"id": number(1, True), "market": text(6, "vn|crypto", True), "at": moment(True), "symbol": text(20, SYMBOL), "mins": number(), **{k: number(-1e18) for k in ("fee", "ret", "hold")}, "rank": number(), "trades": number(),
                     "path": packed([[number()]], 200_000), "acts": packed([[number(-1)]], 200_000)}),
    "chat": (5000, {"id": number(1, True), "market": text(20, r"(vn|crypto)\.(real|paper)", True), "role": text(10, "user|assistant", True), "text": text(100_000), "at": moment(), "extra": packed({"used?": LINES, "odd?": LINES, "*": loose}, 20_000)}),
    "verdict": (5000, {"id": number(1, True), "market": text(6, "vn|crypto", True), "symbol": text(20, SYMBOL, True), "at": moment(True), "price": number(), "call": text(20), "model": text(200),
                       "body": lambda v: v is not None and packed(_verdict, 200_000)(v)}),
}
NEED = {"tx", "plan", "setting", "watch"}      # thiếu một trong các bảng này thì không phải sổ của phần mềm


def _conf(v):
    tops = {"fee_buy": 5, "fee_sell": 5, "tax_sell": 5, "risk": 100, "max_weight": 100, "max_risk": 100}
    return isinstance(v, dict) and set(v) <= set(tops) and all(number()(x) and x is not None and x <= tops[k] and (x > 0 or k in ("fee_buy", "fee_sell", "tax_sell")) for k, x in v.items())


def _tabs(v):
    def code(s):
        if not re.fullmatch(SYMBOL, str(s)):
            raise ValueError("mã")
        return s
    try:
        tidy.tabs(v, code)
        return True
    except (ValueError, TypeError, KeyError, AttributeError):
        return False


def _saved(v):
    try:
        return isinstance(v, list) and len(v) <= 30 and all(Lab.tidy(x) for x in v)
    except (Bad, AttributeError, TypeError, ValueError, KeyError):
        return False


NOTE = {"at": text(40, need=True), "model?": text(200), "text?": text(50_000), "odd?": LINES, "parts?": PAIRS}
SETTINGS = (      # (khóa, cách xét). Khóa nào không có ở đây thì bỏ qua: kết nối AI, điện thoại, sao lưu của máy cá nhân
    (r"conf\.(vn|crypto)(\.paper)?", _conf), (r"tabs\.(vn|crypto)", _tabs), (r"seeded\.(vn|crypto)", lambda v: v == 1), (r"hoc", [text(20, "|".join(READY) + r"|bai-\d", True)]), (r"lab\.saved", _saved), (r"daily\.conf", {"on?": lambda v: isinstance(v, bool)}),
    (r"rounds\.(vn|crypto)", [{"n": number(1, True), "from": moment(True), "to": moment(True), "start": number(-1e18, True), "end": number(-1e18, True), "trades": number(0, True)}]), (r"brief\.(vn|crypto)\.(real|paper)", NOTE), (r"outlook\.(vn|crypto)", {**NOTE, "parts": PAIRS}),
    (r"daily", [{"slot": text(5, "sang|chieu", True), "day": moment(True), "at": moment(True), "name": text(60, need=True), "data": [lambda x: isinstance(x, list) and len(x) == 2 and isinstance(x[0], str) and fits(x[1], LINES)], "parts": lambda v: v is None or fits(v, PAIRS), "model": text(200), "odd": LINES}]),
    (r"tidy", {"last": moment(), "n?": number(), "freed?": number()}),
)


def check(raw):
    """Đọc và xét cả file. Trả về {bảng: các dòng} sẵn sàng ghi, hoặc ValueError kèm câu nói rõ."""
    con = _open(raw)
    try:
        if con.execute("PRAGMA quick_check(1)").fetchone()[0] != "ok":
            raise ValueError(BROKEN)
        kinds = {n: (t, (sql or "").lstrip()[:20].upper()) for n, t, sql in con.execute("SELECT name, type, sql FROM sqlite_schema WHERE type IN ('table','view')")}
        have = {n for n, (t, sql) in kinds.items() if t == "table" and not sql.startswith("CREATE VIRTUAL")}
        if not NEED <= have:
            raise ValueError(NOT_OURS)
        out = {t: _read(con, t, most, cols) if t in have else [] for t, (most, cols) in TABLES.items()}
        out["setting"] = _settings(con)
    except sqlite3.DatabaseError:
        raise ValueError(BROKEN)
    finally:
        con.close()
    for m in ("vn", "crypto", "vn.paper", "crypto.paper"):
        txs = sorted((r for r in out["tx"] if r["market"] == m), key=lambda r: (r["ts"], r["id"]))
        try:
            ledger.build(txs, m.split(".")[0])
        except ledger.LedgerError as e:
            raise ValueError(f"Các lệnh trong bản sao này không khớp nhau. {e}")
        except (TypeError, KeyError, ZeroDivisionError, OverflowError):
            raise ValueError("Bản sao này có lệnh thiếu số liệu nên không dùng được.")
    return out


def _read(con, table, most, cols):
    have = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
    names = [c for c in cols if c in have]
    rows = []
    for got in con.execute(f"SELECT {','.join(names)} FROM {table}"):
        r = dict(zip(names, got))
        if ".bot." in str(r.get("market")):      # bot đấu trên máy cá nhân, bản web có cuộc đấu chung
            continue
        for c, ok in cols.items():
            if not ok(r.get(c)):
                raise ValueError(f"Bản sao này có dữ liệu không đúng ở bảng {table}, ô {c}, nên không dùng được. Sổ của bạn vẫn giữ nguyên.")
        rows.append(r)
        if len(rows) > most:
            raise ValueError(f"Bản sao này có quá nhiều dòng ở bảng {table}, tối đa {most}.")
    return rows


def _settings(con):
    rows = []
    for key, value in con.execute("SELECT key, value FROM setting"):
        ok = next((f for rx, f in SETTINGS if re.fullmatch(rx, str(key))), None)
        if not ok:
            continue
        if not packed(ok, 1_000_000)(value) or value is None:
            raise ValueError(f"Bản sao này có cài đặt không đúng ({key}), nên không dùng được. Sổ của bạn vẫn giữ nguyên.")
        rows.append({"key": key, "value": value})
    return rows


def write(db, rows):
    """Thay hết trong một lần ghi: hỏng giữa chừng thì sổ cũ còn nguyên."""
    with db.lock:
        db.con.execute("BEGIN IMMEDIATE")
        try:
            for t in TABLES:
                db.con.execute(f"DELETE FROM {t}")
            for (key,) in db.con.execute("SELECT key FROM setting").fetchall():
                if any(re.fullmatch(rx, key) for rx, _ in SETTINGS):
                    db.con.execute("DELETE FROM setting WHERE key=?", (key,))
            for t, got in rows.items():
                if got:
                    cols = list(got[0])
                    db.con.executemany(f"INSERT INTO {t}({','.join(cols)}) VALUES({','.join('?' * len(cols))})", ([r[c] for c in cols] for r in got))
            db.con.execute("COMMIT")
        except sqlite3.IntegrityError:
            db.con.execute("ROLLBACK")
            raise ValueError("Bản sao này có dòng bị trùng nên không dùng được. Sổ của bạn vẫn giữ nguyên.")
        except BaseException:
            db.con.execute("ROLLBACK")
            raise
