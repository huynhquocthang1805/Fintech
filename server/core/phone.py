"""Điện thoại: báo tin qua ntfy, và mở sổ bằng trình duyệt điện thoại trong cùng mạng Wi-Fi."""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import queue
import secrets
import socket
import threading
import time
import urllib.request

from . import market as mk

NTFY = "https://ntfy.sh"
TRY = 6             # nhập sai chừng này lần thì mã cũ bị hủy
LIFE = 600          # mã ghép dùng trong 10 phút


class Push:
    """Gửi thông báo về điện thoại qua ntfy. Kênh là một cái tên ngẫu nhiên dài, ai biết tên thì đọc được nên không gửi số tiền."""

    def __init__(self, db, bus):
        self.db, self.jobs, self.error = db, queue.Queue(200), None
        bus.ears.append(self.hear)
        threading.Thread(target=self._work, daemon=True).start()

    def conf(self):
        c = self.db.get("push") or {}
        if not c.get("topic"):
            c = {"on": False, "night": True, **c, "topic": "so-giao-dich-" + secrets.token_hex(10)}
            self.db.put("push", c)
        return c

    def public(self):
        c = self.conf()
        return {**c, "url": f"{NTFY}/{c['topic']}", "error": self.error}

    def set(self, x):
        c = self.conf()
        for k in ("on", "night"):
            if isinstance(x.get(k), bool):
                c[k] = x[k]
        if x.get("renew"):
            c["topic"] = "so-giao-dich-" + secrets.token_hex(10)
        self.db.put("push", c)
        return self.public()

    def hear(self, row):
        c = self.conf()
        h = mk.now_vn().hour
        if c["on"] and row["level"] >= 2 and (row["level"] >= 3 or not c.get("night", True) or 7 <= h < 22):
            self.put(row["title"], row["text"], row["level"], row["kind"])

    def put(self, title, text, level=2, kind="note"):
        try:
            self.jobs.put_nowait({"topic": self.conf()["topic"], "title": title, "message": text[:900], "priority": 5 if level >= 3 else 4, "tags": {"stop": ["rotating_light"], "target": ["dart"], "alert": ["bell"], "story": ["newspaper"], "brief": ["memo"]}.get(kind, ["chart_with_upwards_trend"])})
        except queue.Full:
            pass

    def _work(self):
        while True:
            x = self.jobs.get()
            for k in range(3):
                try:
                    self.send(x)
                    self.error = None
                    break
                except (OSError, ValueError) as e:
                    self.error = str(e)[:120]
                    time.sleep(3 * (k + 1))
            time.sleep(0.4)

    def send(self, x):
        q = urllib.request.Request(NTFY, data=json.dumps(x, ensure_ascii=False).encode("utf-8"), headers={"Content-Type": "application/json", "User-Agent": mk.HEADERS["User-Agent"]})
        with urllib.request.urlopen(q, timeout=12, context=mk._CTX) as r:
            r.read(2000)


def lan():
    """Địa chỉ của máy này trong mạng Wi-Fi. Không gửi gì ra ngoài, chỉ hỏi hệ điều hành sẽ đi bằng cổng mạng nào."""
    for to in ("8.8.8.8", "192.168.1.1", "10.0.0.1"):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect((to, 53))
            ip = s.getsockname()[0]
            if not ip.startswith("127."):
                return ip
        except OSError:
            continue
        finally:
            s.close()
    return None


def private(host):
    """Tên máy trong thanh địa chỉ phải là một địa chỉ mạng nội bộ, để trang lạ trên mạng không mượn đường vào sổ."""
    name = host.rsplit(":", 1)[0].strip("[]")
    try:
        ip = ipaddress.ip_address(name)
        return ip.is_private or ip in ipaddress.ip_network("100.64.0.0/10")      # dải thứ hai là mạng riêng kiểu Tailscale
    except ValueError:
        return False


class Door:
    """Cửa vào cho điện thoại. Chỉ mở khi người dùng bật, và chỉ máy đã ghép bằng mã mới vào được."""

    def __init__(self, db, build):
        """build(cổng) trả về một máy chủ đang chạy ở cổng đó, hoặc ném OSError."""
        self.db, self.build, self.server, self.port, self.code, self.error, self.guard = db, build, None, None, None, None, threading.Lock()
        if (db.get("door") or {}).get("on"):
            self.open()

    def open(self):
        with self.guard:
            if self.server:
                return True
            for port in range(8780, 8790):
                try:
                    self.server, self.port, self.error = self.build(port), port, None
                    return True
                except OSError as e:
                    self.error = str(e)
            return False

    def shut(self):
        with self.guard:
            s, self.server, self.port, self.code = self.server, None, None, None
        if s:
            threading.Thread(target=s.shutdown, daemon=True).start()
            s.server_close()

    def set(self, on):
        self.db.put("door", {"on": bool(on)})
        self.open() if on else self.shut()
        return self.public()

    def public(self):
        ip = lan()
        out = {"on": bool(self.server), "error": self.error, "address": f"http://{ip}:{self.port}" if self.server and ip else None,
               "phones": [{k: p.get(k) for k in ("id", "name", "at", "seen")} for p in self.db.get("phones") or []]}
        if self.server and ip:
            c = self.code
            if not c or c["until"] < time.time():
                c = self.code = {"long": secrets.token_urlsafe(18), "short": f"{secrets.randbelow(10 ** 8):08d}", "until": time.time() + LIFE, "tries": 0}
            out.update(code=c["short"], link=f"{out['address']}/#ghep={c['long']}", left=round(c["until"] - time.time()))
        return out

    def pair(self, code, name):
        """Đổi mã ghép lấy chìa khóa. Mỗi mã dùng một lần, sai quá nhiều thì mã bị hủy."""
        with self.guard:
            c, code = self.code, str(code or "").replace(" ", "")
            if not c or c["until"] < time.time():
                return None
            if not (hmac.compare_digest(code.encode(), c["long"].encode()) or hmac.compare_digest(code.encode(), c["short"].encode())):
                c["tries"] += 1
                if c["tries"] >= TRY:
                    self.code = None
                return None
            self.code = None
            key = secrets.token_urlsafe(32)
            now = mk.now_vn().isoformat()[:16]
            phones = (self.db.get("phones") or [])[-9:]
            self.db.put("phones", phones + [{"id": secrets.token_hex(4), "name": str(name or "Điện thoại")[:40], "hash": hashlib.sha256(key.encode()).hexdigest(), "at": now, "seen": now}])
            return key

    def known(self, key):
        if not key:
            return None
        h, phones = hashlib.sha256(key.encode()).hexdigest(), self.db.get("phones") or []
        for p in phones:
            if hmac.compare_digest(p["hash"], h):
                now = mk.now_vn().isoformat()[:16]
                if (p.get("seen") or "")[:15] != now[:15]:
                    p["seen"] = now
                    self.db.put("phones", phones)
                return p
        return None

    def drop(self, pid):
        self.db.put("phones", [p for p in self.db.get("phones") or [] if p["id"] != pid])
        return self.public()
