"""Ngày nghỉ lễ của HOSE và HNX: danh sách từng năm, ngày hàng và tiền về, bản tin tự động, câu báo khi thiếu danh sách."""
import json
import sys
import unittest
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

SERVER = Path(__file__).resolve().parents[1] / "server"
sys.path.insert(0, str(SERVER))
from core import daily, holidays, ledger, live, market, service      # noqa: E402

VN = market.VN_TZ


class Lists(unittest.TestCase):
    def test_every_year_has_weekdays_of_that_year_and_official_links(self):
        for year, x in json.loads((SERVER / "core" / "lich-nghi.json").read_text("utf-8"))["nam"].items():
            for d, name in x["ngay"].items():
                with self.subTest(day=d):
                    self.assertEqual((d[:4], date.fromisoformat(d).weekday() < 5, bool(name)), (year, True, True))
            self.assertEqual(list(x["ngay"]), sorted(x["ngay"]))
            links = [s["link"] for s in x["nguon"] if s["link"]]
            self.assertTrue(links and all(u.startswith(("https://www.hnx.vn/", "https://staticfile.hsx.vn/")) for u in links))

    def test_2027_matches_the_notices(self):
        self.assertEqual([d[5:] for d in holidays.YEARS[2027]], ["01-01", "02-04", "02-05", "02-08", "02-09", "02-10", "04-16", "04-30", "05-03", "07-27", "09-02", "09-03", "11-24"])


class Sessions(unittest.TestCase):
    def test_settlement_skips_the_official_days(self):
        for bought, due in (("2026-12-30", "2027-01-04"), ("2027-02-01", "2027-02-03"), ("2027-02-02", "2027-02-11"), ("2027-02-03", "2027-02-12"), ("2027-04-14", "2027-04-19"),
                            ("2027-04-28", "2027-05-04"), ("2027-07-26", "2027-07-29"), ("2027-08-31", "2027-09-06"), ("2026-02-12", "2026-02-23"), ("2025-12-31", "2026-01-06")):
            with self.subTest(bought=bought):
                self.assertEqual(ledger.settle_day(bought).isoformat(), due)

    def test_next_session_after_the_last_one_before_tet(self):
        self.assertEqual(ledger.trade_day(datetime(2027, 2, 3, 14, 0, tzinfo=VN)).isoformat(), "2027-02-03")
        self.assertEqual(ledger.trade_day(datetime(2027, 2, 3, 15, 0, tzinfo=VN)).isoformat(), "2027-02-11")

    def test_shares_bought_before_tet_stay_pending_until_the_real_date(self):
        tx = {"id": 1, "ts": "2027-02-02T10:00", "kind": "buy", "symbol": "FPT", "qty": 100, "price": 100, "fee": 0, "tax": 0, "amount": None, "stop": None, "target": None, "tag": None, "note": None}
        pending = lambda now: ledger.build([tx], "vn", now)["positions"]["FPT"]["pending"]
        self.assertEqual([pending(t) for t in ("2027-02-04T13:00", "2027-02-10T13:00", "2027-02-11T11:00", "2027-02-11T12:00")], [100, 100, 100, 0])

    def test_money_that_landed_after_tet_is_noted_even_if_the_app_was_closed_for_days(self):
        tx, notes = {"id": 7, "ts": "2027-02-03T10:00", "kind": "sell", "symbol": "FPT", "qty": 100, "price": 100, "fee": 0, "tax": 0, "amount": None}, []
        sv = service.Service(SimpleNamespace(txs=lambda m: [tx], note=lambda *a, **k: notes.append((a[1], k["at"], k["key"]))), None)
        for now in (datetime(2027, 2, 12, 11, 0, tzinfo=VN), datetime(2027, 2, 17, 9, 0, tzinfo=VN)):
            with mock.patch.object(service, "now_vn", return_value=now), mock.patch.object(ledger, "flow", return_value=[]):
                sv.arrivals("vn")
        self.assertEqual(notes, [("settle", "2027-02-12T12:00", "ve.7")])

    def test_no_briefing_and_no_price_line_on_a_holiday(self):
        d = daily.Daily(SimpleNamespace(db=SimpleNamespace(get=lambda k: None)), None, None, None, None)
        lines = live.Live.__new__(live.Live)
        for day, want in ((date(2027, 2, 5), (None, False, "closed")), (date(2027, 2, 11), ("sang", True, "open")), (date(2027, 4, 16), (None, False, "closed"))):
            now = datetime(day.year, day.month, day.day, 9, 30, tzinfo=VN)
            with self.subTest(day=day), mock.patch.object(daily, "now_vn", return_value=now), mock.patch.object(market, "now_vn", return_value=now):
                self.assertEqual((d.due(), lines.active("vn"), market.session("vn")), want)


class Missing(unittest.TestCase):
    def test_warns_two_weeks_before_a_year_without_a_list(self):
        self.assertEqual([holidays.missing(d) for d in (date(2026, 12, 31), date(2027, 6, 1), date(2027, 12, 17))], [None] * 3)
        self.assertEqual([holidays.missing(d) for d in (date(2027, 12, 18), date(2028, 1, 3), date(2025, 12, 1))], [2028, 2028, 2025])
        self.assertIsNone(holidays.warning(date(2027, 2, 1)))
        self.assertIn("năm 2028", holidays.warning(date(2027, 12, 20)))

    def test_a_year_without_a_list_still_knows_the_fixed_days(self):
        self.assertEqual([ledger.working(date.fromisoformat(d)) for d in ("2028-05-01", "2028-05-02", "2025-11-24", "2028-11-24")], [False, True, True, False])

    def test_the_to_do_list_says_so_for_shares_only(self):
        with mock.patch.object(service, "now_vn", return_value=datetime(2027, 12, 20, 9, 30, tzinfo=VN)):
            self.assertEqual([[x["text"] for x in service.Service._calendar(m)] for m in ("vn", "crypto")], [[holidays.warning(date(2027, 12, 20))], []])
        with mock.patch.object(service, "now_vn", return_value=datetime(2027, 6, 1, 9, 30, tzinfo=VN)):
            self.assertEqual(service.Service._calendar("vn"), [])

    def test_the_daily_job_tells_once_per_missing_year(self):
        said, box = [], {"vault": {"on": False}, "daily.conf": {"on": False}}
        d = daily.Daily(SimpleNamespace(db=SimpleNamespace(get=box.get), mk=None), None, None, None, SimpleNamespace(say=lambda text, *a, **k: said.append((text, *a, k))))
        for now in (datetime(2027, 6, 1, 9, 30, tzinfo=VN), datetime(2027, 12, 20, 9, 30, tzinfo=VN)):
            with mock.patch.object(daily, "now_vn", return_value=now), mock.patch.object(daily.tidy, "due", return_value=False):
                d.once()
        self.assertEqual([(x[0], x[3]) for x in said], [(holidays.warning(date(2027, 12, 20)), "lich-nghi.2028")])


if __name__ == "__main__":
    unittest.main()
