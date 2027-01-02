"""Đặt lại tiền ảo với giá giả và hai sổ trong bộ nhớ, không phụ thuộc giờ mở cửa."""
import unittest
from unittest.mock import Mock, patch

from server.core.db import DB, PaperDB, PastDB
from server.core.market import Offline
from server.core.practice import Practice
from server.core.service import Service


class ResetPractice(unittest.TestCase):
    def test_new_round_only_replaces_the_selected_practice_book(self):
        db = DB(":memory:")
        self.addCleanup(db.con.close)
        prices = Mock(status={"vn": None, "crypto": None})
        prices.bars.side_effect = Offline
        prices.index.return_value = {"d": [], "c": []}
        prices.info.return_value = {"n": "Mã mẫu", "x": "HOSE"}
        real, paper = Service(db, prices), Practice(PaperDB(db), prices)
        cases = [("vn", "FPT", 100, 70_000_000, 25_000_000), ("crypto", "SOLUSDT", 2, 3200.75, 900.5)]
        for market, symbol, qty, initial, _ in cases:
            real.save_tx(market, {"kind": "deposit", "ts": "2026-01-05T09:00", "amount": initial * 2})
            db.set_plan(market, symbol, 90, 120)
            paper.start(market, initial)
            prices.quotes.return_value = {symbol: {"price": 100, "board": "HOSE"}}
            buy = {"kind": "buy", "symbol": symbol, "qty": qty, "stop": 90, "tag": "Thử"}
            with patch("server.core.practice.session", return_value="open"):
                paper.save_tx(market, buy)
            with patch("server.core.practice.session", return_value="closed"):
                paper.save_tx(market, buy)

        def real_books():
            return [(real.history(m), db.plans(m)) for m in ("vn", "crypto")]

        original = real_books()
        for market, symbol, _, initial, new in cases:
            with self.subTest(market=market):
                prices.quotes.return_value = {symbol: {"price": 100, "board": "HOSE"}}
                other = "crypto" if market == "vn" else "vn"
                untouched = paper.history(other)
                old = paper.db.txs(market)
                waiting, = paper.queue(market)
                self.assertGreater(waiting["hold"], 0)
                paper.start(market, new)

                fresh = paper.state(market)
                self.assertEqual(fresh["summary"]["cash"], new)
                self.assertEqual(fresh["summary"]["free"], new)
                self.assertEqual(fresh["positions"], [])
                self.assertEqual(fresh["queue"], [])
                self.assertEqual(fresh["count"], 1)
                first, = fresh["rounds"]
                self.assertEqual((first["start"], first["trades"]), (initial, 1))
                archived = PastDB(db, first["n"])
                self.assertEqual(archived.txs(market), [dict(tx, market=market + archived.tail) for tx in old])
                self.assertEqual([o["id"] for o in archived.orders(market, "cancel")], [waiting["id"]])
                self.assertEqual(paper.history(other), untouched)
                self.assertEqual(real_books(), original)
