"""Đếm số lần trong một khoảng thời gian trượt. Chỉ nằm trong bộ nhớ: máy chủ khởi động lại thì đếm lại từ đầu."""
from __future__ import annotations

import ipaddress
import threading
import time
from collections import deque


class Limits:
    def __init__(self, clock=time.monotonic, most=50_000):
        self.clock, self.most, self.lock, self.rows = clock, most, threading.Lock(), {}

    def take(self, key, many, span):
        """Lấy một lượt. Trả về 0 nếu còn lượt, hết lượt thì trả về số giây phải chờ."""
        now = self.clock()
        with self.lock:
            if key not in self.rows and len(self.rows) >= self.most:
                self._sweep(now)
            _, at = self.rows.setdefault(key, (span, deque()))
            while at and at[0] <= now - span:
                at.popleft()
            if len(at) >= many:
                return max(1, at[0] + span - now)
            at.append(now)
            return 0

    def give(self, key):
        """Trả lại lượt vừa lấy, ví dụ khi mật khẩu đúng."""
        with self.lock:
            at = self.rows.get(key, (0, ()))[1]
            if at:
                at.pop()

    def _sweep(self, now):
        """Đầy thì bỏ những dòng đã hết hạn, vẫn đầy thì bỏ bớt dòng cũ nhất."""
        for k in [k for k, (span, at) in self.rows.items() if not at or at[-1] <= now - span]:
            del self.rows[k]
        for k in list(self.rows)[:max(0, len(self.rows) - self.most + self.most // 10)]:
            del self.rows[k]


def nearby(ip):
    """Gộp các địa chỉ của cùng một nhà: IPv6 lấy 64 bit đầu, IPv4 giữ nguyên."""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return "?"
    a = getattr(a, "ipv4_mapped", None) or a
    return str(a) if a.version == 4 else str(ipaddress.ip_network((a, 64), strict=False))


def region(ip):
    """Rộng hơn một chút, để nhận ra mạng quen dù nhà mạng đổi số cuối: IPv4 lấy 24 bit đầu, IPv6 lấy 48."""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return "?"
    a = getattr(a, "ipv4_mapped", None) or a
    return str(ipaddress.ip_network((a, 24 if a.version == 4 else 48), strict=False))
