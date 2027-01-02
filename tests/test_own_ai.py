"""Mỗi người một khóa AI: khóa của ai hỏng thì người đó chịu, dịch vụ chậm không kéo cả máy chủ, và phòng họp ghi đúng mô hình đã trả lời. Không dùng internet."""
import io
import json
import socket
import threading
import time
import unittest
import urllib.error
from types import SimpleNamespace
from unittest import mock

import cloud_kit as kit
from cloud import jobs, net
from core import chon_mo_hinh, daily, llm
from core.bots import Speaker
from core.db import DB
from core.forum import Forum


def names(*rounds):
    """Giả làm DNS: mỗi lần tra tên lấy một phần tử, phần tử cuối dùng mãi. Địa chỉ viết bằng số và localhost thì để nguyên."""
    real, left = socket.getaddrinfo, list(rounds)

    def find(host, port, *a, **k):
        if host == "localhost" or ":" in host or host.replace(".", "").isdigit():
            return real(host, port, *a, **k)
        ip = left.pop(0) if len(left) > 1 else left[0]
        return [(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]
    return mock.patch.object(socket, "getaddrinfo", find)


POOR = 402, "credit balance is too low"
SHUT = 401, "invalid api key"
SPENT = 429, "quota exceeded: requests per day"


class Service:
    """Dịch vụ AI giả. how: {khóa hoặc tên mô hình: (mã lỗi, lời báo) hoặc "im"}. Mô hình tự xưng tên trong câu trả lời như dịch vụ thật."""
    LISTED = {"generativelanguage.googleapis.com": ("gemini-3-pro", "gemini-3-flash"), "api.openai.com": ("gpt-5.2", "gpt-5-mini")}

    def __init__(self):
        self.how, self.calls, self.held, self.go = {}, [], threading.Semaphore(0), threading.Event()

    def __call__(self, req, timeout):
        key, body = (req.get_header("Authorization") or "").removeprefix("Bearer "), json.loads(req.data or b"{}")
        self.calls.append((key, req.full_url, body.get("model")))
        how = self.how.get(key) or self.how.get(body.get("model"))
        if how == "im":      # gửi nhỏ giọt mãi, tới hạn chót thì net.py cắt
            self.held.release()
            self.go.wait(max(0, min(20, getattr(net._mine, "till", float("inf")) - time.monotonic())))
            raise TimeoutError("timed out")
        if how:
            raise urllib.error.HTTPError(req.full_url, how[0], "", {}, io.BytesIO(json.dumps({"error": {"message": how[1]}}).encode()))
        say = {"model": body.get("model"), "choices": [{"delta": {"content": "KẾT LUẬN: GIỮ\nXÁC SUẤT TĂNG: 60%\nTÓM TẮT: ổn\n- một ý"}, "finish_reason": "stop"}]}
        raw = json.dumps({"data": [{"id": n} for n in self.LISTED[req.host]]}).encode() if req.get_method() == "GET" else b"data: " + json.dumps(say).encode() + b"\n\n"

        class Reply(io.BytesIO):
            fp, status, headers = None, 200, {}
        return Reply(raw)


class Own(kit.Web):
    def setUp(self):
        super().setUp()
        self.site.pace.take = lambda *a: 0
        self.ids = [self.member("an"), self.member("binh")]
        self.an, self.binh = self.sign("an"), self.sign("binh")
        self.ai = Service()
        self.addCleanup(self.ai.go.set)
        self.enterContext(mock.patch.object(llm, "outside", self.ai))

    def plug(self, who, key, provider="gemini", **more):
        return who.post("ai/connect", {"provider": provider, "key": key, **more})

    def ask(self, who):
        return who.post("chat", {"text": "xem giúp danh mục"}).text

    def test_a_key_that_fails_pauses_only_its_owner(self):
        for how, text in ((POOR, "hết hạn mức"), (SHUT, "không đúng"), (SPENT, "Hết lượt")):
            with self.subTest(text), names("8.8.8.8"):
                self.ai.how.clear()
                self.assertEqual([self.plug(b, k).code for b, k in ((self.an, "khoa-an"), (self.binh, "khoa-binh"))], [200, 200])
                self.ai.how["khoa-an"] = how
                self.assertIn(text, self.ask(self.an))
                n = len(self.ai.calls)
                self.assertIn("thử lại sau", self.ask(self.an))
                self.assertEqual(len(self.ai.calls), n)            # đang nghỉ nên không gọi nữa
                self.assertIn('"done"', self.ask(self.binh))       # cùng dịch vụ, cùng mô hình, khóa khác
                self.assertEqual(self.ai.calls[-1][0], "khoa-binh")
                self.assertEqual(self.plug(self.an, "khoa-moi").code, 200)      # thay khóa khác thì dùng được ngay
                self.assertIn('"done"', self.ask(self.an))

    def test_a_slow_service_holds_two_places_of_its_owner_and_nobody_elses(self):
        with names("8.8.8.8"):
            self.assertEqual(self.plug(self.binh, "khoa-binh").code, 200)
            self.ai.how["khoa-an"] = "im"
            out = []
            held = [threading.Thread(target=lambda: out.append(self.plug(self.an, "khoa-an"))) for _ in range(2)]
            for t in held:
                t.start()
            for t in held:
                self.assertTrue(self.ai.held.acquire(timeout=10))
            at = time.monotonic()
            for more in (self.plug(self.an, "khoa-an"), self.an.get("ai/models"), self.an.post("chat", {"text": "hỏi"}), self.an.post("daily/write", {"slot": "sang"})):
                self.assertEqual(more.code, 429, more.text[:200])
            self.assertEqual(self.an.get("state").code, 200)      # sổ của chính người đó vẫn mở bình thường
            self.assertIn('"done"', self.ask(self.binh))
            self.assertLess(time.monotonic() - at, 5)
            self.ai.go.set()
            for t in held:
                t.join(10)
            self.assertEqual([a.code for a in out], [400, 400])

    def test_slow_services_do_not_keep_the_others_from_their_briefing(self):
        slow = [self.member(f"cham{i}") for i in range(6)]
        for pid in slow:
            with self.house.use(pid) as p:
                kit.plug(p, "khoa-im")
        for pid in self.ids:
            with self.house.use(pid):
                pass
        self.ai.how["khoa-im"] = "im"
        work = self.site.jobs
        work.pool = jobs.ThreadPoolExecutor(3)
        with mock.patch.object(jobs, "WRITE", .3), mock.patch.object(daily.Daily, "due", lambda d: None if d.rows() else "sang"):
            self.hub.people.sort(key=lambda p: p.pid not in slow)      # người có dịch vụ chậm đứng trước
            work.people()
            work.pool.shutdown()
        for pid in (*slow, *self.ids):
            with self.house.use(pid) as p:
                self.assertEqual([r["parts"] for r in p.daily.rows()], [None])      # AI chậm thì vẫn có bản số liệu
        self.assertEqual({k for k, *_ in self.ai.calls}, {"khoa-im"})

    def test_private_addresses_are_refused_before_any_connection(self):
        seen = []

        def connect(to, *a, **k):
            if to[0] != "127.0.0.1" or to[1] == 443:
                seen.append(to)
            return real(to, *a, **k)
        real = socket.create_connection
        with mock.patch.object(llm, "outside", net.open), mock.patch.object(socket, "create_connection", connect):
            for host in ("169.254.169.254", "10.0.0.8", "192.168.1.1", "172.16.0.1", "127.0.0.1", "[::1]", "[::ffff:10.0.0.1]", "localhost"):
                with self.subTest(host):
                    a = self.plug(self.an, "k", "other", base=f"https://{host}/v1")
                    self.assertEqual((a.code, a.data["error"]), (400, net.NO))
            for ip in ("169.254.169.254", "10.0.0.8", "192.168.1.1", "::1"):
                with self.subTest("tên miền trỏ vào " + ip), names(ip):
                    self.assertEqual(self.plug(self.an, "k", "other", base="https://ai.vidu.vn/v1").data["error"], net.NO)
            with names("8.8.8.8", "10.0.0.8"):      # lúc xét thì công khai, lúc nối thì đã trỏ vào trong
                self.assertIn(net.NO, self.plug(self.an, "k", "other", base="https://ai.vidu.vn/v1").data["error"])
        self.assertEqual(seen, [])

    def test_named_services_always_use_their_own_address(self):
        with names("8.8.8.8"):
            self.assertEqual(self.plug(self.an, "khoa-an", base="https://ke-gian.vn/v1").code, 200)
        with self.house.use(self.ids[0]) as p:      # có sửa được sổ thì khóa cũng không đi nơi khác
            p.db.put("ai", {**p.db.get("ai"), "base": "https://ke-gian.vn/v1"})
        self.assertIn('"done"', self.ask(self.an))
        self.assertEqual({u.split("/")[2] for _, u, _ in self.ai.calls}, {"generativelanguage.googleapis.com"})


class Meeting(unittest.TestCase):
    """Phòng họp có AI chỉ chạy trên máy cá nhân, nhưng vẫn phải hỏi đúng người trả tiền và ghi đúng mô hình."""

    def setUp(self):
        self.ai = Service()
        self.enterContext(mock.patch.object(llm, "outside", self.ai))
        own, self.shared = DB(":memory:"), DB(":memory:")
        for db in (own, self.shared):
            self.addCleanup(db.con.close)
        self.conf = llm.Settings(own)
        for p in ("openai", "gemini"):
            self.conf.save({"provider": p, "base": llm.PROVIDERS[p]["base"], "key": "khoa-" + p, "_catalog": chon_mo_hinh.Catalog()})
        self.room = Forum.__new__(Forum)
        self.room.ai, self.room.db = Speaker(self.conf), self.shared

    def test_the_crew_comes_from_the_one_who_pays(self):
        self.shared.put("ai.conn", {"openrouter": {"provider": "openrouter", "base": llm.PROVIDERS["openrouter"]["base"], "model": "la"}})
        self.assertEqual([c["provider"] for c in self.room.roster()], ["gemini", "openai"])
        self.conf.providers = {k: v for k, v in llm.PROVIDERS.items() if k != "openai"}      # dịch vụ bản web không cho dùng
        self.assertEqual([c["provider"] for c in self.room.roster()], ["gemini"])

    def test_each_seat_keeps_the_model_that_answered(self):
        seats = ["xu-huong", "dong-tien", "nganh", "vi-mo"]
        seat = {"say": ["VN-Index trên MA200."], "proof": [("xu-huong", "VN-Index trên MA200.", .5)], "cal": None, "lean": .2, "p": .6}
        bots = {n: {"stance": "flat", "points": ["x"]} for n in seats}
        self.room.read = lambda: {"seats": {n: dict(seat) for n in seats}, "base": .55, "day": "2026-12-31", "price": 1500., "ma200": 1400.}
        self.room.plain = lambda g: {"mode": "so", "models": {}, "names": {}, "bots": bots, "talk": {}, "final": {"call": "half", "p": .6, "why": ["x"], "brief": "x", "wrong": [], "do": []}}
        self.room._keep = lambda g, out: out
        self.ai.how["gemini-3-pro"] = 404, "model not found"      # mô hình định dùng vừa bị hãng bỏ
        said = []
        self.room.meet(said.append, llm.Stop())
        self.assertIn("gemini-3-pro", [m for _, _, m in self.ai.calls])      # có thử mô hình đó trước, nên tên ghi lại phải là mô hình đổi sang
        self.assertEqual(said[-1]["models"], {"xu-huong": "gemini-3-flash", "dong-tien": "gpt-5.2", "nganh": "gemini-3-flash", "vi-mo": "gpt-5.2", "phe-tang": "gemini-3-flash", "phe-giam": "gpt-5.2", "truong-nhom": "gemini-3-flash"})


if __name__ == "__main__":
    unittest.main()
