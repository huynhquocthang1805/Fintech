"""Dọn dữ liệu: mã chỉ ghé xem mà quá 14 ngày không mở lại thì xóa khỏi máy, để sổ dùng nhiều năm vẫn nhẹ.

Không bao giờ đụng tới lệnh, tiền và nhật ký. Mọi thứ của mã từng mua hoặc bán (sổ thật, luyện tập, bot đấu), đang chờ khớp, có dừng lỗ, có cảnh báo,
đang theo dõi hoặc nằm trong tab riêng ở Bảng giá thì giữ nguyên.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
from datetime import datetime

from .market import INDEX, VN_TZ, now_vn

DAYS = 14
OLD = 60 * 86400        # bản lưu chung không ai lấy lại trong chừng này giây thì coi như không còn dùng
CHAT = 400              # số tin nhắn giữ lại trong mỗi cuộc trò chuyện với trợ lý
MARKETS = ("vn", "crypto")
EACH = ("news", "ratios", "foreigns", "proprietary_trading")        # bản lưu của riêng từng cổ phiếu, khóa dạng tên.MÃ


def owner(key):
    """(thị trường, mã) của một bản lưu, None nếu là dữ liệu dùng chung."""
    p = key.split(".")
    if p[0] == "bars" and len(p) == 4 and p[2] not in INDEX.values():
        return p[1], p[2]
    return ("vn", p[1]) if p[0] in EACH and len(p) == 2 else None


def kept(db, market):
    """Các mã không bao giờ dọn."""
    a, b = market, market + ".%"
    out = set()
    for sql in ("tx WHERE", "plan WHERE", "orders WHERE state IN ('wait','done') AND"):
        out |= {r["symbol"] for r in db.all(f"SELECT DISTINCT symbol FROM {sql} (market=? OR market LIKE ?)", a, b)}
    for t in ("watch", "alert"):
        out |= {r["symbol"] for r in db.all(f"SELECT DISTINCT symbol FROM {t} WHERE market=?", a)}
    for t in db.get(f"tabs.{market}") or []:
        out |= set(t.get("list") or [])
    for orders in ((db.get("arena") or {}).get("wait") or {}).values() if market == "vn" else ():
        out |= {o.get("symbol") for o in orders}
    return out - {None}


def traded(db, market):
    """Mã từng thật sự mua hoặc bán ở bất kỳ tài khoản nào."""
    return {r["symbol"] for r in db.all("SELECT DISTINCT symbol FROM tx WHERE (market=? OR market LIKE ?) AND symbol IS NOT NULL", market, market + ".%")}


def start(db):
    """Bản cũ chưa ghi lại đã xem mã nào, nên lần đầu lấy theo những mã đang có lịch sử giá lưu trên máy."""
    if db.get("tidy") is not None:
        return
    for r in db.all("SELECT key, at FROM cache WHERE key LIKE 'bars.%.1d'"):
        who = owner(r["key"])
        if who and who[1] not in kept(db, who[0]):
            db.run("INSERT OR IGNORE INTO seen VALUES(?,?,?)", *who, r["at"])
    for s in db.get("ml.extra") or []:
        db.run("INSERT OR IGNORE INTO seen VALUES('vn',?,?)", s, time.time())
    db.put("tidy", {"last": None})


def mark(db, market, symbol):
    """Vừa mở xem một mã."""
    db.run("INSERT INTO seen VALUES(?,?,?) ON CONFLICT(market,symbol) DO UPDATE SET at=excluded.at", market, symbol, time.time())


def seen(db, market):
    """Mã đã xem trong 14 ngày, mới xem đứng trước. Mã từng mua bán thì ở lại dù đã lâu không xem."""
    edge, stay = time.time() - DAYS * 86400, traded(db, market)
    return [r["symbol"] for r in db.all("SELECT symbol, at FROM seen WHERE market=? ORDER BY at DESC", market) if r["at"] >= edge or r["symbol"] in stay]


def slim(body):
    """Kết luận cũ của hội đồng bot: bỏ phần chữ, giữ đủ để bảng điểm đúng sai vẫn tính."""
    b = json.loads(body)
    return b if b.get("slim") else {"slim": 1, "rule": b.get("rule"), "bots": {k: {"stance": v.get("stance")} for k, v in (b.get("bots") or {}).items()}}


def when(at):
    t = datetime.fromisoformat(at)
    return (t if t.tzinfo else t.replace(tzinfo=VN_TZ)).timestamp()


def sweep(db, mk=None, days=DAYS, also=None):
    """Dọn một lượt. Trả về bản tóm tắt cho trang Cài đặt. also(thị trường): mã của những sổ khác cũng đang dùng kho giá này."""
    now = time.time()
    edge, gone, freed = now - days * 86400, set(), 0
    keep = {m: kept(db, m) | (also(m) if also else set()) for m in MARKETS}
    last = {(r["market"], r["symbol"]): r["at"] for r in db.all("SELECT * FROM seen")}

    def dead(m, s, at):
        return m in keep and s not in keep[m] and last.get((m, s), at) < edge
    drop = []
    for r in db.all("SELECT key, at, length(body) AS n FROM cache"):
        who = owner(r["key"])
        if dead(*who, r["at"]) if who else r["at"] < now - OLD:
            drop.append(r)
            if who:
                gone.add(who)
    for r in drop:
        db.run("DELETE FROM cache WHERE key=?", r["key"])
        freed += r["n"] or 0
        if mk:
            mk.memo.pop(r["key"], None)
    for r in db.all("SELECT id, market, symbol, at, body FROM verdict"):
        if dead(r["market"], r["symbol"], when(r["at"])):
            short = json.dumps(slim(r["body"]), ensure_ascii=False)
            if len(short) < len(r["body"]):
                db.run("UPDATE verdict SET body=? WHERE id=?", short, r["id"])
                freed += len(r["body"]) - len(short)
                gone.add((r["market"], r["symbol"]))
    for (m, s), at in last.items():
        if dead(m, s, at):
            db.run("DELETE FROM seen WHERE market=? AND symbol=?", m, s)
            if s not in INDEX.values():
                gone.add((m, s))
    extra = db.get("ml.extra") or []
    left = [s for s in extra if not dead("vn", s, 0)]
    if len(left) < len(extra):
        db.put("ml.extra", left)
    for r in db.all("SELECT market, COUNT(*) AS n FROM chat GROUP BY market HAVING n > ?", CHAT):
        db.run("DELETE FROM chat WHERE market=? AND id NOT IN (SELECT id FROM chat WHERE market=? ORDER BY id DESC LIMIT ?)", r["market"], r["market"], CHAT)
    freed += minutes(db)
    shrink(db)
    db.put("tidy", {"last": now_vn().isoformat()[:16], "n": len(gone), "freed": freed})
    return about(db)


def minutes(db, leave=60):
    """Biên bản họp thị trường ngoài sáu mươi lần gần nhất: chỉ giữ các con số dùng để chấm điểm."""
    if not db.all("SELECT 1 FROM sqlite_master WHERE type='table' AND name='forum'"):
        return 0
    freed = 0
    for r in db.all("SELECT id, body FROM forum WHERE length(body) > 2500 ORDER BY day DESC, mode='ai' DESC, id DESC LIMIT -1 OFFSET ?", leave):
        b = json.loads(r["body"])
        short = json.dumps({"slim": 1, "day": b.get("day"), "final": {k: b["final"].get(k) for k in ("call", "p", "said")}, "bots": {k: {x: v.get(x) for x in ("p", "said")} for k, v in b["bots"].items()}, "fan": b.get("fan")}, ensure_ascii=False)
        if len(short) < len(r["body"]):
            db.run("UPDATE forum SET body=? WHERE id=?", short, r["id"])
            freed += len(r["body"]) - len(short)
    return freed


def shrink(db):
    """Trả chỗ trống trong file dữ liệu về cho ổ đĩa, chỉ khi đáng công."""
    free, page, count = (list(db.all(f"PRAGMA {k}")[0].values())[0] for k in ("freelist_count", "page_size", "page_count"))
    if free * page > 2_000_000 or free > count * 0.3:
        try:
            with db.lock:
                db.run("VACUUM")
                db.run("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
        except sqlite3.OperationalError:      # đang có việc khác đọc dở, để hôm sau
            pass


def due(db):
    """Mỗi ngày một lần."""
    return ((db.get("tidy") or {}).get("last") or "")[:10] < now_vn().date().isoformat()


def about(db):
    t, size = db.get("tidy") or {}, 0
    for f in db.path.parent.iterdir():
        try:
            size += f.stat().st_size if f.is_file() else 0
        except OSError:
            pass
    free = [r for m in MARKETS for stay in [kept(db, m)] for r in db.all("SELECT symbol FROM seen WHERE market=?", m) if r["symbol"] not in stay]
    return {"days": DAYS, "last": t.get("last"), "n": t.get("n") or 0, "freed": t.get("freed") or 0, "size": size, "waiting": len(free)}


# ---------- các tab ở Bảng giá ----------

ID, COL = re.compile(r"^[a-z0-9-]{1,24}$"), re.compile(r"^[a-z0-9_]{1,12}$")


def tabs(rows, code):
    """Kiểm lại bộ tab trang gửi lên. code: hàm đổi chữ thành mã có thật, mã sai thì tự báo. Sai khuôn thì ném ValueError kèm câu nói rõ."""
    if not isinstance(rows, list) or len(rows) > 60:
        raise ValueError("Nhiều tab quá, tối đa 60 tab.")
    out, ids = [], set()
    for t in rows:
        if not isinstance(t, dict) or not ID.match(str(t.get("id") or "")) or t["id"] in ids:
            raise ValueError("Bộ tab gửi lên chưa đúng.")
        ids.add(t["id"])
        x = {"id": t["id"], "off": bool(t.get("off")), "name": " ".join(str(t.get("name") or "").split())[:40]}
        if isinstance(t.get("list"), list):
            x["list"] = list(dict.fromkeys(code(s) for s in t["list"][:300]))
        elif isinstance(t.get("when"), list):
            x["when"] = []
            for c in t["when"][:8]:
                k, op, v = c if isinstance(c, list) and len(c) == 3 else (None, None, None)
                if not COL.match(str(k or "")) or op not in (">=", "<=", "=") or (op != "=" and (isinstance(v, bool) or not isinstance(v, (int, float)) or abs(v) > 1e12)):
                    raise ValueError("Có điều kiện chưa đúng.")
                x["when"].append([k, op, str(v)[:60] if op == "=" else v])
            if not x["when"]:
                raise ValueError("Tab theo điều kiện cần ít nhất một điều kiện.")
        out.append(x)
    return out
