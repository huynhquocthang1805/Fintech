"""Điện thoại mở phần mềm qua Wi-Fi: chưa ghép thì chỉ thấy trang ghép và những file trang đó cần. Không dùng internet."""
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import run_safe

sys.path.insert(0, str(run_safe.APP.parent))
import app

PAIRING = b"<p>nhap ma ghep</p>"
ALLOWED = ("ghep.js", "style.css", "theme.js", "icon.svg", "icon.png", "icon-192.png", "icon-maskable.png", "app.webmanifest", "fonts/chu.woff2")


class NotPaired(unittest.TestCase):
    def setUp(self):
        self.web = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="so-thu-"))).resolve()
        for name in (*ALLOWED, "app.js", "index.html"):
            (self.web / name).parent.mkdir(exist_ok=True)
            (self.web / name).write_bytes(name.encode())
        (self.web / "ghep.html").write_bytes(PAIRING)
        self.enterContext(mock.patch.object(app, "WEB", self.web))
        self.enterContext(mock.patch.object(app, "ME", SimpleNamespace(door=SimpleNamespace(known=lambda key: None, pair=lambda code, name: None))))

    def get(self, path):
        with app.Server(("127.0.0.1", 0), app.Handler) as s:
            s.outside = True
            threading.Thread(target=s.serve_forever, args=(.02,), daemon=True).start()
            try:
                return run_safe.ask(f"http://127.0.0.1:{s.server_port}{path}")
            finally:
                s.shutdown()

    def test_it_gets_the_pairing_page_and_the_files_that_page_needs(self):
        for name in ALLOWED:
            with self.subTest(name):
                code, kind, raw = self.get("/" + name)
                self.assertEqual((code, raw), (200, name.encode()))
                self.assertNotIn("text/html", kind)
        for path in ("/", "/index.html", "/app.js", "/khong-co.png"):
            self.assertEqual(self.get(path)[2], PAIRING, path)
        self.assertEqual(self.get("/api/state?market=vn")[0], 401)

    def test_every_picture_named_by_the_manifest_can_be_loaded(self):
        """Thêm hình vào app.webmanifest mà quên cho điện thoại tải thì bài này hỏng."""
        real = json.loads((Path(app.__file__).parent / "web" / "app.webmanifest").read_text(encoding="utf-8"))
        names = {x["src"].lstrip("./") for x in real["icons"]}
        self.assertTrue(names)
        for name in names:
            (self.web / name).write_bytes(b"hinh")
            self.assertEqual(self.get("/" + name)[2], b"hinh", name)


if __name__ == "__main__":
    unittest.main()
