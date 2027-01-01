"""Kiểm tra tùy chọn với Playwright Python và Chrome. Chạy python tests/ai_browser.py."""
import json
import os
import subprocess
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

import run_safe
from test_smoke import NoInternet

sys.path.insert(0, str(run_safe.APP.parents[1]))
from test_ai import Fake


def check_memory():
    if sys.platform == "win32":
        gb = subprocess.check_output(["powershell", "-NoProfile", "-Command",
                                      "(Get-CimInstance Win32_OperatingSystem).FreeVirtualMemory/1MB"])
        if float(gb.strip().replace(b",", b".")) < 3:
            raise unittest.SkipTest("Còn dưới 3 GB bộ nhớ")


class Dialog(unittest.TestCase):
    def serve(self, handler):
        server = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), handler))
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        return server

    def start(self, upgrade=False):
        self.fake = self.serve(Fake)
        self.fake.rows = {"gemini": [{"id": "gemini-helium"}], "claude": [{"id": "claude-sonnet-5-6"}],
                          "ollama": [{"name": "qwen3:8b"}]}
        self.fake.gets, self.fake.posts, self.fake.errors = [], [], {}
        self.fake.alias = self.fake.on_get = self.fake.respond = None
        proxy = self.serve(NoInternet)
        environment = run_safe.environment

        def isolated(root, proxy):
            env = environment(root, proxy)
            # Chỉ tiến trình thử đọc tệp này. Không thêm chế độ thử hoặc địa chỉ tùy chỉnh vào ứng dụng.
            env["PYTHONPATH"] = os.pathsep.join([str(root), str(run_safe.APP.parent)])
            (root / "sitecustomize.py").write_text(f"""
from core import llm
for p, spec in llm.PROVIDERS.items():
    spec['base'] = 'http://127.0.0.1:{self.fake.server_port}/' + p
if {upgrade}:
    init = llm.Settings.__init__
    def seeded(self, db):
        conn = {{}}
        for p in ('gemini', 'claude'):
            base = llm.PROVIDERS[p]['base']
            conn[p] = dict(provider=p, base=base, model='old')
            db.put('ai.key.' + p, dict(host=llm._host(base), sealed=llm.secret.seal('fake-saved')))
        db.put('ai.conn', conn)
        db.put('ai', conn['claude'])
        db.put('ai.critic', 'gemini')
        init(self, db)
    llm.Settings.__init__ = seeded
print('AI loopback ready')
""", encoding="utf8")
            return env

        check_memory()
        with patch.object(run_safe, "environment", isolated):
            self.app = self.enterContext(run_safe.running(f"http://127.0.0.1:{proxy.server_port}"))
        self.assertIn("AI loopback ready", "".join(self.app.log))
        pw = self.enterContext(sync_playwright())
        check_memory()
        browser = pw.chromium.launch(channel="chrome", headless=True)
        self.addCleanup(browser.close)
        page = self.page = browser.new_page(service_workers="block")
        page.set_default_timeout(7000)
        self.errors, self.urls = [], []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.on("console", self.console)
        page.on("request", lambda r: self.urls.append(r.url))
        page.on("framenavigated", lambda f: self.urls.append(f.url))
        page.goto(self.app.url + "/#cai-dat", wait_until="domcontentloaded")
        self.panel = page.locator("[data-ai]")
        self.dialog = page.locator("#dlg")
        self.open = page.locator("[data-ai-open]").click
        self.go = self.dialog.locator("[data-go]")
        self.key = self.dialog.locator("[name=key]")
        expect(self.panel).to_be_visible()

    def console(self, msg):
        if msg.type == "error":
            # Chrome cũng ghi trạng thái HTTP 400 của yêu cầu thử khóa sai.
            if (self.fake.errors and "/api/ai/connect?" in msg.location["url"]
                    and msg.text.startswith("Failed to load resource:") and "400" in msg.text):
                return
            self.errors.append(msg.text)

    def check(self, main, *connected):
        self.assertEqual(self.page.url, self.app.url + "/#cai-dat")
        self.assertFalse(any("fake-" in url or "key=" in url for url in self.urls))
        self.assertEqual(self.errors, [])
        self.assertNotIn("Traceback", "".join(self.app.log))
        state = json.loads(run_safe.ask(self.app.url + "/api/ai?market=vn")[2])
        self.assertEqual(state["provider"], main)
        self.assertCountEqual(state["conn"], connected)
        return state

    def select(self, provider):
        self.dialog.locator(f"label:has(input[value={provider}])").click()

    def connect(self, provider, key=""):
        self.open()
        self.select(provider)
        if key:
            self.key.fill(key)
        self.go.click()
        expect(self.dialog).to_be_hidden()
        expect(self.panel).to_contain_text({"gemini": "Gemini.", "claude": "Claude.", "ollama": "Ollama."}[provider])

    def test_connect(self):
        self.start()
        expect(self.panel).to_contain_text("Chưa kết nối")
        self.open()
        self.select("gemini")
        expect(self.dialog.locator("[data-forget]")).to_be_hidden()
        self.check(None)
        # Mô phỏng lỗi xảy ra trước khi gắn trình xử lý. Trình duyệt chỉ được đóng hộp.
        self.key.fill("fake-unsent")
        self.dialog.locator("form").evaluate("form => { form.onsubmit = null }")
        self.key.press("Enter")
        expect(self.dialog).to_be_hidden()
        self.check(None)
        self.assertEqual(self.fake.posts, [])
        self.connect("gemini", "fake-first")
        self.check("gemini", "gemini")
        self.connect("claude", "fake-second")
        self.check("claude", "gemini", "claude")
        self.connect("gemini")
        self.check("gemini", "gemini", "claude")
        self.open()
        self.dialog.locator("[data-forget]").click()
        expect(self.dialog.locator("[data-forget]")).to_be_hidden()
        self.check("claude", "claude")
        self.select("claude")
        self.fake.errors["claude-sonnet-5-6"] = 401
        self.key.fill("fake-wrong")
        with self.page.expect_response("**/api/ai/connect?*") as failed:
            self.go.click()
        self.assertEqual(failed.value.status, 400)
        expect(self.dialog.locator(".err")).to_contain_text("Khóa API")
        self.check("claude", "claude")
        self.assertEqual([p for p, _, _ in self.fake.posts], ["gemini", "claude", "gemini", "claude"])

    def test_upgrade_and_local_sharing(self):
        self.start(upgrade=True)
        expect(self.dialog).to_contain_text("sau nâng cấp")
        expect(self.dialog).to_contain_text("Google")
        self.assertTrue(self.check("claude", "gemini", "claude")["upgradeNotice"])
        with self.page.expect_response("**/api/ai/critic?*"):
            self.dialog.get_by_text("Đã hiểu").click()
        self.page.reload(wait_until="domcontentloaded")
        expect(self.panel).to_contain_text("Google")
        self.assertFalse(self.check("claude", "gemini", "claude")["upgradeNotice"])
        self.connect("ollama")
        both = ("ollama", "gemini", "claude")
        self.assertIsNone(self.check("ollama", *both)["ollamaShare"])
        switch = self.dialog.locator("[data-share=gemini]")
        self.open()
        expect(switch).not_to_be_checked()
        for allowed in (True, False):
            switch.click()
            text = "Google (Gemini) nhận vị thế" if allowed else "Phản biện cũng ở trên máy"
            expect(self.panel).to_contain_text(text)
            expected = "gemini" if allowed else None
            self.assertEqual(self.check("ollama", *both)["ollamaShare"], expected)
            self.page.reload(wait_until="domcontentloaded")
            expect(self.panel).to_contain_text(text)
            self.open()
            expect(switch).to_be_checked(checked=allowed)
            self.assertEqual(self.check("ollama", *both)["ollamaShare"], expected)
        self.assertEqual([p for p, _, _ in self.fake.posts], ["ollama"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
