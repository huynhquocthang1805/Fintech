"""Trang tài khoản của bản web và phần gắn thêm vào trang sổ: file nào được phục vụ cho ai, và trang với máy chủ có nói cùng một thứ tiếng không."""
import re
import unittest
from unittest import mock

import cloud_kit as kit
from cloud import accounts, gate
from core.lab import OLD

WEB = kit.ROOT / "server" / "web"
PAGE, HOOK = (WEB / "tai-khoan.js").read_text(encoding="utf-8"), (WEB / "tai-khoan-moc.js").read_text(encoding="utf-8")


class Served(kit.Web):
    def test_who_gets_which_page(self):
        self.member("an")
        self.accounts.join("cho@vidu.vn", "Chờ", kit.GOOD, "2.2.2.2")
        out, an, cho = self.browser(), self.sign("an"), self.sign("cho")
        mine, ledger, small = "<title>Tài khoản | T - Trading</title>", 'src="app.js"', 'src="mini.js"'
        for who, path, want in ((out, "/", mine), (out, "/index.html", mine), (cho, "/", mine), (out, "/tai-khoan", mine), (an, "/tai-khoan", mine), (an, "/", ledger), (an, "/?lai=1", ledger), (out, "/mini.html", mine), (cho, "/mini.html", mine), (an, "/mini.html", small)):
            with self.subTest(path, who=who is an):
                a = who.send("GET", path)
                self.assertEqual((a.code, want in a.text, a.head["Content-Type"]), (200, True, "text/html; charset=utf-8"))
        self.assertEqual(out.send("GET", "/").head["Vary"], "Cookie")
        for path in ("/ghep.html", "/ghep.js", "/app.py", "/../app.py", "/..%2fapp.py", "/core/db.py", "/tai-khoan/", "/vendor/"):
            with self.subTest(path):
                self.assertEqual(an.send("GET", path).code, 404)

    def test_a_page_that_did_not_change_is_not_sent_again(self):
        self.member("an")
        an, out = self.sign("an"), self.browser()
        first = an.send("GET", "/")
        again = an.send("GET", "/", head={"If-None-Match": first.head["ETag"]})
        self.assertEqual((again.code, again.raw, again.head["ETag"]), (304, b"", first.head["ETag"]))
        self.assertIn("Content-Security-Policy", again.head)
        self.assertEqual(out.send("GET", "/", head={"If-None-Match": first.head["ETag"]}).code, 200)      # vừa đăng xuất thì phải nhận trang đăng nhập

    def test_the_ledger_page_gets_the_account_parts(self):
        self.member("an")
        text = self.sign("an").send("GET", "/").text
        for part in ('<html lang="vi" data-noi="may-chu">', '<link rel="stylesheet" href="tai-khoan-moc.css">', '<script type="module" src="tai-khoan-moc.js"></script>'):
            self.assertEqual(text.count(part), 1, part)
        self.assertLess(text.index("style.css"), text.index("tai-khoan-moc.css"))
        self.assertLess(text.index("app.js"), text.index("tai-khoan-moc.js"))
        self.assertNotIn("may-chu", (WEB / "index.html").read_text(encoding="utf-8"))      # bản trên máy cá nhân không có phần này

    def test_everything_the_page_loads_is_there(self):
        out = self.browser()
        text = out.send("GET", "/tai-khoan").text
        for path in {*re.findall(r'(?:src|href)="(/[^"]+)"', text), "/lib.js", "/tai-khoan-moc.js", "/tai-khoan-moc.css"}:
            with self.subTest(path):
                self.assertEqual(out.send("GET", path).code, 200)

    def test_an_admin_sees_how_many_wait(self):
        an = self.member("an")
        for i in range(2):
            self.accounts.join(f"cho{i}@vidu.vn", "Chờ", kit.GOOD, "2.2.2.2")
        self.assertEqual(self.sign("chu").get("me").data["waiting"], 2)
        self.assertNotIn("waiting", self.sign("an").get("me").data)
        self.assertNotIn("waiting", self.sign("cho0").get("me").data)
        self.assertNotIn("waiting", self.browser().get("me").data)
        self.accounts.role(self.chu, an, "admin")
        self.assertEqual(self.sign("an").get("me").data["waiting"], 2)

    def test_the_sign_in_page_can_say_that_a_session_ended(self):
        an = self.member("an")
        stranger, left, locked = self.browser(), self.sign("an"), self.sign("an")
        left.post("me/leave", {})
        self.assertEqual([b.get("me").data for b in (stranger, left)], [{"in": False}] * 2)      # chưa vào bao giờ, hoặc tự đăng xuất: không có gì để nói
        self.accounts.bar(self.chu, an)
        self.assertEqual(locked.get("me").data, {"in": False, "ended": True})
        self.assertIn("me.ended", PAGE)

    def test_a_service_is_picked_when_none_is_connected(self):
        """Hộp kết nối AI mở ra ở dịch vụ provider nói tới. Bản web không có Ollama nên máy chủ phải chọn sẵn một dịch vụ có thật."""
        self.member("an")
        a = self.sign("an").get("ai").data
        self.assertEqual((a["ready"], a["provider"] in [p["id"] for p in a["providers"]]), (False, True))
        self.assertNotIn("ollama", [p["id"] for p in a["providers"]])


class Words(unittest.TestCase):
    def test_no_inline_script_or_handler(self):
        """Chính sách nội dung chặn mọi đoạn mã viết thẳng trong trang, nên có là hỏng."""
        for name in ("index.html", "tai-khoan.html"):
            text = (WEB / name).read_text(encoding="utf-8")
            self.assertEqual(re.findall(r"<script(?![^>]*\bsrc=)[^>]*>|\son\w+=|javascript:", text), [], name)
        for name, text in (("tai-khoan.js", PAGE), ("tai-khoan-moc.js", HOOK)):
            self.assertEqual(re.findall(r"<script|\son[a-z]+=[\"']|javascript:|\beval\(|new Function|document\.write|insertAdjacentHTML", text), [], name)

    def test_the_page_and_the_server_know_the_same_calls(self):
        called = set(re.findall(r"call\(['`]([a-z/-]+)", PAGE)) | {f"admin/{k}" for k in ("people", "health", "log")} | set(re.findall(r"/api/(me/[a-z/-]+)", PAGE))
        called -= {"admin/"}
        real = {name for _, name in gate.OPEN | gate.SELF | gate.KEEPERS}
        self.assertEqual(called - {"restore"}, real)
        self.assertEqual(set(re.findall(r"/api/(\w+)\?", PAGE)) | {"restore"}, {"backup", "export", "restore"})
        self.assertLessEqual({("GET", "backup"), ("GET", "export"), ("POST", "restore")}, gate.MINE)
        for act in set(re.findall(r'data-act="(\w+)"', PAGE)):
            self.assertRegex(PAGE, rf"(?m)^  {act}: ", act)

    def test_every_logged_act_has_words(self):
        acts = set()
        for f in (*(kit.ROOT / "server" / "cloud").glob("*.py"), kit.ROOT / "server" / "quan_tri.py"):
            text = f.read_text(encoding="utf-8")
            acts |= set(re.findall(r'\b(?:note|told)\("([a-z/-]+)"', text)) | set(re.findall(r'_set\(by, pid, "([a-z-]+)"', text))
        acts |= {name for _, name in gate.ADMIN} | {"arena/on", "forum/on"}
        table = re.search(r"const ACTS = \{\n(.*?)\n\}", PAGE, re.S)[1]
        self.assertEqual(acts, {k.strip("'") for k in re.findall(r"^  ('[^']+'|\w+):", table, re.M)})

    def test_the_hook_still_finds_its_places(self):
        """tai-khoan-moc.* dựa vào vài tên trong trang sổ. Ai đổi giao diện mà bỏ mất tên thì bài này báo."""
        read = lambda name: (WEB / name).read_text(encoding="utf-8")
        for name, parts in (("bots.js", ("data-arena-on", "data-arena-reset")), ("lab.js", ('class="primary" data-fetch', "data-fetch")), ("index.html", ('class="tools"', "data-more", 'id="more"', 'id="dlg"')),
                            ("app.js", ('class="grid"',)), ("ai.js", ('class="providers"', "data-list", 'name="base"', 'name="key"'))):
            for part in parts:
                self.assertIn(part, read(name), name)
        css = read("tai-khoan-moc.css")
        for part in ("data-arena-on", "data-arena-reset", "data-fetch"):
            self.assertIn(part, css)
        self.assertIn("dataset.vai = me.role", HOOK)
        self.assertIn("eye.disconnect(); adapt(); watch()", HOOK)      # sửa hộp thoại trong lúc vẫn nghe nó đổi thì trang treo cứng

    def test_numbers_said_on_the_page_are_true(self):
        from cloud import keep
        self.assertIn(f"Ít nhất {accounts.LEAST} ký tự", PAGE)
        self.assertEqual((accounts.CODE, keep.DAYS, gate.SIZES["restore"], gate.AGAIN), (24 * 3600, 30, 25_000_000, 600))
        for part in ("hết hạn sau 24 giờ", "trong 24 giờ", "giữ 30 bản gần nhất", "25e6", "trong mười phút"):
            self.assertIn(part, PAGE)


class History(kit.Web):
    """Lịch sử giá cho phần Thử chiến lược là việc chung, máy chủ tự tải."""

    def test_the_server_fetches_it_by_itself(self):
        jobs, past, board = self.site.jobs, self.house.past, self.hub.minds.board
        state = {"ready": False, "old": False, "busy": False}
        with mock.patch.object(past, "status", side_effect=lambda: state), mock.patch.object(past, "fetch") as fetch, mock.patch("cloud.jobs.now_vn") as now, mock.patch("cloud.jobs.time.monotonic") as clock:
            now.return_value.hour, clock.return_value = 14, 1000.0
            board.day = None
            jobs.history()
            self.assertEqual(fetch.call_count, 0)      # chưa có danh sách mã
            board.day = "2026-12-31"
            jobs.history()
            jobs.history()
            self.assertEqual(fetch.call_count, 1)      # vừa thử xong thì chưa thử lại
            clock.return_value += 21_601
            jobs.history()
            self.assertEqual(fetch.call_count, 2)
            state.update(ready=True)
            clock.return_value += 21_601
            jobs.history()
            self.assertEqual(fetch.call_count, 2)      # còn mới
            state.update(old=True)
            jobs.history()
            self.assertEqual(fetch.call_count, 2)      # cũ nhưng đang giữa ngày
            now.return_value.hour = 2
            jobs.history()
            self.assertEqual(fetch.call_count, 3)
        self.assertGreater(OLD, 86400)


if __name__ == "__main__":
    unittest.main()
