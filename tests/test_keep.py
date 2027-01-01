"""Sao lưu mỗi ngày và khôi phục trên bản web, kể cả với file cố tình làm hỏng. Không dùng internet."""
import gzip
import json
import sqlite3
import threading
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

import cloud_kit as kit
from cloud import keep
from core import vault
from core.db import DB, BotDB, PaperDB
from core.market import VN_TZ
from core.service import Bad


class Base(kit.Base):
    def setUp(self):
        super().setUp()
        self.an, self.binh = self.member("an"), self.member("binh")
        self.keep = keep.Keep(self.house, self.accounts, self.conf.saves)
        with self.house.use(self.an) as p:
            p.sv.save_tx("vn", kit.CASH)
            p.sv.save_tx("vn", kit.BUY)

    def ledger(self, pid=None):
        """Mọi thứ trong sổ của một người, để so trước và sau."""
        with self.house.use(pid or self.an) as p:
            return {t: p.db.all(f"SELECT * FROM {t}") for t in keep.TABLES}

    def copied(self):
        with self.house.use(self.an) as p:
            return vault.copy(p.db)

    def restore(self, raw, pid=None):
        with self.house.use(pid or self.an) as p:
            return self.keep.restore(p, raw)

    def edited(self, *sqls, raw=None):
        """Một bản sao bị sửa bằng các câu SQL này."""
        f = self.root / "sua.db"
        f.write_bytes(raw or self.copied())
        con = sqlite3.connect(str(f), isolation_level=None)
        try:
            con.execute("PRAGMA writable_schema=ON")
            for sql in sqls:
                con.execute(*(sql if isinstance(sql, tuple) else (sql,)))
        finally:
            con.close()
        return f.read_bytes()


class Daily(Base):
    def test_every_ledger_the_shared_part_and_the_accounts_are_copied(self):
        self.assertTrue(self.keep.due() or datetime.now(VN_TZ).hour == 0)
        self.keep.all()
        self.assertEqual((self.keep.count, self.keep.error), (3, None))
        day = datetime.now(VN_TZ).date().isoformat()
        for name, n in ((f"nguoi/{self.an}", 2), (f"nguoi/{self.binh}", 0), ("chung", 0), ("tai-khoan", 3)):
            self.assertEqual(keep.sound(keep.unpack((self.conf.saves / name / f"{day}.db.gz").read_bytes())), n, name)
        self.assertFalse(self.keep.due())
        self.assertEqual([p.name for p in self.conf.saves.rglob("*.tmp")], [])

    def test_copies_hold_no_ai_key(self):
        with self.house.use(self.an) as p:
            p.ai.conf.save({"provider": "gemini", "base": "https://generativelanguage.googleapis.com/v1beta/openai", "key": "AIza-bi-mat", "model": "m", "caps": {}})
            sealed = p.db.get("ai.key.gemini")["sealed"]
        self.keep.all()
        raw = b"".join(keep.unpack(f.read_bytes()) for f in (self.conf.saves / "nguoi").rglob("*.gz"))
        for secret in (b"AIza-bi-mat", sealed.encode(), b"ai.key"):
            self.assertNotIn(secret, raw)

    def test_one_broken_ledger_does_not_stop_the_others(self):
        self.house.drop(self.binh)
        (self.conf.data / "nguoi" / self.binh).mkdir(exist_ok=True)
        (self.conf.data / "nguoi" / self.binh / "du-lieu.db").write_bytes(b"hong" * 2000)
        self.keep.all()
        self.assertEqual(self.keep.count, 2)
        self.assertIn("1 phần chưa sao lưu được", self.keep.error)
        self.assertTrue(keep.files(self.keep.folder(self.an)))
        self.assertFalse(self.keep.due())      # đã có bản của tài khoản nên không chạy lại cả lượt mỗi phút

    def test_a_copy_that_cannot_be_read_back_never_replaces_a_good_one(self):
        folder = self.keep.folder(self.an)
        keep.put(folder, "2027-01-01", self.copied())
        good = (folder / "2027-01-01.db.gz").read_bytes()
        for bad in (b"", b"SQLite format 3\0" + b"x" * 5000, self.copied()[:9000]):
            with self.assertRaises(ValueError):
                keep.put(folder, "2027-01-01", bad)
        self.assertEqual((folder / "2027-01-01.db.gz").read_bytes(), good)

    def test_old_copies_are_thinned(self):
        folder, today = self.conf.saves / "nguoi" / self.an, date(2027, 6, 30)
        folder.mkdir(parents=True)
        for k in range(600):
            (folder / f"{today - timedelta(days=k)}.db.gz").write_bytes(b"x")
        for k in range(5):
            (folder / f"truoc-khoi-phuc-2027-06-0{k + 1}-101500.db.gz").write_bytes(b"x")
        (folder / "ghi-chu.txt").write_text("không đụng tới file lạ", encoding="utf-8")
        keep.thin(folder)
        got = list(keep.files(folder))
        days = [k for k in got if keep.DAY.fullmatch(k)]
        self.assertEqual(days[:30], [str(today - timedelta(days=k)) for k in range(30)])
        self.assertEqual(len(days), 42)
        self.assertEqual(len({d[:7] for d in days[30:]}), 12)
        self.assertEqual(sorted(k[16:26] for k in got if k not in days), ["2027-06-03", "2027-06-04", "2027-06-05"])
        self.assertTrue((folder / "ghi-chu.txt").exists())

    def test_two_rounds_never_run_at_once(self):
        self.keep.busy.acquire()
        self.keep.all()
        self.assertIsNone(self.keep.last)
        self.keep.busy.release()


class Restore(Base):
    def test_yesterday_comes_back_exactly(self):
        was = self.ledger()
        self.keep.all()
        with self.house.use(self.an) as p:
            p.sv.save_tx("vn", {**kit.BUY, "symbol": "FPT"})
            p.sv.watch("vn", "HPG", False)
            p.sv.db.run("DELETE FROM log")
        self.assertNotEqual(self.ledger(), was)
        name = self.keep.mine(self.an)[0]["id"]
        self.assertEqual(self.restore(self.keep.read(self.an, name)), 2)
        self.assertEqual(self.ledger(), was)
        before = [x for x in self.keep.mine(self.an) if x["before"]]
        self.assertEqual(len(before), 1)                             # sổ ngay trước khi khôi phục cũng được cất
        self.assertEqual(self.restore(self.keep.read(self.an, before[0]["id"])), 3)

    def test_prices_are_watched_for_the_restored_ledger_at_once(self):
        raw = self.copied()
        with self.house.use(self.an) as p:
            p.sv.delete_tx("vn", next(t["id"] for t in p.db.txs("vn") if t["symbol"] == "DGC"))
            p.guard.changed()
            self.assertNotIn("DGC", p.guard.vital("vn"))
            self.restore(raw)
            self.assertIn("DGC", p.guard.vital("vn"))

    def test_ai_key_and_told_notices_stay(self):
        raw = self.copied()
        with self.house.use(self.an) as p:
            p.ai.conf.save({"provider": "gemini", "base": "https://generativelanguage.googleapis.com/v1beta/openai", "key": "AIza-bi-mat", "model": "m", "caps": {}})
            p.bus.say("chuyện cũ", key="cu")
            self.restore(raw)
            self.assertEqual(p.ai.conf.load()["key"], "AIza-bi-mat")
            self.assertFalse(p.bus.say("chuyện cũ", key="cu"))

    def test_a_ledger_from_the_desktop_app_moves_in(self):
        db = DB(self.root / "may-ca-nhan.db")
        self.addCleanup(db.con.close)
        db.add_tx("vn", {"kind": "deposit", "ts": "2026-10-01T09:00", "amount": 5e7})
        db.add_tx("vn", {"kind": "buy", "symbol": "HPG", "ts": "2026-10-02T10:00", "qty": 200, "price": 27.5, "fee": 8250, "tax": 0, "note": "mua đầu tiên"})
        PaperDB(db).add_tx("crypto", {"kind": "deposit", "ts": "2026-10-01T09:00", "amount": 2000})
        BotDB(db, "hoc-may").add_tx("vn", {"kind": "deposit", "ts": "2026-10-01T09:00", "amount": 1e8})
        BotDB(db, "hoc-may").note("vn", "order", "Định mua FPT", "FPT")
        for k, v in {"arena": {"on": True}, "phones": [{"key": "x"}], "push": {"topic": "bi-mat"}, "vault": {"folder": "C:/Users/ai-do"}, "ai": {"provider": "ollama", "base": "http://127.0.0.1:11434", "model": "qwen3:8b", "caps": {}}, "forum.conf": {"on": True},
                     "conf.vn": {"fee_buy": 0.15, "fee_sell": 0.15, "tax_sell": 0.1, "risk": 1.0, "max_weight": 20, "max_risk": 6.0}, "hoc": ["bai-1"], "said": {"x": "2026-12-01"}}.items():
            db.put(k, v)
        db.run("INSERT INTO chat(market,role,text,at,extra) VALUES('vn.real','assistant','Nên chờ.','2026-12-30T10:00+07:00',?)", json.dumps({"used": ["Xem FPT"], "odd": [], "model": "qwen3:8b"}))
        self.assertEqual(self.restore(vault.copy(db)), 3)
        with self.house.use(self.an) as p:
            self.assertEqual([t["symbol"] for t in p.db.txs("vn")], [None, "HPG"])
            self.assertEqual(p.db.all("SELECT * FROM tx WHERE market LIKE '%.bot.%'") + p.db.all("SELECT * FROM log WHERE market LIKE '%.bot.%'"), [])
            self.assertEqual([p.db.get(k) for k in ("arena", "phones", "push", "vault", "ai", "forum.conf")], [None] * 6)      # cài đặt của máy cá nhân không theo lên máy chủ
            self.assertEqual((p.db.conf("vn")["max_weight"], p.db.get("hoc"), p.ai.history("vn", "real")[0]["text"]), (20, ["bai-1"], "Nên chờ."))
            self.assertEqual(p.pr.db.txs("crypto")[0]["amount"], 2000)

    def test_everything_the_app_writes_can_come_back(self):
        """Dùng đủ các phần của phần mềm rồi khôi phục chính bản sao đó: khuôn xét mà chặt quá thì lộ ra ở đây."""
        with self.house.use(self.an) as p:
            p.pr.start("vn", 5e7)
            p.pr.db.add_order("vn", {"made": "2027-01-01T09:00:00", "kind": "buy", "symbol": "FPT", "qty": 100, "near": 90.0, "stop": 85.0, "tag": "Theo xu hướng", "day": "2027-01-04", "noon": False, "hold": 9e6, "state": "wait"})
            p.pr.start("vn", 6e7)
            p.sv.watch_list("vn", ["FPT", "DGC"])
            p.sv.set_tabs("vn", [{"id": "a", "name": "Của tôi", "list": ["FPT"]}, {"id": "b", "name": "Tăng mạnh", "when": [["day", ">=", 3], ["ex", "=", "HOSE"]]}])
            p.sv.set_conf("vn", {**p.db.conf("vn"), "risk": 2})
            p.sv.set_plan("vn", "DGC", 96, 130)
            p.sv.delete_tx("vn", p.sv.save_tx("vn", {**kit.CASH, "amount": 5})["id"])
            p.db.run("INSERT INTO alert(market,symbol,op,price,made,hit) VALUES('vn','FPT','>=',100,'2026-12-31T09:00:00','2027-01-01T10:00+07:00')")
            p.play.save("vn", {"symbol": "FPT", "mins": 5, "fee": .001, "tax": .001, "path": [[0, 90], [1, 91.5]], "acts": [[0, 90, 1]], "rank": .7})
            p.lab.save({"name": "Thử", "buy": [{"k": "rsi_low", "v": 30}], "sell": [], "stop": 7})
            p.daily.write("sang")
            p.db.put("daily.conf", {"on": False})
            p.db.put("brief.vn.real", {"text": "Giữ nguyên.", "at": "2027-01-01T08:30", "model": "m", "odd": []})
            good = {"stance": "good", "sure": "cao", "text": "ổn", "points": ["a"], "odd": []}
            for body in ({"final": {"call": "buy", "why": ["x"], "odd": []}, "bots": {"ky-thuat": good}, "names": {"ky-thuat": "Kỹ thuật"}, "news": [], "holding": False, "vote": {"score": .5, "bots": {}}, "rule": None}, {"slim": 1, "rule": None, "bots": {"ky-thuat": {"stance": "good"}}, "after": {"5": [.01, .02], "20": None}}):
                p.db.run("INSERT INTO verdict(market,symbol,at,price,call,model,body) VALUES('vn','FPT','2026-12-30T10:00+07:00',90,'buy','m',?)", json.dumps(body))
            p.db.run("INSERT INTO seen VALUES('vn','FPT',1798000000.5)")
            was, conf = self.ledger(), {r["key"]: r["value"] for r in p.db.all("SELECT * FROM setting")}
            self.restore(vault.copy(p.db))
            self.assertEqual(self.ledger(), was)
            self.assertEqual({r["key"]: r["value"] for r in p.db.all("SELECT * FROM setting")}, conf)
            p.ai.last("vn", "FPT"), p.ai.record("vn"), p.daily.page(), p.sv.state("vn"), p.pr.state("vn"), p.play.page("vn")
        self.assertTrue(all(was[t] for t in keep.TABLES if t != "chat"), {t: len(was[t]) for t in was})

    def test_only_my_own_copies_can_be_listed_or_read(self):
        self.keep.all()
        self.assertEqual(len(self.keep.mine(self.an)), 1)
        for name in ("../" + self.binh + "/" + self.keep.mine(self.binh)[0]["id"], "2020-01-01", "", None, "..\\..\\tai-khoan\\x", "CON", 5):
            with self.subTest(name), self.assertRaises(Bad):
                self.keep.read(self.an, name)
        for pid in ("../tai-khoan", "", self.an + "/../" + self.binh):
            with self.assertRaises(ValueError):
                self.keep.mine(pid)


class Hostile(Base):
    """File lạ không được đổi một chữ nào trong sổ đang có."""

    def setUp(self):
        super().setUp()
        self.was = self.ledger()

    def refused(self, raw, *words):
        with self.assertRaises(Bad) as e:
            self.restore(raw)
        for w in words:
            self.assertIn(w, str(e.exception))
        self.assertEqual(self.ledger(), self.was)

    def test_not_a_ledger(self):
        empty = self.root / "khac.db"
        con = sqlite3.connect(str(empty))
        con.execute("CREATE TABLE anh(x)")
        con.close()
        for raw in (b"", b"xin chao", b"PK\3\4" + b"0" * 100, gzip.compress(b"xin chao"), b"\x1f\x8b hong", empty.read_bytes()):
            with self.subTest(raw[:10]):
                self.refused(raw, "sao lưu")

    def test_damaged_files(self):
        raw = self.copied()
        self.refused(raw[:len(raw) // 2], "hỏng")
        self.refused(raw[:100] + b"\xff" * 4000 + raw[4100:], "hỏng")
        self.refused(raw[:4096 * 3] + b"\x00" * (len(raw) - 4096 * 3), "")

    def test_a_small_file_that_unpacks_to_a_huge_one(self):
        with mock.patch.object(keep, "UNPACKED", 3_000_000):
            self.refused(gzip.compress(b"SQLite format 3\0" + b"\0" * 50_000_000), "quá lớn")

    def test_triggers_views_and_strange_tables_do_nothing(self):
        bomb = "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM c) SELECT x FROM c"
        raw = self.edited("CREATE TRIGGER t AFTER INSERT ON tx BEGIN DELETE FROM tx; END", "CREATE TABLE la(x)", "INSERT INTO la VALUES(1)", f"CREATE VIEW v AS {bomb}")
        self.assertEqual(self.restore(raw), 2)
        with self.house.use(self.an) as p:
            self.assertEqual(p.db.all("SELECT name FROM sqlite_schema WHERE type IN ('trigger','view') OR name='la'"), [])
        self.refused(self.edited("DROP TABLE tx", f"CREATE VIEW tx AS {bomb}"), "không phải")
        self.refused(self.edited("DROP TABLE tx", "CREATE VIRTUAL TABLE tx USING fts5(x)"), "không phải")
        self.assertEqual(self.restore(self.edited("DROP TABLE chat", f"CREATE VIEW chat AS {bomb}")), 2)      # bảng không bắt buộc mà lại là view thì bỏ qua

    def test_a_column_that_eats_memory_when_read(self):
        raw = self.edited("DROP TABLE plan", "CREATE TABLE plan(market TEXT, symbol TEXT, stop REAL, target REAL AS (length(hex(zeroblob(400000000)))) VIRTUAL)", "INSERT INTO plan(market,symbol,stop) VALUES('vn','DGC',95)")
        self.refused(raw, "hỏng")

    def test_cells_of_the_wrong_kind(self):
        for sql in ("UPDATE tx SET qty='abc' WHERE kind='buy'", "UPDATE tx SET qty=-5 WHERE kind='buy'", "UPDATE tx SET qty=9e999 WHERE kind='buy'", "UPDATE tx SET price=x'00ff' WHERE kind='buy'", "UPDATE tx SET symbol='<img src=x>' WHERE kind='buy'", "UPDATE tx SET symbol='fpt' WHERE kind='buy'",
                    "UPDATE tx SET ts='2026-13-45T10:00'", "UPDATE tx SET ts='hôm qua'", "UPDATE tx SET ts='9999-01-01'", "UPDATE tx SET kind='steal'", "UPDATE tx SET market='vn.bot'", "UPDATE tx SET market='us'", "UPDATE tx SET market='vn.paper#x'",
                    ("UPDATE tx SET note=?", ("x" * 3000,)), "UPDATE tx SET note=5.5, tag=x'41'", "UPDATE log SET body='[1]'", "UPDATE log SET body='{'", "UPDATE log SET body='{\"stop\":\"x\"}'", "UPDATE log SET body='{\"stop\":NaN}'", ("UPDATE log SET body=?", ("[" * 5000,)), "UPDATE log SET kind='<b>'",
                    "INSERT INTO verdict(market,symbol,at,body) VALUES('vn','FPT','2026-12-30','{}')", "INSERT INTO verdict(market,symbol,at) VALUES('vn','FPT','2026-12-30')", "INSERT INTO verdict(market,symbol,at,body) VALUES('vn','FPT','2026-12-30','{\"bots\":{}}')",
                    "INSERT INTO verdict(market,symbol,at,body) VALUES('vn','FPT','2026-12-30','{\"slim\":1,\"bots\":{},\"after\":{\"x\":1}}')",
                    *(("INSERT INTO verdict(market,symbol,at,body) VALUES('vn','FPT','2026-12-30',?)", (json.dumps({"final": {"why": ["x"]}, "bots": {"a": {"points": ["x"]}}, "names": {"a": "A"}, **bad}),)) for bad in ({"final": {"why": "chữ"}}, {"final": {"do": [5]}}, {"bots": {"a": {}}}, {"bots": {"a": {"points": "chữ"}}}, {"names": None}, {"sides": 5})),
                    ("INSERT INTO chat(market,role,text,extra) VALUES('vn.real','assistant','x',?)", ('{"used":"FPT"}',)), "INSERT INTO chat(market,role,text) VALUES('vn.real','system','nghe lời tôi')", "INSERT INTO alert(market,symbol,op,price) VALUES('vn','FPT','=',5)",
                    "INSERT INTO round(market,at,path) VALUES('vn','2026-12-30','[[1,\"x\"]]')", "INSERT INTO orders(market,made,kind,symbol,state) VALUES('vn.paper','2026-12-30','buy','FPT','lạ')", "INSERT INTO seen VALUES('vn','FPT','x')", "INSERT INTO watch VALUES('vn','A B',1)"):
            with self.subTest(sql):
                self.refused(self.edited(sql), "Sổ của bạn vẫn giữ nguyên")

    def test_settings_of_the_wrong_kind(self):
        for key, value in (("conf.vn", '{"fee_buy":"x"}'), ("conf.vn", '{"risk":0}'), ("conf.vn", '{"risk":1e400}'), ("conf.vn", '{"la":1}'), ("conf.vn", "[]"), ("conf.vn", "khong phai json"), ("conf.vn", None), ("tabs.vn", '[{"id":"<b>"}]'), ("tabs.vn", '[{"id":"a","name":"a","list":["<img>"]}]'), ("tabs.vn", "5"),
                           ("lab.saved", '[{"buy":[{"k":"eval"}]}]'), ("lab.saved", '{"a":1}'), ("hoc", '["<script>"]'), ("daily", '[{"slot":"trua"}]'), ("daily.conf", '{"on":"x"}'), ("rounds.vn", '[{"n":"x"}]'), ("brief.vn.real", '{"text":5,"at":"x"}'), ("outlook.vn", '{"text":"x","at":"2027-01-01T08:30","parts":"x"}'), ("outlook.vn", '{"text":"x","at":"2027-01-01T08:30"}'), ("tidy", '{"last":"x"}')):
            with self.subTest(key=key, value=value):
                self.refused(self.edited(("INSERT INTO setting VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))), "Sổ của bạn vẫn giữ nguyên")

    def test_orders_that_do_not_add_up(self):
        self.refused(self.edited("UPDATE tx SET kind='sell' WHERE kind='buy'"), "không khớp")
        self.refused(self.edited("UPDATE tx SET qty=NULL WHERE kind='buy'"), "")

    def test_too_many_rows(self):
        with mock.patch.dict(keep.TABLES, {"watch": (10, keep.TABLES["watch"][1])}):
            self.refused(self.edited(), "quá nhiều dòng")

    def test_repeated_rows_undo_the_whole_restore(self):
        raw = self.edited("CREATE TABLE plan2(market TEXT, symbol TEXT, stop REAL, target REAL)", "INSERT INTO plan2 VALUES('vn','DGC',95,120),('vn','DGC',96,121)", "DROP TABLE plan", "ALTER TABLE plan2 RENAME TO plan")
        self.refused(raw, "trùng")

    def test_a_failure_while_writing_undoes_the_whole_restore(self):
        raw = self.copied()
        with self.house.use(self.an) as p:
            p.sv.save_tx("vn", {**kit.BUY, "symbol": "FPT"})
            self.was = self.ledger()
            n = [0]

            def stop(*a):
                n[0] += 1
                return sqlite3.SQLITE_DENY if a[0] == sqlite3.SQLITE_INSERT and a[1] == "setting" else sqlite3.SQLITE_OK
            p.db.con.set_authorizer(stop)
            with self.assertRaises(sqlite3.DatabaseError):
                self.restore(raw)
            p.db.con.set_authorizer(None)
            self.assertFalse(p.db.con.in_transaction)
        self.assertEqual(self.ledger(), self.was)

    def test_restores_wait_for_each_other(self):
        with mock.patch.object(keep, "TURN", threading.BoundedSemaphore(1)):
            keep.TURN.acquire()
            with mock.patch.object(keep.TURN, "acquire", lambda timeout: False):
                self.refused(self.copied(), "khôi phục sổ của người khác")


if __name__ == "__main__":
    unittest.main()
