"""Đồ nghề chung cho các bài kiểm tra bản web: máy chủ nằm trong thư mục tạm, không internet, băm mật khẩu nhẹ cho nhanh."""
import http.client
import io
import json
import select
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

try:
    from cloud import accounts, conf, gate, house, jobs, keep, sealed
except ImportError as e:
    raise unittest.SkipTest(f"Chưa cài gói của bản web: pip install -r requirements-may-chu.txt ({e})")

import fake_market
from core import chon_mo_hinh, info, llm, market, newsroom

SECRET, GOOD = "k" * 20 + "AbCdEfGh0123456789_-zyxwvut", "Mưa rơi trên mái hiên"
LISTED = [{"s": s, "n": f"Công ty {s}", "x": "HOSE"} for s in ("DGC", "FPT", "HPG", "PNJ", "VCB", "XYZ")]      # DGC, PNJ, XYZ không nằm trong danh sách theo dõi có sẵn, XYZ cũng không thuộc nhóm mã lớn
CASH = {"kind": "deposit", "ts": "2026-12-01T09:00", "amount": 1e8}
BUY = {"kind": "buy", "symbol": "DGC", "ts": "2026-12-21T10:00", "qty": 100, "price": 100, "stop": 95, "target": 120, "note": "ghi chú riêng của tôi"}


def plug(person, key, provider="gemini"):
    """Nối AI cho một người mà không gọi ra ngoài: như llm.connect nhưng bỏ câu hỏi thử."""
    person.ai.conf.save({"provider": provider, "base": llm.PROVIDERS[provider]["base"], "key": key, "_catalog": chon_mo_hinh.Catalog()})


def here(connect):
    """Chốt chặn cuối: nguồn nào quên chưa giả thì cũng không ra được internet."""
    def go(address, *a, **k):
        if address[0] != "127.0.0.1":
            raise OSError("bài kiểm tra không được dùng internet")
        return connect(address, *a, **k)
    return go


def settings(root, **more):
    """Biến môi trường của một bản web chỉ mở trên máy này."""
    return {"SO_GIAO_DICH_DATA": str(root / "so"), "SO_GIAO_DICH_SAO_LUU": str(root / "luu"), "SO_GIAO_DICH_BI_MAT": SECRET, "SO_GIAO_DICH_TEN_MIEN": "127.0.0.1", **more}


class Base(unittest.TestCase):
    """Một bản web trong bộ nhớ, chưa mở cổng nào."""

    def setUp(self):
        for where, name in ((market, "fetch"), (info, "raw"), (newsroom.Newsroom, "_get")):
            self.enterContext(mock.patch.object(where, name, side_effect=market.Offline("bị chặn")))
        self.enterContext(mock.patch.object(socket, "create_connection", here(socket.create_connection)))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="so-thu-", ignore_cleanup_errors=True)))
        self.conf = conf.read(settings(self.root))
        self.conf.data.mkdir()
        self.safe = sealed.Safe(self.conf.secrets)
        self.accounts = accounts.Accounts(self.conf.data / "tai-khoan.db", self.safe, cost=(4, 8, 1))
        self.addCleanup(self.accounts.con.close)
        self.house = house.House(self.conf, self.accounts, self.safe)
        self.addCleanup(self.house.close)
        self.hub = self.house.hub
        self.hub.market.listed["vn"] = (time.time() + 9e9, LISTED)
        self.chu = self.accounts.make_admin("chu@vidu.vn", "Chủ", GOOD)

    def member(self, name):
        """Một tài khoản đã được duyệt. Trả về mã tài khoản."""
        self.accounts.pace.rows.clear()
        self.accounts.join(f"{name}@vidu.vn", name.capitalize(), GOOD, "1.1.1.1")
        pid = self.accounts.one("SELECT id FROM person WHERE email=?", f"{name}@vidu.vn")["id"]
        self.accounts.approve(self.chu, pid)
        return pid


class Browser:
    """Một trình duyệt: giữ cookie, gửi đúng những dấu hiệu mà trang thật gửi. head: dòng đầu ghi đè, None là bỏ dòng đó."""

    def __init__(self, port, host=None, **head):
        self.port, self.host, self.jar, self.head = port, host or f"127.0.0.1:{port}", {}, head

    def heads(self, method, head=None):
        h = {"Host": self.host, "Sec-Fetch-Site": "same-origin", "User-Agent": "Mozilla/5.0 (Windows NT 10.0) Chrome/140"}
        if self.jar:
            h["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.jar.items())
        if method == "POST":
            h.update({"X-App": "so-giao-dich", "Origin": f"http://{self.host}"})
        return {k: v for k, v in {**h, **self.head, **(head or {})}.items() if v is not None}

    def send(self, method, path, body=None, head=None):
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        con.request(method, path, body, self.heads(method, head))
        r = con.getresponse()
        raw = r.read()
        con.close()
        for line in r.headers.get_all("Set-Cookie") or []:
            name, _, value = line.split(";")[0].partition("=")
            self.jar.pop(name, None)
            if value:
                self.jar[name] = value
        try:
            data = json.loads(raw)
        except ValueError:
            data = None
        return SimpleNamespace(code=r.status, head=r.headers, raw=raw, text=raw.decode("utf-8", "replace"), data=data)

    def get(self, name, /, market="vn", head=None, **q):
        return self.send("GET", f"/api/{name}?{urlencode({'market': market, **q})}", head=head)

    def post(self, name, /, body=None, market="vn", raw=None, head=None, **q):
        return self.send("POST", f"/api/{name}?{urlencode({'market': market, **q})}", json.dumps(body or {}).encode() if raw is None else raw, head)

    def watch(self, market="vn", **q):
        """Mở đường giá trực tiếp và nghe ở phía sau."""
        return Ear(self, f"/api/live?{urlencode({'market': market, **q})}")


class Ear:
    """Một trang đang mở: nhớ mọi thứ máy chủ đẩy về. Tự giữ kết nối, vì trên Windows đóng từ luồng khác không đánh thức được chỗ đang chờ đọc."""

    def __init__(self, browser, path):
        self.line, self.got, self.off, self.closed = socket.create_connection(("127.0.0.1", browser.port), 10), b"", False, threading.Event()
        self.line.sendall("\r\n".join([f"GET {path} HTTP/1.1", *(f"{k}: {v}" for k, v in browser.heads("GET").items()), "", ""]).encode())
        while b"\r\n\r\n" not in self.got and (part := self.line.recv(65536)):
            self.got += part
        top, _, self.got = self.got.partition(b"\r\n\r\n")
        first, _, rest = top.partition(b"\r\n")
        self.code, self.head = int(first.split()[1]), http.client.parse_headers(io.BytesIO(rest + b"\r\n\r\n"))
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        try:
            while not self.off:
                if select.select([self.line], [], [], .05)[0]:
                    part = self.line.recv(65536)
                    if not part:
                        break
                    self.got += part
        except OSError:
            pass
        self.line.close()
        self.closed.set()

    @property
    def text(self):
        return self.got.decode("utf-8", "replace")

    def until(self, text, wait=5):
        """Chờ tới khi nghe thấy text."""
        end = time.monotonic() + wait
        while text not in self.text and time.monotonic() < end and not self.closed.is_set():
            time.sleep(.01)
        return text in self.text

    def close(self):
        self.off = True
        self.closed.wait(5)


class Web(Base):
    """Bản web đang mở cổng trên máy này, giá lấy từ thị trường giả. Việc nền không tự chạy, bài nào cần thì gọi."""
    more = {}

    def setUp(self):
        super().setUp()
        self.conf = conf.read(settings(self.root, **self.more))
        market.fetch.side_effect = fake_market.fetch
        self.hub.market.listed["vn"] = (time.time() + 9e9, [{"s": s, "n": f"Công ty {s}", "x": x} for s, x in sorted(fake_market.LISTED.items())])
        self.enterContext(mock.patch.dict(market._DOWN, clear=True))
        self.hub.minds.board.wake = lambda: None                   # chấm điểm cả thị trường nặng và chạy ở phía sau, các bài này không cần
        self.hub.minds.ml.start = lambda want=None: None
        self.keep = keep.Keep(self.house, self.accounts, self.conf.saves)
        self.site = gate.Site(self.conf, self.accounts, self.house, self.keep)
        self.site.jobs = jobs.Jobs(self.site)
        self.server = gate.Server(("127.0.0.1", 0), self.site)
        self.port = self.server.server_port
        self.addCleanup(self.server.server_close)
        threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.site.cut, lambda s: True)

    def browser(self, **head):
        return Browser(self.port, **head)

    def sign(self, name, password=GOOD):
        """Một trình duyệt đã đăng nhập bằng tài khoản name@vidu.vn."""
        b = self.browser()
        a = b.post("me/enter", {"email": f"{name}@vidu.vn", "password": password})
        self.assertEqual(a.code, 200, a.text)
        return b

    def admin(self):
        """Trình duyệt của quản trị viên, đã nhập lại mật khẩu."""
        b = self.sign("chu")
        self.assertEqual(b.post("me/confirm", {"password": GOOD}).code, 200)
        return b

    def raw(self, data, wait=3):
        """Gửi nguyên văn, trả về mọi thứ máy chủ gửi lại cho tới khi nó đóng kết nối hoặc hết giờ."""
        with socket.create_connection(("127.0.0.1", self.port), 5) as s:
            s.sendall(data)
            s.settimeout(wait)
            out = b""
            try:
                while part := s.recv(65536):
                    out += part
            except TimeoutError:
                return out, False
            except ConnectionError:
                pass
            return out, True
