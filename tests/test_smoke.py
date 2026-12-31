"""Kiểm tra nhanh máy chủ trên dữ liệu thử. Không cần internet: mọi đường ra ngoài đều bị chặn.

    python -m unittest discover -s tests
"""
import json
import re
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.parse import urljoin

import run_safe

FOLDERS = ("SO_GIAO_DICH_DATA", "SO_GIAO_DICH_SAO_LUU")
READS = ("state", "tx", "equity", "history", "review", "calendar", "risk", "learn",      # sổ
         "board", "trend", "forum", "newsfeed", "arena", "lab", "daily")                 # thị trường, bot, tin tức
LINKS = {"text/html": r'(?:src|href)="([^"#]+)"', "text/javascript": r"(?:from|import) *\(? *'(\./[^']+)'", "text/css": r"url\(([^)]+)\)"}      # file mà mỗi loại gọi tới


class Guard(unittest.TestCase):
    """Không được chạy nếu sổ hoặc bản sao lưu nằm ở chỗ của sổ thật."""

    def test_refuses_every_folder_outside_temp(self):
        home, temp = Path.home(), Path(tempfile.gettempdir())
        for path in (home / "SoGiaoDich", home / "OneDrive" / "SoGiaoDich", home / "Documents" / "SoGiaoDich", "D:/OneDrive/SoGiaoDich", home / "sogiaodich" / "thu",
                     temp / "SoGiaoDich", temp, temp / "thu" / ".." / ".." / "khac", home / "so-khac"):
            with self.subTest(path=str(path)), self.assertRaises(run_safe.Unsafe):
                run_safe.check(path)

    def test_refuses_a_missing_or_real_variable(self):
        good = run_safe.environment(Path(tempfile.gettempdir()) / "so-thu")
        run_safe.guard(good)
        for name in FOLDERS:
            for value in ("", str(Path.home() / "SoGiaoDich")):
                with self.subTest(name=name, value=value), self.assertRaises(run_safe.Unsafe):
                    run_safe.guard({**good, name: value})

    def test_starts_nothing_when_unsafe(self):
        with mock.patch.object(run_safe, "environment", return_value={}), mock.patch.object(subprocess, "Popen") as start:
            with self.assertRaises(run_safe.Unsafe), run_safe.running():
                pass
        start.assert_not_called()

    def test_kills_a_server_that_opens_another_folder(self):
        started, start = [], subprocess.Popen
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "app.py"
            fake.write_text('import time\nprint("T - Trading: http://127.0.0.1:1/")\nprint("Dữ liệu: C:/SoGiaoDich/du-lieu.db")\ntime.sleep(60)\n', encoding="utf-8")
            with mock.patch.object(run_safe, "APP", fake), mock.patch.object(subprocess, "Popen", side_effect=lambda *a, **k: started.append(start(*a, **k)) or started[0]):
                with self.assertRaises(run_safe.Unsafe), run_safe.running():
                    pass
        self.assertIsNotNone(started[0].poll())


class NoInternet(BaseHTTPRequestHandler):
    """Proxy từ chối mọi yêu cầu."""

    def do_CONNECT(self):
        self.send_error(503)

    do_GET = do_POST = do_CONNECT

    def log_message(self, *args):
        pass


class Smoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        proxy = cls.enterClassContext(ThreadingHTTPServer(("127.0.0.1", 0), NoInternet))
        threading.Thread(target=proxy.serve_forever, daemon=True).start()
        cls.addClassCleanup(proxy.shutdown)
        cls.server = cls.enterClassContext(run_safe.running(f"http://127.0.0.1:{proxy.server_port}"))

    def api(self, name, market="vn", book="real", body=None):
        code, _, raw = run_safe.ask(f"{self.server.url}/api/{name}?market={market}&book={book}", body)
        self.assertEqual(code, 200, raw.decode("utf-8")[:300])
        return json.loads(raw)

    def test_ping(self):
        self.assertEqual(self.api("ping")["app"], "so-giao-dich")

    def test_pages_load_with_every_file_they_use(self):
        todo, seen = ["/", "/mini.html", "/ghep.html"], set()
        while todo:
            path = todo.pop()
            if path in seen:
                continue
            seen.add(path)
            with self.subTest(path=path):
                code, kind, raw = run_safe.ask(self.server.url + path)
                self.assertEqual(code, 200)
                if path == "/":
                    self.assertRegex(raw.decode("utf-8"), "<title>(T - Trading|Sổ giao dịch)")      # tên cũ còn tới khi nhánh giao diện đổi xong
                link = LINKS.get(kind.split(";")[0])
                if link:
                    todo += [urljoin(path, x) for x in re.findall(link, raw.decode("utf-8"))]
        self.assertLessEqual({"/app.js", "/lib.js", "/settings.js", "/vendor/qrcode.js", "/fonts/encode-sans-vietnamese.woff2"}, seen)

    def test_read_endpoints(self):
        for market in ("vn", "crypto"):
            for book in ("real", "paper"):
                for name in READS:
                    with self.subTest(name=name, market=market, book=book):
                        self.api(name, market, book)
        self.assertNotIn("Traceback", "".join(self.server.log))

    def test_real_and_practice_books_are_separate(self):
        self.api("tx", body={"kind": "deposit", "ts": "2026-12-01T09:00", "amount": 100_000_000})
        self.api("paper/start", book="paper", body={"amount": 50_000_000})
        self.assertEqual([self.api("state", book=b)["summary"]["cash"] for b in ("real", "paper")], [100_000_000, 50_000_000])

    def test_recap_opens_before_the_first_purchase(self):
        self.api("tx", market="crypto", body={"kind": "deposit", "ts": "2026-12-01T09:00", "amount": 5000})
        self.assertEqual(self.api("recap", "crypto")["habit"], {"kept": 0, "all": 0, "broke": []})


if __name__ == "__main__":
    unittest.main()
