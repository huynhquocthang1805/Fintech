"""Đường ra của AI trên bản web: chỉ HTTPS, cổng 443, tới địa chỉ công khai.

Người dùng được tự nhập địa chỉ dịch vụ AI. Không chặn thì ai cũng nhờ được máy chủ gọi vào mạng nội bộ của nó.
Tên miền chỉ tra một lần: kiểm tra xong thì nối thẳng tới đúng địa chỉ vừa kiểm tra, nên đổi DNS giữa chừng cũng không lách được.
"""
from __future__ import annotations

import http.client
import io
import ipaddress
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
from contextlib import contextmanager

from core import market as mk
from core.live import readable
from core.llm import LLMError

MOST, LINE, LINES = 20_000_000, 1_000_000, 60_000      # cả câu trả lời, một dòng, và số dòng
SPAN, QUICK = 600, 20                                  # số giây tối đa cho một câu trả lời của AI, và cho một lần hỏi ngắn như danh sách mô hình
_mine = threading.local()
NO = "Không dùng được địa chỉ này. Bản web chỉ nối tới dịch vụ AI công khai, địa chỉ bắt đầu bằng https://"
# is_global của Python đổi theo phiên bản nên liệt kê thẳng ra đây. 168.63.129.16 là dịch vụ nội bộ của máy chủ thuê ở Azure
SHUT = tuple(map(ipaddress.ip_network, """0.0.0.0/8 10.0.0.0/8 100.64.0.0/10 127.0.0.0/8 169.254.0.0/16 172.16.0.0/12 192.0.0.0/24 192.0.2.0/24 192.88.99.0/24 192.168.0.0/16
 198.18.0.0/15 198.51.100.0/24 203.0.113.0/24 224.0.0.0/3 168.63.129.16/32 2001::/23 2001:db8::/32 2002::/16 3fff::/20""".split()))
WIDE6 = ipaddress.ip_network("2000::/3")            # chỉ dải này của IPv6 là địa chỉ công khai


@contextmanager
def within(seconds):
    """Mọi lời gọi AI trong khối này, kể cả nhiều lời gọi nối nhau, phải xong trong chừng ấy giây. Chỉ tính cho luồng đang chạy."""
    was, _mine.till = getattr(_mine, "till", float("inf")), time.monotonic() + seconds
    try:
        yield
    finally:
        _mine.till = was


def public(ip):
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return a.is_global and (a.version == 4 or a in WIDE6) and not any(a in n for n in SHUT if n.version == a.version)


def check(url):
    """Các địa chỉ IP được phép nối cho đường dẫn này. Sai gì cũng báo cùng một câu, để không ai dò được mạng nội bộ có những máy nào."""
    try:
        u = urllib.parse.urlsplit(url)
        host, port = u.hostname, u.port
        if u.scheme != "https" or not host or "@" in u.netloc or port not in (None, 443) or not host.isascii() or any(c <= " " for c in url):
            raise ValueError
        ips = list(dict.fromkeys(a[4][0] for a in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)))
    except (OSError, ValueError, UnicodeError):
        raise LLMError(NO)
    if not ips or not all(map(public, ips)):
        raise LLMError(NO)
    return host, ips


class _Sock(ssl.SSLSocket):
    """Đường dây cứ một phần tư giây ngó lại xem có lệnh dừng hay đã quá giờ chưa. Trên Windows, cắt đường dây từ luồng khác không đánh thức được chỗ đang chờ."""
    off, gap, till = False, 60, float("inf")

    def recv_into(self, buffer, nbytes=None, flags=0):
        end = min(time.monotonic() + self.gap, self.till)
        while not self.pending() and not readable(self, .25):
            if self.off or time.monotonic() > end:
                raise TimeoutError("timed out")
        if time.monotonic() > self.till:      # nhỏ giọt từng chút cũng không kéo dài thêm được
            raise TimeoutError("timed out")
        return super().recv_into(buffer, nbytes, flags)

    def shutdown(self, how):
        self.off = True
        super().shutdown(how)


CTX = mk._context()
CTX.sslsocket_class = _Sock


class _Line(http.client.HTTPSConnection):
    """Nối tới địa chỉ đã kiểm tra, chứng chỉ vẫn đối chiếu với tên miền."""

    def __init__(self, host, ips, timeout):
        super().__init__(host, 443, timeout=timeout, context=CTX)
        self.ips, self.till = ips[:4], min(time.monotonic() + (SPAN if timeout > 60 else QUICK), getattr(_mine, "till", float("inf")))

    def left(self, most):
        """Số giây còn được chờ cho bước này."""
        s = min(self.timeout, most, self.till - time.monotonic())
        if s <= 0:
            raise TimeoutError("timed out")
        return s

    def connect(self):
        for k, ip in enumerate(self.ips):
            try:
                raw = socket.create_connection((ip, 443), self.left(15))
                break
            except OSError:
                if k == len(self.ips) - 1:
                    raise
        try:
            raw.settimeout(self.left(30))
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise
        self.sock.gap, self.sock.till = self.timeout, self.till


class Reply:
    """Câu trả lời có giới hạn độ dài. Có đủ những gì llm.py dùng: read, đọc từng dòng, fp."""

    def __init__(self, line, r):
        self.line, self.r, self.fp, self.headers, self.left = line, r, r.fp, r.headers, MOST

    def _count(self, got):
        self.left -= len(got)
        if self.left < 0:
            raise ValueError("câu trả lời quá dài")
        return got

    def read(self, n=None):
        return self._count(self.r.read(self.left + 1 if n is None or n < 0 else min(n, self.left + 1)))

    def __iter__(self):
        for _ in range(LINES):
            got = self._count(self.r.readline(LINE))
            if not got:
                return
            if len(got) >= LINE:
                raise ValueError("dòng quá dài")
            yield got
        raise ValueError("quá nhiều dòng")

    def close(self):
        self.r.close()
        self.line.close()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def open(req, timeout=60):
    """Thay urllib trong llm._open. Không đi qua proxy, không theo chuyển hướng: chuyển hướng cũng là lỗi, để khóa không đi sang nơi khác."""
    line = _Line(*check(req.full_url), timeout)
    try:
        line.request(req.get_method(), req.selector, req.data, {**dict(req.header_items()), "Connection": "close"})
        out = Reply(line, line.getresponse())
        if out.r.status >= 300:
            raise urllib.error.HTTPError(req.full_url, out.r.status, out.r.reason, out.headers, io.BytesIO(out.read(20_000)))
        return out
    except BaseException:
        line.close()
        raise
