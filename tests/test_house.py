"""Bản web giữ sổ của nhiều người: mỗi người một file, mở đúng một lần, khóa và xóa không để sót gì. Không dùng internet."""
import copy
import shutil
import sqlite3
import threading
import time
import unittest
from unittest import mock

import numpy as np

import cloud_kit as kit
from cloud import house
from core import candles, llm, market
from core.bus import Bus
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
            kit.plug(p, "AIza-khoa-cua-an")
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


class OnceForAll(kit.Base):
    """Lúc 8:30 bản tin của mọi người được viết cùng một lượt: số liệu giống nhau chỉ được tính và hỏi nguồn một lần."""

    def setUp(self):
        super().setUp()
        self.asked = []

    def slow(self, *answer):
        """Một nguồn trả lời chậm, đếm số lần bị hỏi. Câu trả lời là lỗi thì báo lỗi."""
        answer = list(answer)

        def load(*a):
            self.asked.append(a)
            time.sleep(.05)
            got = answer.pop(0) if len(answer) > 1 else answer[0]
            if isinstance(got, Exception):
                raise got
            return got
        return load

    def test_the_market_picture_is_worked_out_once_a_minute(self):
        self.hub._build = self.slow({"ready": True, "busy": False})
        got = together(8, lambda: self.hub.minds.view.build("vn", "real"))
        self.assertEqual((len(self.asked), len({id(x) for x in got})), (1, 1))
        self.hub.minds.view.build("crypto", "paper")
        self.assertEqual([a[0] for a in self.asked], ["vn", "crypto"])
        at = time.monotonic()
        for later, asked in ((house.SAME - 2, 2), (house.SAME + 2, 3)):
            with mock.patch.object(house.time, "monotonic", return_value=at + later):
                self.hub.minds.view.build("vn", "real")
            self.assertEqual(len(self.asked), asked)

    def test_a_picture_still_being_worked_out_is_looked_at_again_soon(self):
        self.hub._build = self.slow({"ready": True, "busy": True, "step": "Đang chấm điểm"})
        self.hub.minds.view.build("vn", "real")
        at = time.monotonic()
        for later, asked in ((1, 1), (4, 2)):
            with mock.patch.object(house.time, "monotonic", return_value=at + later):
                self.hub.minds.view.build("vn", "real")
            self.assertEqual(len(self.asked), asked)

    def test_no_picture_is_kept_when_working_it_out_fails(self):
        self.hub._build = self.slow(market.Offline("mất mạng"), {"ready": True})
        with self.assertRaises(market.Offline):
            self.hub.minds.view.build("vn", "real")
        self.assertEqual(self.hub.minds.view.build("vn", "real"), {"ready": True})

    def test_a_source_is_asked_once_however_many_wait(self):
        keep, load = self.hub.minds.info._keep, self.slow([1, 2])
        got = together(8, lambda: keep("thử", 60, load))
        self.assertEqual((len(self.asked), got), (1, [[1, 2]] * 8))
        got[0].append("của riêng một người")
        self.assertEqual(keep("thử", 60, load), [1, 2])      # ai cũng có bản của mình, sửa bản này không đụng tới người khác
        self.assertEqual(len(self.asked), 1)

    def test_a_broken_source_is_left_alone_for_a_while(self):
        keep, load = self.hub.minds.info._keep, self.slow(market.Offline("mất mạng"), [3])
        self.hub.db.keep("thử", [1])
        self.assertEqual(together(6, lambda: keep("thử", 0, load)), [[1]] * 6)      # mọi người dùng bản cũ
        self.assertEqual(len(self.asked), 1)
        with mock.patch.object(house.time, "time", return_value=time.time() + house.REST + 1):
            self.assertEqual(keep("thử", 0, load), [3])
        self.assertIsNone(keep("chưa từng có", 60, self.slow(market.NotFound("x"))))

    def test_one_slow_source_does_not_hold_the_others(self):
        keep, go = self.hub.minds.info._keep, threading.Event()
        t = threading.Thread(target=lambda: keep("chậm", 60, lambda: go.wait(5) and [1]))
        t.start()
        self.addCleanup(t.join)
        self.addCleanup(go.set)
        at = time.monotonic()
        self.assertEqual(keep("nhanh", 60, lambda: [2]), [2])
        self.assertLess(time.monotonic() - at, 2)

    def test_nobody_waits_forever_for_a_stuck_source(self):
        self.hub.turn.wait, go = .1, threading.Event()
        t = threading.Thread(target=lambda: self.hub.figures("kẹt", 60, lambda: go.wait(5) and [1]))
        t.start()
        self.addCleanup(t.join)
        self.addCleanup(go.set)
        time.sleep(.05)
        self.assertEqual(self.hub.figures("kẹt", 60, lambda: [2]), [2])

    def test_two_people_on_one_symbol_ask_once(self):
        keep, load = self.hub.minds.press._keep, self.slow([5])
        self.assertEqual(together(6, lambda: keep("now.FPT", 12, 300, load)), [[5]] * 6)
        self.assertEqual(len(self.asked), 1)

    def test_the_candle_score_is_explained_once_until_the_market_is_scored_again(self):
        an, board, press = self.house.open(self.member("an")).person, self.hub.minds.board, self.hub.minds.press
        board.X = np.random.default_rng(1).random((60, len(candles.FEATURES)))
        score = lambda s: press.read(an.sv, "vn", s)["candles"]["score"]
        with mock.patch.object(market, "fetch", kit.fake_market.fetch), mock.patch.object(press.nen, "why", wraps=press.nen.why) as why:
            first = score("FPT")
            self.assertTrue(first["why"])
            self.assertEqual((score("FPT"), why.call_count), (first, 1))
            self.assertNotEqual(score("VCB")["why"], first["why"])
            board.X = board.X[:30].copy()
            score("FPT")
        self.assertEqual(why.call_count, 3)

    def test_nobody_waits_while_the_price_board_is_being_refreshed(self):
        board, go, started = self.hub.minds.board, threading.Event(), threading.Event()
        rows = {f"Q{i}": [10.0, 10.0] + [None] * 5 + [0] * 7 for i in range(120)}

        def source():
            started.set()
            go.wait(5)
            return {**rows, "FPT": rows["Q1"]}, "2026-12-31"
        board._ssi, board.live_memo = source, (time.time() - 300, rows, "SSI", "2026-12-31")
        t = threading.Thread(target=board.live)
        t.start()
        self.addCleanup(t.join)
        self.addCleanup(go.set)
        self.assertTrue(started.wait(5))
        at = time.monotonic()
        self.assertNotIn("FPT", board.live()[1])      # bản đang có, dùng tạm
        self.assertLess(time.monotonic() - at, 1)
        go.set()
        t.join()
        self.assertIn("FPT", board.live()[1])

    def test_prices_of_the_whole_market_come_in_before_anybody_opens_the_board(self):
        live, listed = self.hub.live, {r["s"] for r in kit.LISTED}
        self.assertEqual(live.wanted("vn"), set())      # mất kết nối thì chỉ hỏi những mã có người cần
        live.mode["vn"] = "live"
        self.assertEqual((live.wanted("vn"), live.wanted("crypto") & listed), (listed, set()))

    def test_every_reader_leaves_the_shared_picture_as_it_was(self):
        """Mọi người nhận cùng một bản, nên nơi nào ghi thêm gì vào đó thì người khác sẽ thấy."""
        an, minds = self.house.open(self.member("an")).person, self.hub.minds
        now = {"mom20": .03, "mom60": .05, "mom120": .1, "ma200": .08, "kalman": .5, "breadth": .6, "dbreadth": .05, "state": .4, "vol": -4.2}
        trend = {**now, "now": now, "states": [.1, .2, .7], "inner": .4, "vol": .01, "vol_pct": .4, "absorb_pct": .6, "run": 12}
        sectors = [{"name": f"Ngành {i}", "r20": .01 * i, "r60": .02 * i, "top": ["FPT", "VCB"], "all": ["FPT", "VCB"]} for i in range(7)]
        minds.ml.table = lambda want=None: {"ready": True, "busy": False, "day": "2026-12-31", "rows": {}, "out": {}, "trend": trend, "sectors": sectors}
        for i, title in enumerate(("FPT báo lãi tăng mạnh", "Cổ phiếu VCB giảm sàn", "Lãi suất điều hành giữ nguyên")):
            self.hub.db.run("INSERT INTO news(id,market,at,source,title,text,url,grp,syms) VALUES(?,'vn',?,'Báo',?,'','','Thị trường','')", str(i), market.now_vn().isoformat()[:16], title)
        with mock.patch.object(market, "fetch", kit.fake_market.fetch):
            picture = minds.view.build("vn", "real")
            was = copy.deepcopy(picture)
            self.assertTrue(picture["verdict"] and picture["news"]["stories"] and picture["sectors"])
            for slot in ("sang", "chieu"):
                self.assertTrue(an.daily.blocks(slot))
            self.assertGreaterEqual(len(minds.forum.read()["seats"]), 4)
            self.assertIn("tin tốt", " ".join(minds.view.lines("vn")[0]))
            self.assertIs(minds.view.build("vn", "real"), picture)
        self.assertEqual(picture, was)

    def test_the_same_news_is_told_once_even_after_a_restart(self):
        db = self.house.open(self.member("an")).person.db
        first = Bus(db)
        with mock.patch.object(db, "get", wraps=db.get) as read:
            self.assertEqual([first.say("thủng dừng lỗ", key="dung.1") for _ in range(5)], [True, False, False, False, False])
            self.assertEqual(read.call_count, 1)      # giá nằm dưới dừng lỗ cả buổi thì không đọc lại sổ ở từng nhịp giá
        self.assertFalse(Bus(db).say("thủng dừng lỗ", key="dung.1"))

    def test_news_that_could_not_be_written_down_is_told_next_time(self):
        db = self.house.open(self.member("an")).person.db
        bus = Bus(db)
        with mock.patch.object(db, "put", side_effect=sqlite3.OperationalError("đầy")), self.assertRaises(sqlite3.OperationalError):
            bus.say("tới mục tiêu", key="dich.1")
        self.assertTrue(bus.say("tới mục tiêu", key="dich.1"))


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
            kit.plug(p, self.key)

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
