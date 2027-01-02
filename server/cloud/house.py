"""Phần chung và sổ của từng người trên bản web.

chung/du-lieu.db         giá, tin tức, bảng chấm điểm, bot đấu: một bản cho mọi người
nguoi/<mã>/du-lieu.db    sổ của một người: lệnh, tiền, theo dõi, cảnh báo, chat, cài đặt, khóa AI đã mã hóa
tai-khoan.db             xem accounts.py
"""
from __future__ import annotations

import os
import re
import shutil
import sqlite3
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

from core import llm
from core.db import DB
from core.info import kept
from core.lab import Past
from core.market import COINS, Market, NotFound, Offline
from core.people import Person, Shared

from . import net, quiet
from .limits import Limits

PID = re.compile(r"[0-9a-f]{16}")
CODE = {"vn": re.compile(r"[A-Z0-9]{3,8}"), "crypto": re.compile(r"[A-Z0-9]{1,15}(USDT|USDC)")}
BOARDS = ("VNINDEX", "VN30", "HNX", "UPCOM")
ERASED = "da-xoa.txt"       # mã của các tài khoản đã xóa, nằm trong thư mục sao lưu
FULL = 100_000_000          # sổ của một người lớn hơn mức này thì không ghi thêm được, để một người không làm đầy ổ đĩa của mọi người
STRANGE = (40, 60)          # cả máy chủ mỗi phút tra tối đa chừng này mã chưa từng gặp, kẻo nguồn giá chặn máy chủ
SAME = 60                   # bức tranh chung của thị trường dùng lại trong chừng này giây
REST = 30                   # nguồn vừa hỏng thì chừng này giây sau mới hỏi lại


# ---------- giá dùng chung ----------

class Shelf:
    """Kho tạm có mức trần: đầy thì bỏ món lâu nhất không ai dùng."""

    def __init__(self, most):
        self.most, self.rows, self.lock = most, OrderedDict(), threading.RLock()

    def get(self, key, default=None):
        with self.lock:
            if key not in self.rows:
                return default
            self.rows.move_to_end(key)
            return self.rows[key]

    def __setitem__(self, key, value):
        with self.lock:
            self.rows[key] = value
            self.rows.move_to_end(key)
            while len(self.rows) > self.most:
                self.rows.popitem(last=False)

    def setdefault(self, key, value):
        with self.lock:
            if key not in self.rows:
                self[key] = value
            return self.get(key)

    def pop(self, key, default=None):
        with self.lock:
            return self.rows.pop(key, default)

    def __len__(self):
        return len(self.rows)


class Stall(Market):
    """Giá cho nhiều người: kho trong bộ nhớ có mức trần, mã không có thật thì từ chối ngay chứ không đem đi hỏi nguồn."""

    def __init__(self, db, bars=400, signs=700):
        super().__init__(db)
        self.pool = ThreadPoolExecutor(12)
        self.memo, self.signed, self.locks, self.none = Shelf(bars), Shelf(signs), Shelf(4000), Shelf(4000)
        self.good, self.tries, self.books = set(), Limits(), {"crypto": (None, {k + "USDT": {"s": k + "USDT", "n": v, "x": ""} for k, v in COINS.items()})}

    def book(self, market):
        """{mã: tên, sàn} của mọi mã niêm yết."""
        if market == "vn":
            rows = self.symbols("vn")
            if self.books.get("vn", (None,))[0] is not rows:
                self.books["vn"] = (rows, {r["s"]: r for r in rows})
        return self.books[market][1]

    def info(self, market, symbol):
        return self.book(market).get(symbol) or {"s": symbol, "n": "", "x": ""}

    def known(self, market, symbols):
        """Chỉ giữ những mã chắc chắn có thật: có tên trong danh sách, hoặc từng lấy được lịch sử giá."""
        book, coins = self.book(market), self.feed.board.coin_memo[1] if market == "crypto" and self.feed else ()
        return [s for s in dict.fromkeys(symbols) if s in book or (market, s) in self.good or s in coins or (market == "vn" and s in BOARDS) or self._kept(market, s)]

    def _kept(self, market, s):
        if not isinstance(s, str) or not CODE[market].fullmatch(s) or self.none.get((market, s), 0) > time.time() or not self.db.all("SELECT 1 FROM cache WHERE key=?", f"bars.{market}.{s}.1d"):
            return False
        self.good.add((market, s))
        return True

    def bars(self, market, symbol, tf="1d"):
        if not isinstance(symbol, str) or not CODE[market].fullmatch(symbol) or self.none.get((market, symbol), 0) > time.time():
            raise NotFound(symbol)
        sure = self.known(market, [symbol])
        if not sure and self.tries.take("lạ", *STRANGE):
            raise Offline("đang phải tra quá nhiều mã lạ")
        try:
            got = super().bars(market, symbol, tf)
        except NotFound:
            self.none[market, symbol] = time.time() + (300 if sure else 3600)
            raise
        self.good.add((market, symbol))
        return got

    def many(self, market, symbols, tf="1d"):
        """Chia từng lô nhỏ, để người có danh sách dài không chiếm hết lượt của người khác."""
        names = list(dict.fromkeys(symbols))
        sure = set(self.known(market, names))
        todo, out = [s for s in names if s in sure] + [s for s in names if s not in sure][:20], {}
        for k in range(0, len(todo), 12):
            out.update(super().many(market, todo[k:k + 12], tf))
        return {s: out[s] for s in names if s in out}

    def quotes(self, market, symbols, ttl=None):
        return super().quotes(market, self.known(market, symbols), ttl)


# ---------- kết nối AI ----------

class Silent(llm.Settings):
    """Phòng họp và bot đấu trên bản web không có khóa AI nào: không bao giờ dùng khóa của một người cho việc chung."""

    def load(self, role="main"):
        return None


class Keys(llm.Settings):
    """Kết nối AI của một người. Khóa mã hóa bằng khóa bí mật của máy chủ, gắn với đúng người, đúng dịch vụ và đúng địa chỉ."""
    providers = {k: v for k, v in llm.PROVIDERS.items() if k != "ollama"}
    providers["other"] = {**providers["other"], "note": "Bất kỳ dịch vụ nào theo chuẩn OpenAI có địa chỉ https công khai, ví dụ Groq hoặc DeepSeek."}

    def __init__(self, db, pid, safe):
        super().__init__(db)
        self.pid, self.safe = pid, safe

    def seal(self, key, provider, host):
        return self.safe.seal(key, self.pid, provider, host)

    def unseal(self, stored, provider, host):
        return self.safe.unseal(stored, self.pid, provider, host)

    def renew(self):
        """Máy chủ vừa đổi khóa bí mật: mở bằng khóa cũ, cất lại bằng khóa mới."""
        for r in self.db.all("SELECT key FROM setting WHERE key LIKE 'ai.key.%'"):
            k, provider = self.db.get(r["key"]) or {}, r["key"][7:]
            key = self.unseal(k["sealed"], provider, k.get("host") or "") if self.safe.old(k.get("sealed")) else ""
            if key:
                self.db.put(r["key"], {**k, "sealed": self.seal(key, provider, k["host"])})

    def draft(self, raw):
        for k, most in (("base", 300), ("key", 1000), ("model", 200)):
            if len(str(raw.get(k) or "")) > most:
                raise llm.LLMError("Có ô nhập quá dài.")
        if not isinstance(raw.get("provider"), str):
            raise llm.LLMError("Chọn một dịch vụ AI.")
        if raw["provider"] == "other" and not str(raw.get("base") or "").strip().startswith("https://"):
            raise llm.LLMError("Nhập địa chỉ dịch vụ, bắt đầu bằng https://, ví dụ https://api.groq.com/openai/v1")
        cfg = super().draft(raw)
        net.check(cfg["base"])
        return cfg


# ---------- phần chung ----------

class Turns:
    """Nhiều người cùng cần một thứ thì một người làm, những người khác đợi rồi dùng chung. Đợi quá lâu thì thôi, tự làm."""

    def __init__(self, wait=40):
        self.wait, self.locks = wait, Shelf(4000)

    @contextmanager
    def __call__(self, key):
        lock = self.locks.setdefault(key, threading.RLock())
        held = lock.acquire(timeout=self.wait)
        try:
            yield
        finally:
            if held:
                lock.release()


class Hub(Shared):
    """Phần chung của bản web. Lúc 8:30 và 15:12 bản tin của mọi người được viết cùng một lượt, nên số liệu giống nhau cho mọi người chỉ được tính hoặc hỏi nguồn một lần."""

    def __init__(self, db, market=None):
        super().__init__(db, Silent(db), market or Stall(db))
        ml, view, info, press, board = self.minds.ml, self.minds.view, self.minds.info, self.minds.press, self.minds.board
        self.turn, self.seen, self.bad = Turns(), {}, Shelf(4000)
        table, self._build, self._press, self._board, self._wanted = ml.table, view.build, press._keep, board.live, self.live.wanted
        ml.table = lambda want=None: table()      # một người mở mã chưa được chấm thì không bắt cả máy chủ chấm lại
        view.build, info._keep, press._keep, board.live, self.live.wanted = self.picture, self.figures, self.flow, self.prices, self.wanted
        info.pool, press.pool = ThreadPoolExecutor(12), ThreadPoolExecutor(16)      # toàn việc đợi nguồn trả lời, nhiều người cùng mở trang phân tích thì 8 luồng phải xếp hàng
        press.most, self.live.tapes = 300, 60      # nhiều người thì nhiều mã được xem cùng lúc

    def _fresh(self, market):
        at, got = self.seen.get(market, (0, None))
        return got if got and time.monotonic() - at < (3 if got.get("busy") else SAME) else None

    def picture(self, market, book=None):
        """Bức tranh chung của thị trường, xem outlook.py. Nó không dính tới sổ của ai, và ai cũng nhận cùng một bản nên chỉ được đọc."""
        got = self._fresh(market)
        if not got:
            with self.turn(("xu hướng", market)):
                got = self._fresh(market)
                if not got:
                    got = self._build(market, "real")
                    self.seen[market] = time.monotonic(), got
        return got

    def figures(self, key, ttl, load):
        """Số liệu lấy từ nguồn ngoài, xem info.py. Nguồn đang hỏng thì mọi người dùng bản cũ, không thay nhau đứng đợi."""
        at, body = self.db.cached(key)
        if body is not None and time.time() - at < ttl:
            return body

        def once():
            if self.bad.get(key, 0) > time.time():
                raise Offline(key)
            try:
                return load()
            except Exception:
                self.bad[key] = time.time() + REST
                raise
        with self.turn(key):
            return kept(self.db, key, ttl, once)

    def flow(self, key, *how):
        """Sức mua bán của một mã, xem pressure.py: nhiều người cùng xem một mã thì nguồn chỉ bị hỏi một lần."""
        with self.turn(("sức mua", key)):
            return self._press(key, *how)

    def prices(self):
        """Bảng giá cả thị trường. Đang có người đi lấy bản mới thì những người khác dùng bản đang có, khỏi đứng đợi vài giây."""
        board = self.minds.board
        at, rows, *_ = got = board.live_memo
        return got if rows and time.time() - at < 900 and board.live_lock.locked() else self._board()

    def wanted(self, m):
        """Trong phiên luôn nhận giá của cả thị trường. Nếu đợi có người mở bảng giá mới xin thêm 1.600 mã thì mỗi lần như vậy giá của mọi người đứng lại vài giây."""
        return self._wanted(m) | ({r["s"] for r in self.market.symbols("vn")} if m == "vn" and self.live.mode["vn"] == "live" else set())

    def core(self, m):
        """Gắn mã cho tin tức chỉ theo nhóm mã lớn. Theo cả mã người dùng đang giữ thì nhìn tin là đoán được ai đó giữ gì."""
        return self.big if m == "vn" else set(COINS)


# ---------- sổ của từng người ----------

class Gone(Exception):
    """Tài khoản này không còn được dùng."""


class Seat:
    """Sổ đang mở của một người. n: số yêu cầu đang dùng sổ, về 0 mới được đóng file."""

    def __init__(self, person):
        self.person, self.n, self.shut = person, 0, False


class House:
    """Mở, đóng và xóa sổ của từng người. Mỗi lúc một người chỉ có một bản sổ đang mở, nhờ vậy cảnh báo, dừng lỗ và lệnh chờ chạy đúng một lần."""

    def __init__(self, conf, accounts, safe, market=None):
        self.conf, self.accounts, self.safe = conf, accounts, safe
        (conf.data / "nguoi").mkdir(parents=True, exist_ok=True)
        (conf.data / "chung").mkdir(exist_ok=True)
        self.hub = Hub(DB(conf.data / "chung" / "du-lieu.db"), market)
        self.past = Past(self.hub.market, self.hub.minds.board, conf.data / "chung" / "lich-su-dai.npz")
        self.seats, self.turns, self.change, self.bad = {}, {}, threading.Condition(), {}

    def folder(self, pid):
        if not PID.fullmatch(pid):
            raise ValueError("mã tài khoản")
        return self.conf.data / "nguoi" / pid

    def _turn(self, pid):
        """Mỗi người một khóa: mở, đóng và xóa sổ của cùng một người không bao giờ chạy chồng lên nhau."""
        with self.change:
            return self.turns.setdefault(pid, threading.RLock())

    def open(self, pid):
        """Sổ của một người, chưa mở thì mở. Chỉ mở cho tài khoản đang được dùng."""
        seat = self.seats.get(pid)
        if seat and not seat.shut:
            return seat
        with self._turn(pid):
            seat = self.seats.get(pid)
            if seat and not seat.shut:
                return seat
            if not self.accounts.active(pid):
                raise Gone()
            try:
                seat = Seat(self._person(pid))
            except sqlite3.DatabaseError:
                self.bad[pid] = time.time()
                raise
            self.bad.pop(pid, None)
            self.hub.join(seat.person)
            self.seats[pid] = seat
            return seat

    def _person(self, pid):
        folder = self.folder(pid)
        folder.mkdir(parents=True, exist_ok=True)
        db = DB(folder / "du-lieu.db")
        try:
            for k in (f"max_page_count={FULL // db.con.execute('PRAGMA page_size').fetchone()[0]}", "cache_size=-1000", "journal_size_limit=1000000"):
                db.con.execute("PRAGMA " + k)
            keys = Keys(db, pid, self.safe)
            keys.renew()
            p = Person(db, self.hub, keys, self.past)
        except BaseException:
            db.con.close()
            raise
        p.pid, p.daily.alone = pid, False
        return p

    @contextmanager
    def use(self, pid):
        """Dùng sổ trong lúc trả lời một yêu cầu. Trong lúc đó sổ không bị đóng."""
        while True:
            seat = self.open(pid)
            with self.change:
                if not seat.shut:
                    seat.n += 1
                    break
        try:
            yield seat.person
        finally:
            with self.change:
                seat.n -= 1
                self.change.notify_all()

    def drop(self, pid, wait=20):
        """Đóng sổ của người vừa bị khóa. Yêu cầu đang chạy dở được làm nốt, quá giờ thì cắt."""
        with self._turn(pid):
            with self.change:
                seat = self.seats.pop(pid, None)
                if not seat:
                    return
                seat.shut = True
            self.hub.leave(seat.person)
            end = time.monotonic() + wait
            with self.change:
                while seat.n and time.monotonic() < end:
                    self.change.wait(end - time.monotonic())
            with seat.person.db.lock:
                seat.person.db.con.close()

    def destroy(self, pid, wait=20):
        """Xóa hẳn sổ và mọi bản sao lưu của người đã xóa tài khoản."""
        with self._turn(pid):
            self.forget(pid)
            self.drop(pid, wait)
            for to in (self.folder(pid), self.conf.saves / "nguoi" / pid):
                if to.exists():
                    shutil.rmtree(to)
            self.accounts.erased(pid)

    def forget(self, pid):
        """Ghi vào thư mục sao lưu là tài khoản này đã xóa, để dựng lại máy chủ từ bản sao cũ cũng không làm nó sống lại."""
        mark, line = self.conf.saves / ERASED, self.folder(pid).name + "\n"
        mark.parent.mkdir(parents=True, exist_ok=True)
        with self.change, open(mark, "a+", encoding="ascii") as f:
            f.seek(0)
            if line not in f.readlines():
                f.write(line)
                f.flush()
                os.fsync(f.fileno())

    def wake(self):
        """Mở sổ của mọi tài khoản đang dùng, để cảnh báo và dừng lỗ được canh dù chưa ai mở trang. Xóa nốt những sổ đang xóa dở."""
        for pid in self.accounts.erasing():
            try:
                self.destroy(pid)
            except OSError as e:
                quiet.note(type(e), e.__traceback__)
        for pid in self.accounts.actives():
            try:
                self.open(pid)
            except (Gone, sqlite3.DatabaseError, OSError) as e:
                quiet.note(type(e), e.__traceback__)

    def close(self, wait=5):
        end = time.monotonic() + wait
        for pid in list(self.seats):
            self.drop(pid, max(0, end - time.monotonic()))
        with self.hub.db.lock:
            self.hub.db.con.close()
