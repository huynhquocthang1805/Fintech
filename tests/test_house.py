"""Bản web giữ sổ của nhiều người: mỗi người một file, mở đúng một lần, khóa và xóa không để sót gì. Không dùng internet."""
import shutil
import sqlite3
import threading
import time
import unittest
from unittest import mock

import cloud_kit as kit
from cloud import house
from core import llm, market
from core.live import Sub


def together(n, f):
    """Chạy f ở n luồng cùng một lúc, trả về mọi kết quả."""
    gate, out = threading.Barrier(n), []

    def go():
        gate.wait()
        out.append(f())
    ts = [threading.Thread(target=go) for _ in range(n)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    return out


class Ledgers(kit.Base):
    def setUp(self):
        super().setUp()
        self.an, self.binh = self.member("an"), self.member("binh")

    def test_everyone_has_a_file_of_their_own(self):
        with self.house.use(self.an) as an, self.house.use(self.binh) as binh:
            an.sv.save_tx("vn", kit.CASH)
            self.assertEqual((len(an.sv.db.txs("vn")), binh.sv.db.txs("vn"), self.hub.db.txs("vn")), (1, [], []))
        for pid in (self.an, self.binh):
            self.assertTrue((self.conf.data / "nguoi" / pid / "du-lieu.db").is_file())

    def test_many_requests_at_once_open_one_ledger(self):
        got = together(8, lambda: self.house.open(self.an).person)
        self.assertEqual((len(got), len({id(p) for p in got})), (8, 1))
        self.assertEqual((len(self.hub.people), len(self.hub.patrol.guards)), (1, 1))      # cảnh báo và lệnh chờ được canh đúng một lần

    def test_only_accounts_in_use_have_an_open_ledger(self):
        self.accounts.join("cho@vidu.vn", "Chờ", kit.GOOD, "2.2.2.2")
        waiting = self.accounts.one("SELECT id FROM person WHERE state='wait'")["id"]
        self.accounts.bar(self.chu, self.binh)
        for pid in (waiting, self.binh, "0" * 16, "", "../../chung"):
            with self.subTest(pid), self.assertRaises(house.Gone):
                self.house.open(pid)
        self.assertEqual([p.name for p in (self.conf.data / "nguoi").iterdir()], [])
        for pid in ("../../chung", "", "A" * 16, self.an + "/.."):
            with self.assertRaises(ValueError):
                self.house.folder(pid)

    def test_locking_lets_the_request_in_progress_finish(self):
        started, go, done = threading.Event(), threading.Event(), []

        def work():
            with self.house.use(self.an) as p:
                started.set()
                go.wait(10)
                p.sv.save_tx("vn", kit.CASH)
                done.append(len(p.sv.db.txs("vn")))
        person = self.house.open(self.an).person
        page = self.hub.live.join(Sub(person.guard, "vn", False, ()))
        worker = threading.Thread(target=work)
        worker.start()
        started.wait(10)
        closer = threading.Thread(target=self.house.drop, args=(self.an,))
        closer.start()
        for _ in range(200):
            if page.gone:
                break
            time.sleep(0.01)
        self.assertTrue(page.gone)                                   # trang đang mở bị cắt ngay
        self.assertEqual((self.hub.people, self.hub.patrol.guards), ([], []))
        go.set()
        worker.join(10)
        closer.join(10)
        self.assertEqual(done, [1])
        with self.assertRaises(sqlite3.ProgrammingError):
            person.db.all("SELECT 1")

    def test_a_request_that_never_ends_cannot_keep_a_ledger_open(self):
        with self.house.use(self.an) as p:
            at = time.monotonic()
            self.house.drop(self.an, wait=0.3)
            self.assertLess(time.monotonic() - at, 3)
            with self.assertRaises(sqlite3.ProgrammingError):
                p.db.all("SELECT 1")

    def test_opening_again_after_a_lock_gives_the_same_ledger(self):
        with self.house.use(self.an) as p:
            p.sv.save_tx("vn", kit.CASH)
        self.accounts.bar(self.chu, self.an)
        self.house.drop(self.an)
        self.accounts.unbar(self.chu, self.an)
        with self.house.use(self.an) as p:
            self.assertEqual(len(p.sv.db.txs("vn")), 1)
        self.assertEqual(len(self.hub.people), 1)

    def test_a_deleted_account_leaves_no_file_behind(self):
        saves = self.conf.saves / "nguoi" / self.an
        saves.mkdir(parents=True)
        (saves / "2027-01-01.db.gz").write_bytes(b"x")
        self.house.open(self.an)
        me = self.accounts.enter("an@vidu.vn", kit.GOOD, "1.1.1.1")[0]
        self.accounts.delete(me, kit.GOOD)
        self.assertEqual(self.accounts.erasing(), [self.an])         # máy chủ có tắt ngay lúc này thì lần mở sau vẫn biết phải xóa nốt
        self.house.wake()
        self.assertEqual((saves.exists(), (self.conf.data / "nguoi" / self.an).exists(), self.accounts.erasing()), (False, False, []))
        self.assertEqual(sorted(self.house.seats), sorted([self.binh, self.chu]))

    def test_a_broken_ledger_does_not_stop_the_others(self):
        folder = self.conf.data / "nguoi" / self.an
        folder.mkdir()
        (folder / "du-lieu.db").write_bytes(b"khong phai so" * 500)
        with mock.patch("sys.stderr"):
            self.house.wake()
        self.assertEqual((sorted(self.house.seats), list(self.house.bad)), (sorted([self.binh, self.chu]), [self.an]))
        shutil.rmtree(folder)
        self.house.open(self.an)
        self.assertEqual(self.house.bad, {})

    def test_one_person_cannot_fill_the_disk(self):
        with mock.patch.object(house, "FULL", 600_000):
            with self.house.use(self.an) as p, self.assertRaisesRegex(sqlite3.OperationalError, "full"):
                for _ in range(200):
                    p.db.run("INSERT INTO chat(market,role,text) VALUES('vn.real','user',?)", "x" * 20_000)
            self.assertLess((self.conf.data / "nguoi" / self.an / "du-lieu.db").stat().st_size, 700_000)
            with self.house.use(self.an) as p, self.house.use(self.binh) as q:
                self.assertTrue(p.db.conf("vn"))                     # đầy thì vẫn đọc được
                q.sv.save_tx("vn", kit.CASH)                         # và người khác không hề hấn gì


class SharedParts(kit.Base):
    def setUp(self):
        super().setUp()
        self.an = self.member("an")

    def test_news_tags_do_not_give_away_who_holds_what(self):
        with self.house.use(self.an) as p:
            p.sv.save_tx("vn", kit.CASH)
            p.sv.save_tx("vn", {**kit.BUY, "symbol": "XYZ"})
            p.guard.changed()
            self.assertIn("XYZ", self.hub.patrol.symbols("vn"))
        self.assertNotIn("XYZ", self.hub.core("vn"))
        self.assertEqual(self.hub.core("crypto"), set(market.COINS))

    def test_shared_ai_has_no_key_even_when_a_user_has_one(self):
        with self.house.use(self.an) as p:
            p.ai.conf.save({"provider": "gemini", "base": llm.PROVIDERS["gemini"]["base"], "key": "AIza-khoa-cua-an", "model": "gemini-3-pro", "caps": {}})
            self.assertEqual(p.ai.conf.load()["key"], "AIza-khoa-cua-an")
        self.assertIsNone(self.hub.minds.conf.load())
        self.assertIsNone(self.hub.minds.conf.load("critic"))
        for x in (self.hub.arena.ai, self.hub.minds.forum.ai):
            self.assertIs(x.conf, self.hub.minds.conf)

    def test_one_strange_symbol_does_not_rescore_the_market(self):
        seen = []
        with mock.patch.object(type(self.hub.minds.ml), "table", lambda s, want=None: seen.append(want)):
            house.Hub(self.hub.db, self.hub.market).minds.ml.table("PNJ")
        self.assertEqual(seen, [None])


class Prices(kit.Base):
    def setUp(self):
        super().setUp()
        self.mk = self.hub.market
        self.asked = []
        self.enterContext(mock.patch.object(market, "fetch", side_effect=self.answer))

    def answer(self, url, *a):
        self.asked.append(url)
        raise market.NotFound(url)

    def test_odd_codes_never_reach_a_price_source(self):
        for s in ("../../etc", "A", "FPT&x=1", "fpt", "FPT\n", "X" * 30, "", None, 5):
            with self.subTest(s), self.assertRaises(market.NotFound):
                self.mk.bars("vn", s)
        for s in ("BTC", "BTCUSDT?x", "USDT", "BTC/USDT"):
            with self.subTest(s), self.assertRaises(market.NotFound):
                self.mk.bars("crypto", s)
        self.assertEqual(self.mk.quotes("vn", ["ZZZ", "../x"]), {})
        self.assertEqual(self.asked, [])

    def test_a_code_that_does_not_exist_is_asked_once_an_hour(self):
        for _ in range(5):
            with self.assertRaises(market.NotFound):
                self.mk.bars("vn", "ZZZ")
        n = len(self.asked)
        self.assertLessEqual(n, 2)                                   # một lần ở mỗi nguồn
        with mock.patch.object(house.time, "time", return_value=time.time() + 3700), self.assertRaises(market.NotFound):
            self.mk.bars("vn", "ZZZ")
        self.assertEqual(len(self.asked), n * 2)

    def test_guessing_codes_is_limited_for_the_whole_server(self):
        codes, refused = [f"Q{i:02}" for i in range(80)], 0
        for s in codes:
            try:
                self.mk.bars("vn", s)
            except market.Offline:
                refused += 1
            except market.NotFound:
                pass
        self.assertEqual(refused, 80 - house.STRANGE[0])
        with self.assertRaises(market.NotFound):                     # mã có trong danh sách niêm yết thì không bị tính
            self.mk.bars("vn", "FPT")

    def test_a_long_list_asks_only_a_few_unknown_codes(self):
        self.mk.many("vn", [f"W{i:03}" for i in range(300)])
        self.assertLessEqual(len({u.split("symbol=")[1][:4] for u in self.asked}), 20)

    def test_the_memory_for_prices_has_a_ceiling(self):
        shelf = house.Shelf(3)
        for i in range(10):
            shelf[i] = i
            shelf.get(7)
        self.assertEqual((len(shelf), shelf.get(7), shelf.get(0), shelf.get(9)), (3, 7, None, 9))
        self.assertEqual(shelf.setdefault("x", 1), 1)
        self.assertEqual((shelf.pop("x"), shelf.pop("x")), (1, None))


class Keys(kit.Base):
    def setUp(self):
        super().setUp()
        self.an, self.binh = self.member("an"), self.member("binh")
        self.key = "AIza-khoa-rieng-cua-an"
        with self.house.use(self.an) as p:
            p.ai.conf.save({"provider": "gemini", "base": llm.PROVIDERS["gemini"]["base"], "key": self.key, "model": "gemini-3-pro", "caps": {}})

    def test_a_key_is_never_stored_or_shown_in_the_clear(self):
        with self.house.use(self.an) as p:
            p.db.con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            self.assertNotIn(self.key, str(p.ai.conf.public()))
            self.assertTrue(p.ai.conf.public()["ready"])
        raw = b"".join(f.read_bytes() for f in self.root.rglob("*") if f.is_file())
        self.assertIn(b"ai.key.gemini", raw)
        for hidden in (self.key.encode(), self.key[5:].encode()):
            self.assertNotIn(hidden, raw)

    def test_a_key_copied_to_another_ledger_does_not_open(self):
        with self.house.use(self.an) as p, self.house.use(self.binh) as q:
            for k in ("ai", "ai.key.gemini"):
                q.db.put(k, p.db.get(k))
            self.assertEqual((p.ai.conf.load()["key"], q.ai.conf.load()["key"]), (self.key, ""))

    def test_a_key_does_not_follow_to_another_address_or_service(self):
        with self.house.use(self.an) as p:
            base = llm.PROVIDERS["gemini"]["base"]
            self.assertEqual(p.ai.conf.key("gemini", base), self.key)
            self.assertEqual(p.ai.conf.key("gemini", "https://ke-gian.vn/v1"), "")
            p.db.put("ai.key.gemini", {**p.db.get("ai.key.gemini"), "host": "ke-gian.vn"})      # sửa cả địa chỉ trong sổ cũng không mở được
            self.assertEqual(p.ai.conf.key("gemini", "https://ke-gian.vn/v1"), "")
            p.db.put("ai.key.openai", p.db.get("ai.key.gemini"))
            self.assertEqual(p.ai.conf.key("openai", "https://ke-gian.vn/v1"), "")

    def test_programs_on_the_server_cannot_be_used_as_ai(self):
        with self.house.use(self.an) as p:
            self.assertNotIn("ollama", [x["id"] for x in p.ai.conf.public()["providers"]])
            for raw in ({"provider": "ollama"}, {"provider": "ollama", "base": "http://127.0.0.1:11434"}, {"provider": "other", "base": "http://127.0.0.1:1234/v1"}, {"provider": "other", "base": "http://ai.vidu.vn/v1", "key": "x"},
                        {"provider": "other", "base": "https://127.0.0.1/v1"}, {"provider": "other", "base": "https://[::1]/v1"}, {"provider": "other", "base": "https://169.254.169.254/latest"}, {"provider": "other", "base": "https://10.0.0.8/v1"},
                        {"provider": "other", "base": "https://" + "a" * 400}, {"provider": "gemini", "key": "k" * 2000}, {"provider": ["gemini"]}, {}):
                with self.subTest(raw), self.assertRaises(llm.LLMError):
                    p.ai.conf.draft(raw)
            p.db.put("ai", {"provider": "ollama", "base": "http://127.0.0.1:11434", "model": "qwen3:8b", "caps": {}})      # sổ mang từ máy cá nhân lên
            self.assertIsNone(p.ai.conf.load())


if __name__ == "__main__":
    unittest.main()
