"""Hai người dùng chung một máy chủ: phần chung chạy một lần, chuyện của ai người nấy nhận. Không dùng tới internet."""
import itertools
import json
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

from core import guard, llm, market, signals
from core.db import DB
from core.live import WIDE, Sub
from core.people import Person, Shared

LISTED = [{"s": s, "n": f"Công ty {s}", "x": "HOSE"} for s in ("DGC", "FPT", "PNJ", "REE", "VCB")]      # DGC, PNJ, REE không nằm trong danh sách theo dõi có sẵn
BUY = {"kind": "buy", "symbol": "DGC", "ts": "2026-12-21T10:00", "qty": 100, "price": 100, "stop": 95, "target": 120}


class TwoPeople(unittest.TestCase):
    def setUp(self):
        self.enterContext(mock.patch.object(market, "fetch", side_effect=market.Offline("bị chặn")))
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="so-thu-", ignore_cleanup_errors=True)))
        self.opened = []
        self.addCleanup(lambda: [db.con.close() for db in self.opened])
        db = self.db("chung")
        self.hub = Shared(db, llm.Settings(db))
        self.hub.market.listed["vn"] = (time.time() + 9e9, LISTED)
        self.an, self.binh = (Person(self.db(name), self.hub) for name in ("an", "binh"))
        for p in (self.an, self.binh):
            self.hub.join(p)
            for m, cash in (("vn", 1e8), ("crypto", 1e4)):
                p.sv.save_tx(m, {"kind": "deposit", "ts": "2026-12-01T09:00", "amount": cash})
        self.an.sv.save_tx("vn", BUY)
        self.fresh()

    def db(self, name):
        self.opened.append(DB(self.folder / f"{name}.db"))
        return self.opened[-1]

    def fresh(self):
        for p in (self.an, self.binh):
            p.guard.changed()
        self.hub.live.fresh()

    def heard(self, p):
        return [r["text"] for r in p.bus.rows]

    # ----- chuyện của ai người nấy nhận -----

    def test_a_stop_is_told_only_to_the_one_who_holds(self):
        for px in (99, 94.9, 94.8):
            self.hub.patrol.tick("vn", "DGC", px)
        self.assertEqual(len(self.heard(self.an)), 1)      # mỗi mức dừng lỗ chỉ báo một lần trong ngày
        self.assertIn("thủng dừng lỗ", self.heard(self.an)[0])
        self.assertEqual(self.heard(self.binh), [])

    def test_an_alert_fires_once_and_only_for_its_owner(self):
        for p, price in ((self.an, 50), (self.binh, 60)):
            p.sv.db.run("INSERT INTO alert(market,symbol,op,price,made) VALUES('vn','PNJ','<=',?,'2026-12-31')", price)
        self.fresh()
        for px in (55, 54, 53):
            self.hub.patrol.tick("vn", "PNJ", px)
        self.assertEqual((len(self.heard(self.an)), len(self.heard(self.binh))), (0, 1))

    def test_a_page_hears_only_its_owner(self):
        live = self.hub.live
        an, binh = (live.join(Sub(p.guard, "vn", False, ())) for p in (self.an, self.binh))
        self.an.bus.say("chuyện riêng của An")
        self.assertEqual(([r["text"] for r in an.notes], list(binh.notes)), (["chuyện riêng của An"], []))

    def test_a_page_never_shows_what_the_other_holds(self):
        live = self.hub.live
        an, binh = (live.join(Sub(p.guard, "vn", False, ())) for p in (self.an, self.binh))
        live.rows["vn"].update({"DGC": [100] * 14, "FPT": [90] * 14})
        for s in ("DGC", "FPT"):
            live.mark("vn", s)
        self.assertEqual(an.dirty, {"DGC", "FPT"})      # FPT nằm trong danh sách theo dõi có sẵn của cả hai
        self.assertEqual(binh.dirty, {"FPT"})
        self.assertNotIn("DGC", live.own(binh))
        self.assertIn("DGC", live.wanted("vn"))          # nhưng máy chủ vẫn phải nhận giá DGC để canh cho An

    def test_the_whole_market_does_not_show_a_strange_symbol_somebody_holds(self):
        """An giữ một chứng quyền và một coin không có trên bảng chung: trang Bảng giá của Bình không được thấy hai mã đó."""
        live, board = self.hub.live, self.hub.minds.board
        board.codes, board.coin_memo = frozenset({"FPT", "DGC"}), (0, {"BTCUSDT": [1] * 14})
        board.live_memo = (time.time() + 9e9, live.rows["vn"], "SSI", "2026-12-31")
        for s in ("CFPT2501", "FPT"):
            self.an.sv.db.run("INSERT OR REPLACE INTO watch VALUES('vn',?,0)", s)
        self.an.sv.db.run("INSERT INTO watch VALUES('crypto','LAUSDT',0)")
        self.fresh()
        for m, strange, known in (("vn", "CFPT2501", "FPT"), ("crypto", "LAUSDT", "BTCUSDT")):
            an, binh = (live.join(Sub(p.guard, m, True, ())) for p in (self.an, self.binh))
            live.rows[m].update({strange: [100] * 14, known: [90] * 14})
            for s in (strange, known):
                live.mark(m, s)
            late = live.join(Sub(self.binh.guard, m, True, ()))
            self.assertEqual((an.dirty >= {strange, known}, strange in binh.dirty, known in binh.dirty, strange in late.dirty, known in late.dirty), (True, False, True, False, True), m)
        live._splash("CFPT2501", ["10:00:00", "", "B", 100, 1e5, 9.9])
        self.assertEqual([len(x.big) for x in live.subs if x.m == "vn" and x.who is self.binh.guard], [0, 0])
        self.assertEqual(set(board.common()), {"FPT"})
        self.assertNotIn("CFPT2501", board.table("vn")["live"])

    def test_prices_come_in_for_everything_anybody_holds(self):
        self.binh.sv.save_tx("vn", {**BUY, "symbol": "REE", "price": 60, "stop": 55, "target": None})
        self.fresh()
        self.assertEqual(self.hub.live.always("vn"), {"DGC", "REE"})      # chưa ai mở trang: chỉ những mã phải canh
        self.hub.live.join(Sub(self.binh.guard, "vn", False, ()))
        self.assertLessEqual({"DGC", "REE", "FPT"}, self.hub.live.always("vn"))

    def test_a_symbol_opened_again_misses_no_trade(self):
        """Nhiều mã được xem thì mã cũ thôi được giữ từng lệnh. Xem lại mã đó thì các lệnh khớp trong lúc ấy vẫn phải có."""
        live, press, done, others = self.hub.live, self.hub.minds.press, [], [f"X{i}" for i in range(13)]
        live.mode["vn"], live.joined["vn"] = "live", {"FPT", *others}
        live.rows["vn"]["FPT"] = [100.0, 99.0, 106.0, 92.0, 100.0, 100.0, 100.0, 0, 0, 0, 0, None, None, None]

        def trade(i):
            done.append({"sym": "FPT", "time": f"10:00:{i:02d}", "lastPrice": 100, "lastVol": 10, "totalVol": 10 * (i + 1), "side": "B"})
            live._trade(done[-1])
        source = mock.Mock(side_effect=lambda url, timeout=12: list(done))
        seen = lambda: len(press._ticks("FPT")["tape"])
        with mock.patch.object(market, "fetch", source):
            for i in range(3):
                trade(i)
            self.assertEqual(seen(), 3)
            trade(3)
            self.assertEqual((seen(), source.call_count), (4, 1))      # nối tiếp từ đường giá, không hỏi lại nguồn
            for s in others:
                live.watch_tape(s)
            self.assertNotIn("FPT", live.tape)
            trade(4)
            self.assertEqual((seen(), source.call_count), (5, 2))

    def test_a_cut_page_stops_at_once(self):
        sub = self.hub.live.join(Sub(self.an.guard, "vn", False, ()))
        self.hub.live.next(sub)
        sub.cut()
        self.assertTrue(sub.gone and sub.ev.is_set())

    # ----- vòng canh -----

    def test_prices_are_asked_once_for_everybody(self):
        self.binh.sv.save_tx("vn", {**BUY, "symbol": "REE", "price": 60, "stop": 55, "target": None})
        self.fresh()
        asked = []

        def quotes(m, symbols, ttl=None):
            asked.append((m, tuple(symbols)))
            return {"DGC": {"price": 94}, "REE": {"price": 54}}
        with mock.patch.object(self.hub.market, "quotes", quotes):
            self.hub.patrol.once()
        self.assertEqual(asked, [("vn", ("DGC", "REE"))])
        self.assertIn("DGC", self.heard(self.an)[0])
        self.assertIn("REE", self.heard(self.binh)[0])

    def test_one_broken_ledger_does_not_stop_the_others(self):
        self.an.db.run("UPDATE tx SET qty=NULL WHERE symbol='DGC'")
        self.binh.sv.save_tx("vn", {**BUY, "symbol": "REE", "price": 60, "stop": 55, "target": None})
        self.fresh()
        with mock.patch.object(guard.traceback, "print_exc") as told, mock.patch.object(self.hub.market, "quotes", return_value={"REE": {"price": 54}}):
            self.hub.patrol.once()
            self.assertIn("REE", self.hub.live.always("vn"))
        told.assert_called()
        self.assertEqual(len(self.heard(self.binh)), 1)

    def test_a_changed_ledger_is_read_again_within_seconds(self):
        g, now = self.binh.guard, time.time()
        self.assertEqual(g.vital("vn"), set())
        self.binh.sv.save_tx("vn", {**BUY, "symbol": "REE", "price": 60, "stop": 55, "target": None})
        with mock.patch.object(guard.time, "time", return_value=now + 2):
            self.assertEqual(g.vital("vn"), set())
        with mock.patch.object(guard.time, "time", return_value=now + 4):
            self.assertEqual((g.vital("vn"), set(g.rules("vn"))), ({"REE"}, {"REE"}))
            self.assertIn("REE", g.symbols("vn"))
            with mock.patch.object(g, "_read", side_effect=AssertionError("sổ không đổi thì không đọc lại")):
                g.rules("vn")
        with mock.patch.object(guard.time, "time", return_value=now + 30), mock.patch.object(g, "_read", side_effect=AssertionError("sổ không đổi thì không đọc lại")):
            g.rules("vn")

    def test_only_the_owner_of_the_computer_backs_up_to_its_folders(self):
        """Bản web không được ghi sổ của ai ra thư mục sao lưu của máy, dù là trước hay sau 15 giờ."""
        for hour in (9, 16):
            now = datetime(2026, 12, 30, hour, tzinfo=market.VN_TZ)
            for alone in (True, False):
                d = self.an.daily
                d.alone = alone
                self.an.db.put("vault", {})
                with mock.patch("core.daily.now_vn", return_value=now), mock.patch.object(d, "due", return_value=None), mock.patch.object(d, "save") as save, mock.patch("core.daily.tidy.sweep") as sweep, mock.patch("core.daily.tidy.due", return_value=True):
                    d.once()
                self.assertEqual((save.called, sweep.call_args.args[1] is self.hub.market), (alone, alone), (hour, alone))

    # ----- phần tính chung -----

    def test_signals_are_worked_out_once(self):
        n = 260
        bars = {"d": [f"{2026 - (n - i) // 250}-{(i % 12) + 1:02d}-{(i % 28) + 1:02d}" for i in range(n)], "t": list(range(n)), **{k: [100.0 + i % 7 for i in range(n)] for k in "ohlc"}, "v": [1000.0] * n}
        with mock.patch.object(self.hub.market, "bars", return_value=bars), mock.patch.object(signals, "indicators", wraps=signals.indicators) as work:
            self.assertIs(self.an.sv.signal("vn", "FPT"), self.binh.sv.signal("vn", "FPT"))
            self.assertIs(self.an.pr.signal("vn", "FPT"), self.binh.pr.signal("vn", "FPT"))
        self.assertEqual(work.call_count, 1)

    def test_trust_in_the_bots_is_kept_in_each_ledger(self):
        with mock.patch.object(self.an.ai, "record", return_value={"bots": []}), mock.patch.object(self.binh.ai, "record", return_value={"bots": []}):
            self.an.ai.trust("vn")
        self.assertIsNone(self.hub.db.cached("trust.vn")[1])
        self.assertIsNone(self.binh.db.cached("trust.vn")[1])

    def test_many_coins_still_all_get_prices(self):
        class Fake:
            def __init__(self, url):
                asked.append(url)

            ready = staticmethod(lambda gap: False)
            close = staticmethod(lambda: None)
        live, asked = self.hub.live, []
        for n, many in ((3, False), (WIDE + 5, True)):
            sub = live.join(Sub(self.an.guard, "crypto", False, [f"C{i}USDT" for i in range(n)]))
            with mock.patch("core.live.Wire", Fake), mock.patch.object(live, "active", side_effect=lambda m: False), mock.patch("core.live.time.time", side_effect=itertools.count(1e9, 2).__next__):
                live._hold_crypto("wss://thu")
            self.assertEqual(asked[-1].endswith("!miniTicker@arr"), many)
            self.assertLessEqual({f"C{i}USDT" for i in range(n)}, live.joined["crypto"])
            live.leave(sub)


class OneBadCoin(unittest.TestCase):
    def test_the_other_coins_keep_their_price(self):
        """Binance từ chối cả lô nếu có một mã không tồn tại."""
        asked = []

        def fetch(url, timeout=12):
            if "okx" in url or "api.binance.com" in url:
                raise market.NotFound(url)
            names = json.loads(unquote(url.split("symbols=")[1].split("&")[0]))
            asked.append(len(names))
            if "HONGUSDT" in names:
                raise market.NotFound(url)
            return [{"symbol": s, "lastPrice": "2", "openPrice": "1", "volume": "3"} for s in names]
        coins = [f"C{i}USDT" for i in range(230)]
        with tempfile.TemporaryDirectory(prefix="so-thu-", ignore_cleanup_errors=True) as tmp, mock.patch.object(market, "fetch", fetch):
            db = DB(Path(tmp) / "thu.db")
            got = market.Market(db)._quotes_crypto(coins[:50] + ["HONGUSDT"] + coins[50:])
            db.con.close()
        self.assertEqual(set(got), set(coins))
        self.assertLessEqual(max(asked), 100)
        self.assertLess(len(asked), 20)


if __name__ == "__main__":
    unittest.main()
