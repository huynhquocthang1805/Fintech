"""Ví dụ tự đặt và kiểm tra bộ nhãn công khai, không cần internet."""
import csv
from pathlib import Path
from types import SimpleNamespace
import unittest

from server.core import news, newsroom
from research.tin import tag_trial


class Tone(unittest.TestCase):
    def test_outcomes(self):
        for label, cases in {
            "good": ["ABC giảm lỗ", "ABC thu hẹp khoản lỗ", "ABC thoát lỗ", "ABC không còn lỗ",
                     "Khoản lỗ giảm mạnh", "Lợi nhuận không giảm", "Công ty không bị phạt", "Giảm bán ròng",
                     "Khối ngoại mua ròng", "Cổ phiếu tăng khi giá dầu lao dốc", "Lãi suất giảm", "Bitcoin rallies"],
            "bad": ["ABC lãi giảm", "ABC lãi sau thuế sụt mạnh", "ABC chưa thoát lỗ", "Lợi nhuận không tăng",
                    "Lỗ tăng", "Doanh thu tăng nhưng lãi giảm", "Giá cổ phiếu không tăng",
                    "Vì sao cổ phiếu giảm mạnh?", "Cổ phiếu bị bán tháo", "Bitcoin crashes"],
            "flat": ["Giám đốc đăng ký mua cổ phiếu", "Liệu cổ phiếu sẽ tăng?", "Cổ phiếu có tăng?",
                     "Điều kiện đăng ký giao dịch", "Mã ABC ghi nhận doanh thu 3 tỷ đồng", "", None],
        }.items():
            for title in cases:
                with self.subTest(title=title):
                    self.assertEqual(news.label(news.score(title)), label)

    def test_legacy_inputs(self):
        self.assertGreater(news.score("", "Doanh thu tăng mạnh"), 0)
        self.assertLessEqual(abs(news.score("Lợi nhuận tăng", "Giá giảm")), 1)
        self.assertIn("Thị trường chứng khoán", news.topics("Cổ phiếu"))
        self.assertEqual(news.cluster([{"title": "cổ phiếu"}, {"title": "cổ phiếu"}]), [[0, 1]])

    def test_tickers(self):
        watch = {"VCB", "DIG", "HCM", "SJC", "GEX", "GEE", "HAG", "ABC", "BTC", "VND", "CEO", "F88"}
        room = SimpleNamespace(core=lambda market: watch)

        def tag(t):
            return tag_trial.Newsroom.tag(room, "vn", t, watch)

        self.assertEqual(tag("Vietcombank và HAGL"), ["HAG", "VCB"])
        self.assertEqual(tag("Chủ tịch DIG vừa họp ở TP.HCM"), ["DIG"])
        self.assertEqual(tag("Giá vàng miếng SJC tại TP.HCM"), [])
        self.assertEqual(tag("Cổ phiếu SJC"), ["SJC"])
        self.assertEqual(tag("Gelex Electric công bố"), ["GEE"])
        self.assertEqual(tag("CEO phát biểu về giá 30.000 VND"), [])
        self.assertEqual(tag("VietinBank và F88"), ["F88"])
        self.assertEqual(tag("xABCy"), [])
        self.assertEqual(newsroom.Newsroom.tag(room, "crypto", "BTC tăng", watch), ["BTC"])

    def test_manifest(self):
        with (Path(__file__).resolve().parents[1] / "research/tin/labels.tsv").open(encoding="utf8") as f:
            data = list(csv.DictReader(f, delimiter="\t"))
        self.assertEqual(len(data), 600)
        for field in ("url", "digest"):
            self.assertEqual(len({d[field] for d in data}), 600)
        self.assertEqual(sum(d["second"] != "." for d in data), 100)
        self.assertEqual(sorted(d["day"] for d in data), [d["day"] for d in data])
        self.assertLess(data[359]["day"], data[360]["day"])
        for d in data:
            self.assertIn(d["tone"], ("-", "0", "+"))
            self.assertIn(d["second"], ("-", "0", "+", "."))
            if d["symbols"]:
                self.assertRegex(d["symbols"], r"^[A-Z][A-Z0-9]{2}(,[A-Z][A-Z0-9]{2})*$")
