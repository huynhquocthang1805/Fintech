"""Lưu trữ bằng SQLite. Dữ liệu nằm trong thư mục người dùng để cập nhật phần mềm không mất sổ."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS tx(
  id INTEGER PRIMARY KEY, market TEXT NOT NULL, kind TEXT NOT NULL, symbol TEXT, ts TEXT NOT NULL,
  qty REAL, price REAL, amount REAL, fee REAL DEFAULT 0, tax REAL DEFAULT 0,
  stop REAL, target REAL, tag TEXT DEFAULT '', note TEXT DEFAULT '', demo INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS tx_market ON tx(market, ts);
CREATE TABLE IF NOT EXISTS plan(market TEXT, symbol TEXT, stop REAL, target REAL, PRIMARY KEY(market, symbol));
CREATE TABLE IF NOT EXISTS watch(market TEXT, symbol TEXT, pos REAL, PRIMARY KEY(market, symbol));
CREATE TABLE IF NOT EXISTS alert(id INTEGER PRIMARY KEY, market TEXT, symbol TEXT, op TEXT, price REAL, made TEXT, hit TEXT);
CREATE TABLE IF NOT EXISTS setting(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS cache(key TEXT PRIMARY KEY, at REAL, body TEXT);
CREATE TABLE IF NOT EXISTS seen(market TEXT, symbol TEXT, at REAL, PRIMARY KEY(market, symbol));
CREATE TABLE IF NOT EXISTS verdict(
  id INTEGER PRIMARY KEY, market TEXT NOT NULL, symbol TEXT NOT NULL, at TEXT NOT NULL, price REAL, call TEXT, model TEXT, body TEXT);
CREATE TABLE IF NOT EXISTS chat(id INTEGER PRIMARY KEY, market TEXT NOT NULL, role TEXT, text TEXT, at TEXT, extra TEXT);
CREATE TABLE IF NOT EXISTS log(id INTEGER PRIMARY KEY, market TEXT NOT NULL, at TEXT NOT NULL, kind TEXT NOT NULL, symbol TEXT, text TEXT, change REAL, free REAL, body TEXT, key TEXT UNIQUE);
CREATE INDEX IF NOT EXISTS log_market ON log(market, at);
CREATE TABLE IF NOT EXISTS orders(
  id INTEGER PRIMARY KEY, market TEXT NOT NULL, made TEXT NOT NULL, kind TEXT, symbol TEXT, qty REAL, near REAL, stop REAL, target REAL, tag TEXT, note TEXT,
  day TEXT, noon INTEGER DEFAULT 0, hold REAL DEFAULT 0, state TEXT DEFAULT 'wait', done TEXT, price REAL, change REAL, why TEXT, tx INTEGER);
CREATE INDEX IF NOT EXISTS orders_market ON orders(market, state);
CREATE TABLE IF NOT EXISTS news(
  id TEXT PRIMARY KEY, market TEXT NOT NULL, at TEXT NOT NULL, got REAL, source TEXT, grp TEXT, title TEXT, text TEXT, url TEXT, syms TEXT, kind TEXT, score REAL);
CREATE INDEX IF NOT EXISTS news_market ON news(market, at);
CREATE TABLE IF NOT EXISTS round(
  id INTEGER PRIMARY KEY, market TEXT NOT NULL, at TEXT NOT NULL, symbol TEXT, mins INTEGER, fee REAL, ret REAL, hold REAL, rank REAL, trades INTEGER, path TEXT, acts TEXT);
"""

DEFAULTS = {
    "vn": {"fee_buy": 0.15, "fee_sell": 0.15, "tax_sell": 0.1, "risk": 1.0, "max_weight": 25.0, "max_risk": 6.0},
    "crypto": {"fee_buy": 0.1, "fee_sell": 0.1, "tax_sell": 0.1, "risk": 1.0, "max_weight": 25.0, "max_risk": 6.0},
}
WATCH = {
    "vn": "FPT HPG VCB TCB MBB MWG SSI VNM VHM VIC GAS STB ACB BID CTG VPB HDB MSN VRE VJC".split(),
    "crypto": "BTCUSDT ETHUSDT SOLUSDT BNBUSDT XRPUSDT DOGEUSDT ADAUSDT LINKUSDT".split(),
}
FIELDS = ("kind", "symbol", "ts", "qty", "price", "amount", "fee", "tax", "stop", "target", "tag", "note")


def stamp():
    """Bây giờ theo giờ Việt Nam, tới giây."""
    from .market import now_vn
    return now_vn().strftime("%Y-%m-%dT%H:%M:%S")


def home():
    p = Path(os.environ.get("SO_GIAO_DICH_DATA") or Path.home() / "SoGiaoDich")
    p.mkdir(parents=True, exist_ok=True)
    return p


class DB:
    def __init__(self, path=None):
        self.path = Path(path) if path else home() / "du-lieu.db"
        self.lock = threading.RLock()
        self.con = sqlite3.connect(str(self.path), check_same_thread=False, isolation_level=None)
        self.con.row_factory = sqlite3.Row
        try:
            self._ready()
        except BaseException:      # file hỏng: trả file lại ngay, Python tự dọn thì không biết lúc nào
            self.con.close()
            raise

    def _ready(self):
        self.con.execute("PRAGMA journal_mode=WAL")
        self.con.executescript(SCHEMA)
        for m, symbols in WATCH.items():
            if self.get(f"seeded.{m}") is None:
                for i, s in enumerate(symbols):
                    self.run("INSERT OR IGNORE INTO watch VALUES(?,?,?)", m, s, i)
                self.put(f"seeded.{m}", 1)

    def run(self, sql, *args):
        with self.lock:
            return self.con.execute(sql, args)

    def all(self, sql, *args):
        with self.lock:
            return [dict(r) for r in self.con.execute(sql, args).fetchall()]

    # cài đặt
    def get(self, key, default=None):
        r = self.all("SELECT value FROM setting WHERE key=?", key)
        return json.loads(r[0]["value"]) if r else default

    def put(self, key, value):
        self.run("INSERT INTO setting VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", key, json.dumps(value))

    def conf(self, market):
        return {**DEFAULTS[market], **(self.get(f"conf.{market}") or {})}

    def set_conf(self, market, conf):
        self.put(f"conf.{market}", conf)

    # lệnh
    def txs(self, market):
        return self.all("SELECT * FROM tx WHERE market=? ORDER BY ts, id", market)

    def add_tx(self, market, t, demo=0):
        cur = self.run(f"INSERT INTO tx(market,demo,{','.join(FIELDS)}) VALUES(?,?,{','.join('?' * len(FIELDS))})",
                       market, demo, *(t.get(f) for f in FIELDS))
        return cur.lastrowid

    def set_tx(self, tid, t):
        self.run(f"UPDATE tx SET {','.join(f + '=?' for f in FIELDS)} WHERE id=?", *(t.get(f) for f in FIELDS), tid)

    def del_tx(self, tid):
        self.run("DELETE FROM tx WHERE id=?", tid)

    def clear_demo(self, market):
        self.run("DELETE FROM tx WHERE market=? AND demo=1", market)

    # kế hoạch dừng lỗ, mục tiêu của vị thế đang giữ
    def plans(self, market):
        return {r["symbol"]: r for r in self.all("SELECT * FROM plan WHERE market=?", market)}

    def set_plan(self, market, symbol, stop, target):
        self.run("INSERT INTO plan VALUES(?,?,?,?) ON CONFLICT(market,symbol) DO UPDATE SET stop=excluded.stop,target=excluded.target",
                 market, symbol, stop, target)

    def drop_plan(self, market, symbol):
        self.run("DELETE FROM plan WHERE market=? AND symbol=?", market, symbol)

    # nhật ký thao tác: ai làm gì, lúc nào, tiền thay đổi bao nhiêu
    def note(self, market, kind, text, symbol=None, change=None, free=None, body=None, at=None, key=None):
        """Ghi một dòng nhật ký. Có key thì mỗi chuyện chỉ ghi một lần."""
        cur = self.run("INSERT OR IGNORE INTO log(market,at,kind,symbol,text,change,free,body,key) VALUES(?,?,?,?,?,?,?,?,?)", market, at or stamp(), kind, symbol, text, change, free,
                       json.dumps(body, ensure_ascii=False) if body is not None else None, key)
        return cur.rowcount > 0

    def notes(self, market, limit=400):
        return self.all("SELECT id,at,kind,symbol,text,change,free,body FROM log WHERE market=? ORDER BY at DESC, id DESC LIMIT ?", market, limit)

    # lệnh của tài khoản luyện tập
    def orders(self, market, state=None):
        return self.all(f"SELECT * FROM orders WHERE market=? {'AND state=?' if state else ''} ORDER BY id", market, *([state] if state else []))

    def add_order(self, market, o):
        keys = ("made", "kind", "symbol", "qty", "near", "stop", "target", "tag", "note", "day", "noon", "hold", "state", "done", "price", "change", "why", "tx")
        have = [k for k in keys if o.get(k) is not None]
        return self.run(f"INSERT INTO orders(market,{','.join(have)}) VALUES(?{',?' * len(have)})", market, *(int(o[k]) if k == "noon" else o[k] for k in have)).lastrowid

    def end_order(self, oid, state, **more):
        more = {"state": state, "done": stamp(), **more}
        self.run(f"UPDATE orders SET {','.join(k + '=?' for k in more)} WHERE id=?", *more.values(), oid)

    # bản lưu tạm dữ liệu giá
    def cached(self, key):
        r = self.all("SELECT at, body FROM cache WHERE key=?", key)
        return (r[0]["at"], json.loads(r[0]["body"])) if r else (0, None)

    def keep(self, key, body):
        self.run("INSERT INTO cache VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET at=excluded.at, body=excluded.body",
                 key, time.time(), json.dumps(body, separators=(",", ":")))


class PaperDB:
    """Sổ luyện tập: chung cơ sở dữ liệu, giá và danh sách theo dõi, nhưng lệnh, kế hoạch và cài đặt nằm riêng ở thị trường có đuôi .paper."""
    tail = ".paper"

    def __init__(self, db):
        self.db = db

    def __getattr__(self, name):
        return getattr(self.db, name)

    def conf(self, market):
        return {**self.db.conf(market), **(self.db.get(f"conf.{market}{self.tail}") or {})}

    def set_conf(self, market, conf):
        self.db.set_conf(market + self.tail, conf)

    def txs(self, market):
        return self.db.txs(market + self.tail)

    def add_tx(self, market, t, demo=0):
        return self.db.add_tx(market + self.tail, t, demo)

    def clear_demo(self, market):
        self.db.clear_demo(market + self.tail)

    def plans(self, market):
        return self.db.plans(market + self.tail)

    def set_plan(self, market, symbol, stop, target):
        self.db.set_plan(market + self.tail, symbol, stop, target)

    def drop_plan(self, market, symbol):
        self.db.drop_plan(market + self.tail, symbol)

    def note(self, market, *a, **k):
        return self.db.note(market + self.tail, *a, **k)

    def notes(self, market, limit=400):
        return self.db.notes(market + self.tail, limit)

    def orders(self, market, state=None):
        return self.db.orders(market + self.tail, state)

    def add_order(self, market, o):
        return self.db.add_order(market + self.tail, o)

    def rounds(self, market):
        """Các lượt luyện tập trước đây, cũ trước."""
        return self.db.get(f"rounds.{market}") or []

    def shelve(self, market, info):
        """Cất lượt hiện tại vào kho rồi mở sổ trắng. Lệnh, nhật ký của lượt cũ vẫn xem lại được."""
        n = len(self.rounds(market)) + 1
        with self.db.lock:
            for table in ("tx", "log", "orders"):
                self.db.run(f"UPDATE {table} SET market=? WHERE market=?", f"{market}.paper#{n}", market + self.tail)
            self.db.run("DELETE FROM plan WHERE market=?", market + self.tail)
            self.db.put(f"rounds.{market}", self.rounds(market) + [{"n": n, **info}])
        return n


class PastDB(PaperDB):
    """Một lượt luyện tập đã cất, chỉ để xem."""

    def __init__(self, db, n):
        super().__init__(db)
        self.tail = f".paper#{int(n)}"


class BotDB(PaperDB):
    """Tài khoản ảo của một bot trong cuộc đấu."""

    def __init__(self, db, bot):
        super().__init__(db)
        self.tail = f".bot.{bot}"

    def conf(self, market):
        return self.db.conf(market)
