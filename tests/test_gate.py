"""Cửa vào của bản web: yêu cầu hỏng, trang lạ gọi vào, phiên đăng nhập, giới hạn và quyền quản trị. Mỗi bài mở một máy chủ thật trên máy này."""
import io
import json
import re
import threading
import time
import unittest
from contextlib import redirect_stderr
from unittest import mock

import cloud_kit as kit
from cloud import accounts, gate, quiet

GOOD, NEW = kit.GOOD, "Sông dài cá lội biệt tăm"


class Shape(kit.Web):
    """Yêu cầu sai dạng bị từ chối gọn, và kết nối đóng lại để không ai giấu được yêu cầu thứ hai phía sau."""

    def asked(self, line, *heads, body=b""):
        return self.raw("\r\n".join((line, f"Host: 127.0.0.1:{self.port}", *heads, "", "")).encode() + body)

    def test_malformed_requests_get_one_answer_and_a_closed_line(self):
        hidden = b"GET /healthz HTTP/1.1\r\nHost: x\r\n\r\n"
        post = "POST /api/me/enter HTTP/1.1"
        cases = {
            "GET có thân": ("GET /api/me HTTP/1.1", "Content-Length: 34"), "chunked": (post, "Transfer-Encoding: chunked"), "chunked kèm độ dài": (post, "Content-Length: 34", "Transfer-Encoding: chunked"), "chunked viết lạ": (post, "Transfer-Encoding: xchunked"),
            "hai độ dài": (post, "Content-Length: 0", "Content-Length: 34"), "độ dài âm": (post, "Content-Length: -1"), "độ dài có dấu cộng": (post, "Content-Length: +0"), "độ dài hai số": (post, "Content-Length: 0, 34"),
            "độ dài hệ 16": (post, "Content-Length: 0x0"), "chờ 100": (post, "Content-Length: 34", "Expect: 100-continue"), "chữ số lạ": (post, "Content-Length: ٣"),
            "phương thức khác": ("PUT /api/tx HTTP/1.1", "Content-Length: 34"), "HEAD": ("HEAD / HTTP/1.1",), "OPTIONS": ("OPTIONS /api/tx HTTP/1.1",), "TRACE": ("TRACE / HTTP/1.1",), "phiên bản lạ": ("GET / HTTP/9.9",)}
        for name, (line, *heads) in cases.items():
            with self.subTest(name):
                out, closed = self.asked(line, *heads, body=hidden)
                self.assertEqual((out.count(b"HTTP/1.1 "), closed), (1, True), out[:300])
                self.assertRegex(out, rb"^HTTP/1\.1 (400|417|501|505) ")
                self.assertNotIn(b'"ok"', out)
                self.assertNotIn(b"Python", out)
                self.assertIn(b"Content-Security-Policy: default-src 'none'", out)

    def test_strange_addresses_are_refused(self):
        for path in ("http://vidu.vn/", "*", "/" + "a" * 9000, "/api/state?market=vn&" + "&".join(f"k{i}=1" for i in range(40)), "/api/state?market=vn&d=%00", "/api/state?market=vn&d=" + "a" * 5000):
            with self.subTest(path[:60]):
                self.assertRegex(self.asked(f"GET {path} HTTP/1.1", "Connection: close")[0], rb"^HTTP/1\.1 400 ")
        self.assertRegex(self.asked(f"GET /{'a' * 70000} HTTP/1.1")[0], rb"^HTTP/1\.1 414 ")
        out = self.asked("GET //vidu.vn/.. HTTP/1.1", "Connection: close")[0]
        self.assertRegex(out, rb"^HTTP/1\.1 404 ")
        self.assertNotIn(b"Location", out)

    def test_a_line_can_carry_many_requests(self):
        one = f"GET /healthz HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\n\r\n".encode()
        lost = f"POST /api/khong-co HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nX-App: so-giao-dich\r\nContent-Length: 10\r\n\r\n0123456789".encode()
        out, closed = self.raw(one + lost + one, 1)
        self.assertEqual((re.findall(rb"HTTP/1\.1 (\d+)", out), closed), ([b"200", b"404", b"200"], False))      # thân của yêu cầu bị từ chối đã được đọc bỏ, không lẫn vào yêu cầu sau

    def test_a_body_that_trickles_is_cut(self):
        with mock.patch.object(gate, "PATIENCE", {None: .3}):
            out, closed = self.asked("POST /api/me/enter HTTP/1.1", "X-App: so-giao-dich", "Content-Length: 50", body=b"{")
        self.assertRegex(out, rb"^HTTP/1\.1 408 ")
        self.assertTrue(closed)

    def test_too_many_connections_turn_new_ones_away(self):
        self.server.seats = threading.BoundedSemaphore(1)
        with kit.socket.create_connection(("127.0.0.1", self.port)) as held:
            held.sendall(b"GET ")
            time.sleep(.1)
            self.assertEqual(self.raw(b"GET /healthz HTTP/1.1\r\nHost: x\r\n\r\n"), (b"", True))
        for _ in range(50):
            if self.raw(b"GET /healthz HTTP/1.1\r\nConnection: close\r\n\r\n")[0]:
                return
            time.sleep(.05)
        self.fail("đóng kết nối cũ rồi mà vẫn không nhận người mới")


class SamePage(kit.Web):
    """Trang web khác không gọi được vào sổ, kể cả khi người dùng đang đăng nhập."""

    def test_only_our_own_address_is_served(self):
        for host in ("vidu.vn", "127.0.0.1.vidu.vn", "vidu.vn:80", "", "127.0.0.1@vidu.vn", "localhost"):
            with self.subTest(host):
                self.assertEqual(self.browser(Host=host).get("me").code, 421)
        out, _ = self.raw(f"GET /api/me HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nHost: vidu.vn\r\nConnection: close\r\n\r\n".encode())
        self.assertRegex(out, rb"^HTTP/1\.1 421 ")
        self.assertRegex(self.raw(b"GET /api/me HTTP/1.1\r\nConnection: close\r\n\r\n")[0], rb"^HTTP/1\.1 421 ")

    def test_another_page_cannot_call_in(self):
        self.member("an")
        an = self.sign("an")
        for head in ({"X-App": None}, {"X-App": "khac"}, {"Origin": "https://vidu.vn"}, {"Origin": "null"}, {"Origin": f"https://127.0.0.1:{self.port}"}, {"Origin": "http://127.0.0.1:1"}, {"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}, {"Sec-Fetch-Site": "none"}):
            with self.subTest(head):
                self.assertEqual(an.post("tx", kit.CASH, head=head).code, 403)
        for head in ({"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}, {"Origin": "https://vidu.vn"}):
            with self.subTest(head):
                self.assertEqual(an.get("state", head=head).code, 403)
                self.assertEqual(an.get("live", head=head).code, 403)
        self.assertEqual(an.get("tx").data, [])
        for head in ({"Sec-Fetch-Site": None}, {"Origin": None}, {"Sec-Fetch-Site": None, "Origin": None}):      # trình duyệt cũ không gửi các dòng này
            self.assertEqual(an.post("tx", kit.CASH, head=head).code, 200)

    def test_signing_in_from_another_page_is_refused_too(self):
        b = self.browser()
        self.assertEqual(b.post("me/enter", {"email": "chu@vidu.vn", "password": GOOD}, head={"Origin": "https://vidu.vn"}).code, 403)
        self.assertEqual(b.jar, {})

    def test_every_answer_carries_the_safety_headers(self):
        b = self.sign("chu")
        live = b.watch()
        for a in (b.get("state"), b.get("khong-co"), b.send("GET", "/style.css"), b.send("GET", "/khong-co.js"), b.get("state", head={"Origin": "https://vidu.vn"}), b.get("export"), b.send("GET", "/healthz"), live):
            h = {k.lower(): v for k, v in a.head.items()}
            self.assertEqual((h["x-content-type-options"], h["x-frame-options"], h["referrer-policy"], h["cross-origin-resource-policy"]), ("nosniff", "DENY", "same-origin", "same-origin"))
            self.assertRegex(h["content-security-policy"], r"^default-src 'none'; script-src 'self'; .*frame-ancestors 'none'")
            self.assertNotIn("strict-transport-security", h)      # đang thử bằng http trên máy này
            self.assertEqual(h["server"], "T-Trading")
            self.assertEqual(len(h), len(a.head.items()), a.head.items())      # không dòng nào lặp
        self.assertEqual(b.get("state").head["Cache-Control"], "no-store")
        live.close()


class BehindProxy(kit.Web):
    """Chạy thật: một máy khác đứng trước giữ HTTPS."""
    more = {"SO_GIAO_DICH_PROXY": "127.0.0.1", "SO_GIAO_DICH_TEN_MIEN": "so.vidu.vn"}

    def via(self, ip="1.2.3.4", **head):
        b = self.browser(host="so.vidu.vn", **{"X-Forwarded-Proto": "https", "X-Forwarded-For": ip, "Origin": None, **head})
        return b

    def test_only_https_is_served(self):
        self.assertEqual(self.via().get("me").code, 200)
        for proto in (None, "http", "https, http", "HTTPS://"):
            with self.subTest(proto):
                self.assertEqual(self.via(**{"X-Forwarded-Proto": proto}).get("me").code, 403)
        self.assertEqual(self.via().get("me", head={"Host": "so.vidu.vn:443"}).code, 200)
        for host in ("so.vidu.vn:8000", "127.0.0.1", "vidu.vn"):
            self.assertEqual(self.via().get("me", head={"Host": host}).code, 421)

    def test_the_cookie_is_locked_to_this_site(self):
        b = self.via()
        a = b.post("me/enter", {"email": "chu@vidu.vn", "password": GOOD}, head={"Origin": "https://so.vidu.vn"})
        self.assertEqual(a.code, 200, a.text)
        name, *parts = a.head["Set-Cookie"].split("; ")
        self.assertRegex(name, r"^__Host-phien=[\w-]{43}$")
        self.assertEqual(set(parts), {"Path=/", "Max-Age=2592000", "HttpOnly", "SameSite=Strict", "Secure"})
        self.assertEqual(a.head["Strict-Transport-Security"], "max-age=31536000")
        self.assertEqual(b.get("state").code, 200)
        self.assertEqual(b.post("me/leave", head={"Origin": "http://so.vidu.vn"}).code, 403)
        self.assertIn("Max-Age=0", b.post("me/leave").head["Set-Cookie"])

    def test_a_made_up_address_does_not_dodge_the_limits(self):
        wrong = lambda i, ip: self.via(ip).post("me/enter", {"email": f"ai{i}@vidu.vn", "password": "sai mật khẩu rồi"}).code
        self.assertEqual({wrong(i, f"9.9.9.{i}, 1.2.3.4") for i in range(30)}, {401})
        self.assertEqual(wrong(31, "8.8.8.8, 1.2.3.4"), 429)
        self.assertEqual(wrong(32, "8.8.8.8, 1.2.3.5"), 401)

    def test_the_proxy_can_ask_whether_the_server_is_well(self):
        a = self.browser(host="bat-ky").send("GET", "/healthz")
        self.assertEqual((a.code, a.data), (200, {"ok": True}))
        self.site.born -= 1000
        self.assertEqual(self.browser().send("GET", "/healthz").code, 503)      # vòng canh giá đứng im quá mười lăm phút
        self.hub.patrol.beat = time.time()
        self.assertEqual(self.browser().send("GET", "/healthz").code, 200)


class NotTheProxy(kit.Web):
    more = {"SO_GIAO_DICH_PROXY": "10.1.2.3", "SO_GIAO_DICH_TEN_MIEN": "so.vidu.vn"}

    def test_going_around_the_proxy_is_refused(self):
        b = self.browser(host="so.vidu.vn", **{"X-Forwarded-Proto": "https", "X-Forwarded-For": "1.1.1.1"})
        self.assertEqual([b.get("me").code, b.send("GET", "/").code], [403, 403])


class Signing(kit.Web):
    def setUp(self):
        super().setUp()
        self.an = self.member("an")

    def dead(self, b):
        """Phiên này không còn dùng được."""
        self.assertEqual(b.get("state").code, 401)
        self.assertEqual(b.get("me").data, {"in": False, **({"ended": True} if "phien" in b.jar else {})})

    def test_a_new_account_waits_for_approval(self):
        b = self.browser()
        self.assertEqual(b.post("me/join", {"email": "moi@vidu.vn", "name": "Mới", "password": GOOD}).data, {})
        self.assertEqual(b.post("me/enter", {"email": "moi@vidu.vn", "password": GOOD}).data, {"state": "wait"})
        self.assertEqual(b.get("me").data["state"], "wait")
        for method, name in sorted(gate.MINE | gate.ADMIN | gate.SELF | gate.KEEPERS - gate.WAITING) + [("POST", x) for x in gate.LONG]:
            if (method, name) not in gate.WAITING:
                a = b.get(name) if method == "GET" else b.post(name)
                self.assertEqual((a.code, a.data["kind"]), (403, "wait"), name)
        admin = self.admin()
        pid = next(p["id"] for p in admin.get("admin/people").data["rows"] if p["email"] == "moi@vidu.vn")
        self.assertEqual(admin.post("admin/approve", {"id": pid}).code, 200)
        self.assertEqual(b.get("state").code, 200)      # không cần đăng nhập lại

    def test_nobody_learns_which_emails_have_an_account(self):
        wrong, unknown = (self.browser().post("me/enter", {"email": e, "password": "không phải mật khẩu"}) for e in ("an@vidu.vn", "la@vidu.vn"))
        self.assertEqual((wrong.code, wrong.raw), (unknown.code, unknown.raw))
        self.assertEqual(wrong.code, 401)
        taken, free = (self.browser().post("me/join", {"email": e, "name": "Ai Đó", "password": NEW}) for e in ("an@vidu.vn", "trong@vidu.vn"))
        self.assertEqual((taken.code, taken.raw), (free.code, free.raw))
        self.assertEqual(self.accounts.get(self.an)["name"], "An")
        self.sign("an")      # mật khẩu cũ vẫn dùng được
        bad = {self.browser().post("me/reset", {"email": e, "code": "AAAA-BBBB-CCCC-DDDD", "password": NEW}).raw for e in ("an@vidu.vn", "la@vidu.vn")}
        self.assertEqual(len(bad), 1)

    def test_a_cookie_that_was_planted_or_made_up_does_not_sign_in(self):
        b = self.sign("an")
        token = b.jar["phien"]
        for line in (f"phien={token}; phien=khac", f"phien={token[:-1]}", "phien=" + "a" * 43, "phien=", f"PHIEN={token}", f"__Host-phien={token}", f"phien={token}x"):
            with self.subTest(line.replace(token, "<mã>")):
                self.assertEqual(self.browser(Cookie=line).get("state").code, 401)
        self.assertNotIn(token, str(self.accounts.all("SELECT * FROM session")))      # file tài khoản chỉ có dấu của mã

    def test_signing_out_ends_the_session_and_its_open_pages(self):
        here, there = self.sign("an"), self.sign("an")
        page, other = here.watch(), there.watch()
        old = dict(here.jar)
        self.assertEqual(here.post("me/leave").code, 200)
        self.assertEqual(here.jar, {})
        here.jar = old
        self.dead(here)
        self.assertTrue(page.closed.wait(3))
        self.assertFalse(other.closed.is_set())
        self.assertEqual(there.post("me/leave-all").code, 200)
        self.assertTrue(other.closed.wait(3))

    def test_signing_in_again_replaces_the_old_session(self):
        b = self.sign("an")
        page, old = b.watch(), dict(b.jar)
        self.assertEqual(b.post("me/enter", {"email": "an@vidu.vn", "password": GOOD}).code, 200)
        self.assertNotEqual(b.jar, old)
        self.assertTrue(page.closed.wait(3))
        b.jar = old
        self.dead(b)

    def test_a_new_password_signs_out_every_other_device(self):
        here, there = self.sign("an"), self.sign("an")
        page = there.watch()
        self.assertEqual(here.post("me/password", {"old": "sai mật khẩu", "new": NEW}).code, 400)
        self.assertEqual(here.post("me/password", {"old": GOOD, "new": "12345678901"}).code, 400)
        self.assertEqual(there.get("state").code, 200)
        self.assertEqual(here.post("me/password", {"old": GOOD, "new": NEW}).code, 200)
        self.assertEqual(here.get("state").code, 200)
        self.dead(there)
        self.assertTrue(page.closed.wait(3))
        self.assertEqual(self.browser().post("me/enter", {"email": "an@vidu.vn", "password": GOOD}).code, 401)
        self.sign("an", NEW)

    def test_a_reset_code_works_once_and_warns_the_owner(self):
        b, admin = self.sign("an"), self.admin()
        page = b.watch()
        code = admin.post("admin/code", {"id": self.an}).data["code"]
        self.assertTrue(page.until("vừa tạo mã đặt lại mật khẩu"))      # chủ tài khoản thấy ngay trên trang đang mở
        self.assertTrue(b.get("me").data["code"])
        fresh = self.browser()
        self.assertEqual(fresh.post("me/reset", {"email": "an@vidu.vn", "code": code.lower().replace("-", " "), "password": NEW}).code, 200)
        self.dead(b)
        self.assertEqual(fresh.post("me/reset", {"email": "an@vidu.vn", "code": code, "password": GOOD}).code, 400)
        again = self.sign("an", NEW)
        self.assertEqual({r["act"] for r in again.get("me").data["log"]} & {"code", "reset"}, {"code", "reset"})
        code = admin.post("admin/code", {"id": self.an}).data["code"]
        self.assertEqual(again.post("me/reset/cancel").code, 200)      # mã mình không xin thì hủy được
        self.assertEqual(fresh.post("me/reset", {"email": "an@vidu.vn", "code": code, "password": GOOD}).code, 400)

    def test_locking_takes_effect_at_once_and_unlocking_gives_the_ledger_back(self):
        b, admin = self.sign("an"), self.admin()
        b.post("tx", kit.CASH)
        page = b.watch()
        self.assertEqual(admin.post("admin/lock", {"id": self.an}).code, 200)
        self.dead(b)
        self.assertTrue(page.closed.wait(3))
        a = self.browser().post("me/enter", {"email": "an@vidu.vn", "password": GOOD})
        self.assertEqual((a.code, "khóa" in a.text), (403, True))
        for _ in range(100):
            if self.an not in self.house.seats:
                break
            time.sleep(.02)
        self.assertEqual((self.an in [p.pid for p in self.hub.people], self.an in self.house.seats), (False, False))      # thôi canh giá cho người này
        admin.post("admin/unlock", {"id": self.an})
        self.assertEqual(len(self.sign("an").get("tx").data), 1)

    def test_deleting_an_account_leaves_nothing_behind(self):
        b = self.sign("an")
        b.post("tx", kit.CASH)
        self.keep.all()
        self.assertEqual(b.post("me/delete", {"password": "sai mật khẩu"}).code, 400)
        folders = (self.conf.data / "nguoi" / self.an, self.conf.saves / "nguoi" / self.an)
        self.assertTrue(all(f.exists() for f in folders))
        self.assertEqual(b.post("me/delete", {"password": GOOD}).code, 200)
        self.assertEqual(b.jar, {})
        for _ in range(200):
            if not self.accounts.erasing():
                break
            time.sleep(.02)
        self.assertEqual([f.exists() for f in folders], [False, False])
        self.assertEqual(self.browser().post("me/enter", {"email": "an@vidu.vn", "password": GOOD}).code, 401)
        self.assertIn(self.an, (self.conf.saves / "da-xoa.txt").read_text())
        a = self.sign("chu").post("me/delete", {"password": GOOD})
        self.assertEqual((a.code, "cuối cùng" in a.text), (400, True))

    def test_sessions_run_out(self):
        b = self.sign("an")
        now = time.time()
        with mock.patch.object(self.accounts, "clock", lambda: now + accounts.IDLE + 1):
            self.assertEqual(b.get("state").code, 401)
        self.dead(b)


class Limited(kit.Web):
    def setUp(self):
        super().setUp()
        self.an = self.member("an")

    def test_guessing_a_password_is_stopped(self):
        b = self.browser()
        self.assertEqual([b.post("me/enter", {"email": "an@vidu.vn", "password": f"đoán lần {i} thôi"}).code for i in range(6)], [401] * 5 + [429])
        a = b.post("me/enter", {"email": "an@vidu.vn", "password": GOOD})
        self.assertEqual((a.code, "phút" in a.data["error"]), (429, True))      # đúng mật khẩu cũng phải chờ

    def test_registering_is_slowed_down(self):
        self.accounts.pace.rows.clear()
        got = [self.browser().post("me/join", {"email": f"m{i}@vidu.vn", "name": "Mới", "password": GOOD}).code for i in range(6)]
        self.assertEqual(got, [200] * 5 + [429])

    def test_one_person_cannot_take_the_whole_server(self):
        b = self.sign("an")
        for _ in range(300):
            self.site.pace.take(("all", self.an), 300, 10)
        a = b.get("state")
        self.assertEqual((a.code, 1 <= int(a.head["Retry-After"]) <= 10), (429, True))
        self.assertEqual(self.sign("chu").get("state").code, 200)      # người khác không bị ảnh hưởng
        self.site.pace.rows.clear()
        self.assertNotIn(429, [b.post("demo").code for _ in range(5)])
        self.assertEqual(b.post("demo").code, 429)

    def test_open_pages_and_slow_work_are_counted(self):
        b = self.sign("an")
        pages = [b.watch() for _ in range(gate.PAGES)]
        self.site.leave()
        self.assertEqual(self.site.turns.n[("live", self.an)], gate.PAGES)      # trang đang mở thì để yên
        self.assertEqual({p.code for p in pages}, {200})
        self.assertEqual(b.watch().code, 429)
        pages[0].close()
        for _ in range(100):      # không có giá hay tin nào mới, máy chủ tự thấy trang đã đóng
            self.site.leave()
            if self.site.turns.n[("live", self.an)] < gate.PAGES:
                break
            time.sleep(.05)
        self.assertEqual(b.watch().code, 200)
        with mock.patch.object(gate, "TASKS", 0), mock.patch.object(gate.Turns, "take", lambda s, key, most, wait=0, say="", real=gate.Turns.take: real(s, key, most, 0, say or "bận")):
            self.assertEqual(b.get("state").code, 429)


class Body(kit.Web):
    def setUp(self):
        super().setUp()
        self.an = self.member("an")
        self.b = self.sign("an")

    def test_only_plain_json_objects_are_read(self):
        for raw in (b"[1]", b'"x"', b"{", b"\xff\xfe", b'{"qty": NaN}', b'{"qty": Infinity}', b'{"qty": 1e999}', b'{"a":' * 50 + b"1" + b"}" * 50, b"[" * 100_0, b'{"note": "\\u0000"}', b'{"note": "\\ud800"}', b'{"symbol": ["DGC"]}', b'{"note": {"a": 1}}', b'{"price": [1]}', b'{"price": true}',
                    b'{"id": 1.5}', b'{"id": -1}', b'{"id": 99999999999999999999}', b'{"symbol": "' + b"A" * 41 + b'"}', b'{"note": "' + b"a" * 4001 + b'"}', b'{"x": 1e19}'):
            with self.subTest(raw[:50]):
                a = self.b.post("tx", raw=raw)
                self.assertEqual((a.code, a.data["error"]), (400, gate.WRONG))
        self.assertEqual(self.b.get("tx").data, [])

    def test_sizes_are_limited_by_kind(self):
        for name, size in (("tx", 32_769), ("chat", 65_537), ("tabs", 300_001), ("import", 5_000_001)):
            with self.subTest(name):
                try:
                    self.assertEqual(self.b.post(name, raw=b" " * size).code, 413)
                except ConnectionError:      # máy chủ trả lời rồi đóng ngay, không chờ nhận hết
                    pass
        self.assertEqual(self.b.post("me/confirm", raw=b" " * 4097).code, 413)

    def test_a_ledger_has_room_for_so_much(self):
        have = len(self.b.get("state").data["watch"])
        with mock.patch.dict(gate.ROOM, watch=have + 2, alert=1, tx=1):
            self.assertEqual([self.b.post("watch", {"symbol": s, "on": True}).code for s in ("QAA", "QAB", "QAC")], [200, 200, 400])
            self.assertEqual([self.b.post("alert", {"symbol": "FPT", "price": p}).code for p in (1, 2)], [200, 400])
            self.assertEqual([self.b.post("tx", kit.CASH).code for _ in range(2)], [200, 400])
            row = self.b.get("tx").data[0]
            self.assertEqual(self.b.post("tx", {**kit.CASH, "id": row["id"], "amount": 5}).code, 200)      # sửa lệnh cũ thì vẫn được
            a = self.b.post("import", raw="2026-12-01,nạp,,,1000".encode())
            self.assertEqual((a.code, "20.000" in a.text), (400, True))

    def test_a_full_ledger_says_so(self):
        db = self.house.open(self.an).person.db
        pages = db.con.execute("PRAGMA page_count").fetchone()[0]
        db.con.execute(f"PRAGMA max_page_count={pages}")
        got = [self.b.post("tx", {**kit.CASH, "note": "a" * 3900}) for _ in range(12)]
        self.assertEqual((got[-1].code, "đầy" in got[-1].text), (507, True))
        self.assertEqual(self.b.get("tx").code, 200)

    def test_a_bug_shows_nothing_from_the_ledger(self):
        out = io.StringIO()
        with mock.patch.dict(gate.app.ROUTES, {("GET", "state"): mock.Mock(side_effect=KeyError("bí mật của An 123456"))}), mock.patch.object(gate.app.traceback, "print_exc", quiet._print_exc), redirect_stderr(out):
            a = self.b.get("state")
        self.assertEqual(a.code, 500)
        self.assertNotIn("bí mật", a.text + out.getvalue() + str(quiet.rows()))
        self.assertIn("KeyError", out.getvalue())

    def test_a_broken_ledger_is_explained(self):
        self.b.get("state")
        self.house.drop(self.an)
        for f in (self.conf.data / "nguoi" / self.an).iterdir():
            f.write_bytes(b"hong" * 3000)
        with redirect_stderr(io.StringIO()):
            a = self.b.get("state")
        self.assertEqual((a.code, "bản sao lưu" in a.text), (503, True))
        self.assertIn(self.an, self.house.bad)


class Keepers(kit.Web):
    """Quản trị viên: làm được gì, ai làm được, và không thấy gì."""

    def setUp(self):
        super().setUp()
        self.an = self.member("an")

    def test_only_admins_reach_admin_routes(self):
        an, nobody = self.sign("an"), self.browser()
        for method, name in sorted(gate.ADMIN | gate.KEEPERS):
            ask = lambda b: b.get(name) if method == "GET" else b.post(name, {"id": self.chu, "on": False, "what": "arena", "role": "user"})
            with self.subTest(name):
                self.assertEqual([(a.code, a.data["kind"]) for a in (ask(nobody), ask(an))], [(401, "signin"), (403, "admin")])
        self.assertTrue(self.hub.arena.conf()["on"])
        self.assertEqual(self.accounts.get(self.chu)["role"], "admin")

    def test_weighty_steps_ask_for_the_password_again(self):
        admin = self.sign("chu")
        steps = (("admin/code", {"id": self.an}), ("admin/role", {"id": self.an, "role": "admin"}))
        for name, body in steps:
            self.assertEqual(admin.post(name, body).data["kind"], "confirm")
        self.assertEqual(admin.post("restore", raw=b"x").data["kind"], "confirm")
        self.assertEqual(admin.post("me/confirm", {"password": "sai mật khẩu"}).code, 400)
        self.assertEqual(admin.post(*steps[0]).data["kind"], "confirm")
        self.assertEqual(admin.post("me/confirm", {"password": GOOD}).code, 200)
        self.assertEqual([admin.post(*s).code for s in steps], [200, 200])
        self.assertEqual(self.sign("chu").post(*steps[0]).data["kind"], "confirm")      # chỉ riêng phiên vừa nhập mật khẩu
        for k in self.site.sure:
            self.site.sure[k] = time.monotonic() - 1
        self.assertEqual(admin.post(*steps[0]).data["kind"], "confirm")

    def test_there_is_always_an_admin(self):
        admin = self.admin()
        for name, body in (("admin/lock", {}), ("admin/role", {"role": "user"})):
            a = admin.post(name, {"id": self.chu, **body})
            self.assertEqual((a.code, "cuối cùng" in a.text), (400, True))
        admin.post("admin/role", {"id": self.an, "role": "admin"})
        self.assertEqual(admin.post("admin/role", {"id": self.chu, "role": "user"}).code, 200)
        self.assertEqual(admin.get("admin/people").code, 403)      # thôi làm quản trị thì mất quyền ngay, không chờ đăng nhập lại

    def test_every_admin_step_is_written_down(self):
        admin = self.admin()
        for name, body in (("admin/lock", {"id": self.an}), ("admin/unlock", {"id": self.an}), ("admin/switch", {"what": "arena", "on": False}), ("admin/switch", {"what": "forum", "on": False}), ("arena/on", {"on": True}), ("arena/reset", {}), ("admin/code", {"id": self.an})):
            self.assertEqual(admin.post(name, body).code, 200, name)
        rows = admin.get("admin/log").data["rows"]
        self.assertEqual([r["act"] for r in rows[:7]], ["code", "arena/reset", "arena/on", "forum/on", "arena/on", "unlock", "lock"])
        self.assertEqual({r["by"] for r in rows[:7]}, {"Chủ (chu@vidu.vn)"})
        self.assertEqual(self.hub.minds.forum.on(), False)
        self.assertEqual(admin.post("admin/switch", {"what": "khac", "on": True}).code, 400)

    def test_lists_and_health_say_nothing_about_ledgers(self):
        an = self.sign("an")
        an.post("tx", kit.CASH)
        an.post("tx", kit.BUY)
        admin = self.admin()
        row = next(p for p in admin.get("admin/people").data["rows"] if p["id"] == self.an)
        self.assertEqual(set(row), {"id", "email", "name", "state", "role", "made", "seen", "code"})
        for name in ("admin/people", "admin/log", "admin/health"):
            a = admin.get(name)
            self.assertEqual(a.code, 200)
            for mark in ("DGC", "ghi chú", str(self.root.name), "pass", "scrypt", self.an[:8] if name == "admin/health" else "scrypt"):
                self.assertNotIn(mark, a.text, name)
        groups = {g[0]: g[1] for g in admin.get("admin/health").data["groups"]}
        self.assertEqual(list(groups), ["Giá và tin tức", "Mô hình", "Việc nền", "Máy chủ"])
        self.assertTrue(all(len(r) == 3 and r[1] in ("ok", "warn", "bad", "off") for g in groups.values() for r in g))


class Routes(kit.Web):
    def test_every_route_is_sorted(self):
        """Thêm đường mới vào app.py mà chưa xếp loại ở gate.py thì bài này hỏng."""
        special = {("GET", "export"), ("GET", "backup"), ("GET", "live"), ("POST", "import"), ("POST", "restore")}
        every = set(gate.app.ROUTES) | {("POST", s) for s in gate.app.STREAMS} | special
        self.assertEqual(gate.MINE | gate.ADMIN | gate.OFF | {("POST", s) for s in gate.LONG}, every)
        groups = [gate.MINE, gate.ADMIN, gate.OFF, gate.OPEN, gate.SELF, gate.KEEPERS]
        self.assertEqual(sum(map(len, groups)), len(frozenset().union(*groups)))      # không đường nào nằm ở hai nhóm
        self.assertLessEqual(gate.WAITING | gate.SURE, gate.SELF | gate.MINE | gate.KEEPERS)

    def test_what_only_a_home_computer_has_is_off(self):
        admin = self.admin()
        for method, name in sorted(gate.OFF):
            a = admin.get(name) if method == "GET" else admin.post(name, {"on": True})
            self.assertEqual((a.code, a.data["kind"]), (404, "off"), name)
        self.assertEqual(admin.get("about").data, {"version": gate.app.VERSION})
        self.assertEqual(admin.get("ai/detect").data["ok"], False)
        self.assertEqual([admin.get(x).code for x in ("khong-co", "../state", "state/", "STATE", "me/enter", "")], [404] * 6)

    def test_nothing_says_where_files_are(self):
        b = self.sign("chu")
        for method, name in sorted(gate.MINE - {("GET", "live"), ("GET", "export"), ("GET", "backup")}):
            if method == "GET":
                a = b.get(name, symbol="FPT")
                self.assertNotIn(self.root.name, a.text, name)
                self.assertNotRegex(a.text, r"(?i)c:\\\\|/home/|/data/", name)


if __name__ == "__main__":
    unittest.main()
