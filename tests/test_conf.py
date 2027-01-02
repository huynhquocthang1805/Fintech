"""Cài đặt, nhật ký lỗi và giới hạn file nhập của bản web. Không mở máy chủ, không dùng internet."""
import io
import sys
import tempfile
import threading
import traceback
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import cloud_kit as kit
from cloud import conf, quiet
from core import sheet


class Settings(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="so-thu-", ignore_cleanup_errors=True)))

    def read(self, **more):
        return conf.read({k: v for k, v in kit.settings(self.root, **{f"SO_GIAO_DICH_{k}": v for k, v in more.items()}).items() if v is not None})

    def wrong(self, *words, **more):
        with self.assertRaises(conf.Wrong) as e:
            self.read(**more)
        for w in words:
            self.assertIn(w, str(e.exception))

    def test_a_trial_on_this_computer(self):
        c = self.read()
        self.assertEqual((c.address, c.port, c.plain), ("127.0.0.1", 8000, True))
        self.assertNotIn(kit.SECRET, repr(c))

    def test_a_real_server_sits_behind_an_https_proxy(self):
        c = self.read(TEN_MIEN="So.ViDu.vn, www.so.vidu.vn", PROXY="172.29.41.0/28", DIA_CHI="0.0.0.0:8000")
        self.assertEqual((c.plain, sorted(c.hosts)), (False, ["so.vidu.vn", "www.so.vidu.vn"]))
        self.wrong("PROXY", TEN_MIEN="so.vidu.vn")
        self.wrong("PROXY", DIA_CHI="0.0.0.0:8000")
        self.wrong("PROXY", TEN_MIEN="so.vidu.vn", PROXY="0.0.0.0/0")
        self.wrong("PROXY", TEN_MIEN="so.vidu.vn", PROXY="caddy")
        self.assertFalse(self.read(PROXY="127.0.0.1").plain)      # có máy đứng trước thì cookie phải đi qua HTTPS, kể cả trên máy này

    def test_every_missing_setting_is_named(self):
        for k in ("DATA", "SAO_LUU", "BI_MAT", "TEN_MIEN"):
            self.wrong(f"SO_GIAO_DICH_{k}", **{k: None})
            self.wrong(f"SO_GIAO_DICH_{k}", **{k: "  "})

    def test_folders(self):
        self.wrong("đường dẫn đầy đủ", DATA="so")
        for a, b in (("x", "x"), ("x", "x/luu"), ("x/so", "x"), ("x/../y", "y")):
            self.wrong("tách riêng", DATA=str(self.root / a), SAO_LUU=str(self.root / b))
        (self.root / "so").mkdir()
        (self.root / "so" / "du-lieu.db").write_bytes(b"")
        self.wrong("máy cá nhân")

    def test_secrets(self):
        for bad in ("ngan", "a" * 64, "mat khau cua toi", kit.SECRET + " ngan", "đ" * 50):
            self.wrong("BI_MAT", BI_MAT=bad)
        new = kit.SECRET[::-1]
        self.assertEqual(self.read(BI_MAT=f"{new}, {kit.SECRET}").secrets, (new, kit.SECRET))      # đang đổi khóa: cái đầu để mã hóa
        f = self.root / "bi-mat"
        f.write_text(new + "\n" + kit.SECRET + "\n", encoding="utf-8")
        self.assertEqual(self.read(BI_MAT=None, BI_MAT_FILE=str(f)).secrets, (new, kit.SECRET))
        self.wrong("một trong hai", BI_MAT_FILE=str(f))
        self.wrong("Không đọc được", BI_MAT=None, BI_MAT_FILE=str(self.root / "khong-co"))

    def test_hosts_and_addresses(self):
        for bad in ("https://so.vidu.vn", "so.vidu.vn/", "so vidu", "*.vidu.vn", "-a.vn", "a" * 300):
            self.wrong("tên miền", TEN_MIEN=bad)
        for bad in ("8000", "127.0.0.1", "127.0.0.1:x", "127.0.0.1:70000", ":8000"):
            self.wrong("DIA_CHI", DIA_CHI=bad)


class Quiet(unittest.TestCase):
    def setUp(self):
        for where, name in ((quiet.traceback, "print_exc"), (sys, "excepthook"), (sys, "unraisablehook"), (threading, "excepthook")):
            self.addCleanup(setattr, where, name, getattr(where, name))
        quiet.ROWS.clear()
        self.addCleanup(quiet.ROWS.clear)
        quiet.begin()
        self.err = self.enterContext(mock.patch("sys.stderr", new_callable=io.StringIO))

    def test_what_went_wrong_is_told_without_what_was_inside(self):
        def work():
            raise ValueError("An mua 1000 FPT, khóa AIza-bi-mat")
        try:
            work()
        except ValueError:
            traceback.print_exc()
        t = threading.Thread(target=work)
        t.start()
        t.join()
        said = self.err.getvalue()
        self.assertEqual(said.count("lỗi ValueError ở test_conf.py:"), 2)
        for hidden in ("FPT", "AIza", "1000"):
            self.assertNotIn(hidden, said + str(quiet.rows()))

    def test_the_same_fault_is_counted_not_repeated(self):
        for _ in range(50):
            try:
                raise KeyError("x")
            except KeyError:
                traceback.print_exc()
        self.assertEqual((quiet.rows()[0]["n"], quiet.rows()[0]["kind"]), (50, "KeyError"))
        self.assertLessEqual(self.err.getvalue().count("\n"), 2)


class Files(unittest.TestCase):
    """File lệnh người dùng nhập vào."""

    def book(self, cells):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("xl/workbook.xml", '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="a" sheetId="1" r:id="rId1"/></sheets></workbook>')
            z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
            z.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{cells}</sheetData></worksheet>')
        return out.getvalue()

    def test_a_cell_far_to_the_right_does_not_make_a_huge_row(self):
        raw = self.book('<row r="1"><c r="A1" t="inlineStr"><is><t>a</t></is></c><c r="XFD1" t="inlineStr"><is><t>b</t></is></c><c r="ZZZZZZZ1" t="inlineStr"><is><t>c</t></is></c></row>')
        self.assertLessEqual(max(map(len, sheet.read(raw, "a.xlsx"))), sheet.COLS)

    def test_a_small_file_that_unpacks_to_a_huge_one(self):
        raw = self.book("<row>" + " " * 3_000_000 + "</row>")
        self.assertLess(len(raw), 10_000)
        with mock.patch.object(sheet, "UNPACKED", 1_000_000), self.assertRaises(ValueError):
            sheet.read(raw, "a.xlsx")

    def test_rows_can_be_limited(self):
        text = "\n".join("a,b" for _ in range(50))
        self.assertEqual(len(sheet.read(text.encode(), "a.csv")), 50)
        with mock.patch.object(sheet, "MOST", 20), self.assertRaises(ValueError):
            sheet.read(text.encode(), "a.csv")


if __name__ == "__main__":
    unittest.main()
