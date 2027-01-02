"""Đường ra của AI trên bản web: không địa chỉ nào dẫn được vào mạng nội bộ. Không dùng internet."""
import http.server
import json
import socket
import ssl
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

from cloud import net
from core import llm


def names(*ips):
    """Giả làm DNS: tên nào cũng ra các địa chỉ này."""
    return mock.patch.object(socket, "getaddrinfo", lambda host, port, *a, **k: [(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in ips])


class Addresses(unittest.TestCase):
    def test_public_and_private_addresses(self):
        for ip in ("8.8.8.8", "104.18.6.192", "2606:4700::6812:6c0", "2404:6800:4005:80b::200a"):
            self.assertTrue(net.public(ip), ip)
        for ip in ("127.0.0.1", "0.0.0.0", "10.1.2.3", "172.16.0.1", "172.31.255.255", "192.168.1.1", "169.254.169.254", "100.64.0.1", "100.100.100.200", "168.63.129.16", "192.0.0.192", "198.18.0.1",
                   "224.0.0.1", "240.0.0.1", "255.255.255.255", "::", "::1", "fe80::1", "fe80::1%eth0", "fc00::1", "fd00:ec2::254", "ff02::1", "::ffff:127.0.0.1", "::ffff:8.8.8.8", "::127.0.0.1", "64:ff9b::7f00:1",
                   "64:ff9b:1::1", "2002:7f00:1::", "2001:0:4136:e378:8000:63bf:3fff:fdd2", "2001:db8::1", "3fff::1", "rác", ""):
            self.assertFalse(net.public(ip), ip)

    def test_only_https_addresses_without_tricks(self):
        with names("8.8.8.8"):
            self.assertEqual(net.check("https://ai.vidu.vn/v1/models"), ("ai.vidu.vn", ["8.8.8.8"]))
            self.assertEqual(net.check("https://ai.vidu.vn:443/v1")[0], "ai.vidu.vn")
            for url in ("http://ai.vidu.vn/v1", "https://ai.vidu.vn:8443/v1", "https://ai.vidu.vn:22", "https://a@ai.vidu.vn/", "https://a:b@ai.vidu.vn/", "ftp://ai.vidu.vn", "file:///etc/passwd", "https:///v1", "", "https://ai.vidu.vn\r\nX: y/",
                        "https://ai.vidu.vn:99999/", "https://аi.vidu.vn/"):
                with self.subTest(url), self.assertRaises(llm.LLMError) as e:
                    net.check(url)
                self.assertEqual(str(e.exception), net.NO)

    def test_every_answer_of_the_name_must_be_public(self):
        for ips in ((), ("127.0.0.1",), ("8.8.8.8", "10.0.0.5"), ("169.254.169.254",), ("::1",), ("2606:4700::1", "fd00::1")):
            with self.subTest(ips), names(*ips), self.assertRaises(llm.LLMError) as e:
                net.check("https://ai.vidu.vn/v1")
            self.assertEqual(str(e.exception), net.NO)      # cùng một câu, kể cả khi không có tên miền đó

    def test_numbers_that_look_like_names(self):
        for host in ("2130706433", "0x7f000001", "127.1", "0177.0.0.1", "localhost", "[::1]", "[::ffff:127.0.0.1]", "127.0.0.1"):
            with self.subTest(host), self.assertRaises(llm.LLMError):
                net.check(f"https://{host}/v1")

    def test_the_name_is_looked_up_once(self):
        """Lần tra thứ hai mà trả về 127.0.0.1 thì cũng không ai dùng tới."""
        seen, answers = [], [["8.8.8.8"], ["127.0.0.1"]]

        def lookup(host, port, *a, **k):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (answers.pop(0)[0], port))]

        def connect(to, timeout=None, *a, **k):
            seen.append(to)
            raise OSError("không nối thật")
        with mock.patch.object(socket, "getaddrinfo", lookup), mock.patch.object(socket, "create_connection", connect), mock.patch.object(llm, "outside", net.open):
            with self.assertRaises(llm.LLMError):
                llm._get({"provider": "other", "base": "https://ai.vidu.vn/v1", "key": "k"}, "/models")
        self.assertEqual(seen, [("8.8.8.8", 443)])

    def test_a_name_with_hundreds_of_addresses_is_not_tried_for_hours(self):
        seen = []

        def connect(to, timeout=None, *a, **k):
            seen.append(to[0])
            raise OSError("không nối thật")
        with names(*(f"8.8.{i}.8" for i in range(200))), mock.patch.object(socket, "create_connection", connect), mock.patch.object(llm, "outside", net.open), self.assertRaises(llm.LLMError):
            llm._get({"provider": "other", "base": "https://ai.vidu.vn/v1", "key": "k"}, "/models")
        self.assertEqual(len(seen), 4)


def certificate(folder, host):
    """Chứng chỉ tự ký cho một tên miền thử."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    key, name, now = ec.generate_private_key(ec.SECP256R1()), x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, host)]), datetime.now(timezone.utc)
    cert = x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(1).not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=1)) \
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(host)]), False).add_extension(x509.BasicConstraints(True, None), True).sign(key, hashes.SHA256())
    both = Path(folder) / "ai.pem"
    both.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()) + cert.public_bytes(serialization.Encoding.PEM))
    return both


class Talking(unittest.TestCase):
    """Nói chuyện thật với một máy chủ HTTPS dựng tạm: chỉ thay chỗ tra tên và chỗ nối, phần còn lại chạy như thật."""

    @classmethod
    def setUpClass(cls):
        try:
            import cryptography  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("Chưa cài gói của bản web: pip install -r requirements-may-chu.txt")
        cls.folder = cls.enterClassContext(tempfile.TemporaryDirectory(prefix="so-thu-", ignore_cleanup_errors=True))
        pem = certificate(cls.folder, "ai.vidu.vn")

        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def do_GET(self):
                self.server.seen.append((self.command, self.path, dict(self.headers), self.rfile.read(int(self.headers.get("Content-Length") or 0))))
                code, head, body = self.server.answer
                self.send_response(code)
                for k, v in {"Content-Length": str(len(body)), **head}.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)
                self.server.hold.wait(20)      # bình thường cờ đang bật nên đi qua luôn
            do_POST = do_GET
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        cls.server.daemon_threads, cls.server.hold = True, threading.Event()
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(pem)
        cls.server.socket = ctx.wrap_socket(cls.server.socket, server_side=True)
        cls.server.handle_error = lambda *a: None
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.server.shutdown)
        cls.trust = ssl.create_default_context(cafile=str(pem))
        cls.trust.sslsocket_class = net._Sock

    def setUp(self):
        self.server.seen, self.server.answer = [], (200, {}, b"{}")
        self.server.hold.set()

        def connect(to, timeout=None):      # nối vào máy chủ thử thay cho địa chỉ được hỏi
            x = socket.socket()
            x.settimeout(timeout)
            x.connect(self.server.server_address[:2])
            return x
        for p in (names("8.8.8.8"), mock.patch.object(socket, "create_connection", connect),
                  mock.patch.object(net, "CTX", self.trust), mock.patch.object(llm, "outside", net.open)):
            self.enterContext(p)

    cfg = {"provider": "other", "base": "https://ai.vidu.vn/v1", "key": "sk-thu", "model": "m"}

    def test_a_normal_call(self):
        self.server.answer = 200, {}, json.dumps({"data": [{"id": "m"}]}).encode()
        self.assertEqual(llm.models(self.cfg)[1], ["m"])
        how, path, head, _ = self.server.seen[0]
        self.assertEqual((how, path, head["Host"], head["Authorization"]), ("GET", "/v1/models", "ai.vidu.vn", "Bearer sk-thu"))

    def test_a_streamed_answer(self):
        rows = [{"choices": [{"delta": {"content": x}}]} for x in ("xin ", "chào")]
        self.server.answer = 200, {}, b"".join(b"data: " + json.dumps(r).encode() + b"\n\n" for r in rows) + b"data: [DONE]\n\n"
        out = list(llm.stream(self.cfg, "s", [{"role": "user", "text": "hỏi"}]))
        self.assertEqual((out[-1][0], out[-1][1]["text"]), ("end", "xin chào"))
        self.assertEqual(json.loads(self.server.seen[0][3])["model"], "m")

    def test_redirects_are_errors(self):
        self.server.answer = 302, {"Location": "https://noi-khac.vn/"}, b"di cho khac"
        with self.assertRaises(llm.LLMError) as e:
            llm._get(self.cfg, "/models")
        self.assertIn("302", str(e.exception))
        self.assertEqual(len(self.server.seen), 1)

    def test_errors_keep_the_words_of_the_service(self):
        self.server.answer = 401, {}, json.dumps({"error": {"message": "bad"}}).encode()
        with self.assertRaises(llm.LLMError) as e:
            llm._get(self.cfg, "/models")
        self.assertEqual(e.exception.kind, "key")

    def test_a_certificate_for_another_name_is_refused(self):
        with self.assertRaises(llm.LLMError) as e:
            llm._get({**self.cfg, "base": "https://khac.vidu.vn/v1"}, "/models")
        self.assertEqual((e.exception.kind, self.server.seen), ("net", []))

    def test_endless_answers_are_cut(self):
        self.server.answer = 200, {}, b"x" * 5000
        with mock.patch.object(net, "MOST", 1000), self.assertRaises(llm.LLMError):
            llm._get(self.cfg, "/models")
        with mock.patch.object(net, "LINE", 1000), self.assertRaises(llm.LLMError):
            list(llm.stream(self.cfg, "s", [{"role": "user", "text": "hỏi"}]))

    def silent(self, work):
        """Máy chủ gửi vài chữ rồi im, vẫn giữ kết nối. Trả về (kết quả của work, số giây đã chờ)."""
        self.server.answer = 200, {"Content-Length": "100"}, b"data: "
        self.server.hold.clear()
        self.addCleanup(self.server.hold.set)
        out, at = [], time.monotonic()

        def run():
            try:
                out.append(work())
            except (llm.LLMError, llm.Stopped) as e:
                out.append(type(e).__name__)
        t = threading.Thread(target=run, daemon=True)
        t.start()
        t.join(6)
        return out, time.monotonic() - at

    def test_slow_answers_are_cut(self):
        ask = lambda: list(llm.stream(self.cfg, "s", [{"role": "user", "text": "hỏi"}]))
        for name, work in (("QUICK", lambda: llm._get(self.cfg, "/models", None, 15)), ("SPAN", ask)):      # danh sách mô hình có hạn ngắn hơn hẳn một câu trả lời
            with self.subTest(name), mock.patch.object(net, name, .5):
                out, took = self.silent(work)
                self.assertEqual(out, ["LLMError"])
                self.assertTrue(.4 < took < 3, took)
        self.assertLess(net.QUICK * llm.MAX_LIST_PAGES, net.SPAN)

    def test_many_calls_share_one_deadline(self):
        def work():
            n = 0
            with net.within(.6):
                while True:
                    try:
                        llm._get(self.cfg, "/models", None, 15)
                    except llm.LLMError:
                        n += 1
                        if n == 3:
                            return n
        out, took = self.silent(work)
        self.assertEqual(out, [3])      # lần đầu đợi tới hạn, các lần sau hỏng ngay
        self.assertTrue(.5 < took < 3, took)
        self.server.hold.set()
        self.server.answer = 200, {}, b"{}"
        self.assertEqual(llm._get(self.cfg, "/models"), {})      # ra khỏi khối thì hết hạn chót

    def test_a_flood_of_lines_is_cut(self):
        self.server.answer = 200, {}, b"data: {}\n" * 300
        with mock.patch.object(net, "LINES", 200), self.assertRaises(llm.LLMError):
            list(llm.stream(self.cfg, "s", [{"role": "user", "text": "hỏi"}]))

    def test_model_names_as_long_as_a_book_are_skipped(self):
        self.server.answer = 200, {}, json.dumps({"data": [{"id": "m" * 1_000_000}, {"id": "ngắn"}]}).encode()
        self.assertEqual(llm.models(self.cfg)[1], ["ngắn"])

    def test_stop_cuts_the_line(self):
        stop = llm.Stop()
        threading.Timer(.5, stop.set).start()
        out, took = self.silent(lambda: list(llm.stream(self.cfg, "s", [{"role": "user", "text": "hỏi"}], stop=stop)))
        self.assertEqual(out, ["Stopped"])
        self.assertTrue(.4 < took < 3, took)


if __name__ == "__main__":
    unittest.main()
