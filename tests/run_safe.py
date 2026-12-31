"""Chạy Sổ giao dịch trên dữ liệu thử, không bao giờ mở sổ thật.

    python tests/run_safe.py

Sổ, bản sao lưu và cả thư mục người dùng đều nằm trong một thư mục tạm mới, dừng lại là xóa.
Bài kiểm tra test_smoke.py cũng khởi động máy chủ qua file này.
"""
import json
import os
import queue
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

APP = Path(__file__).resolve().parents[1] / "server" / "app.py"
REAL = "sogiaodich"      # sổ thật và bản sao lưu thật đều nằm trong thư mục tên SoGiaoDich
READY = 60               # giây chờ máy chủ khởi động
local = urllib.request.build_opener(urllib.request.ProxyHandler({}))      # hỏi thẳng máy này, không qua proxy


class Unsafe(RuntimeError):
    """Máy chủ sẽ mở sổ hoặc sao lưu ở ngoài thư mục tạm."""


def check(path, inside=None):
    """Chỉ cho qua đường dẫn nằm trong thư mục tạm của máy. Xét tên trước, để không chạm vào ổ đĩa ở chỗ của sổ thật."""
    p = Path(os.path.abspath(path))
    if REAL not in map(str.lower, p.parts):
        p = p.resolve()
        if Path(inside or tempfile.gettempdir()).resolve() in p.parents and REAL not in map(str.lower, p.parts):
            return
    raise Unsafe(f"Không chạy, vì đây không phải thư mục thử: {path}")


def guard(env):
    """Gọi trước khi khởi động. Thiếu một trong hai biến là máy chủ mở sổ thật hoặc sao lưu vào OneDrive."""
    for name in ("SO_GIAO_DICH_DATA", "SO_GIAO_DICH_SAO_LUU"):
        if not env.get(name):
            raise Unsafe(f"Không chạy, vì thiếu {name}.")
        check(env[name])


def environment(root, proxy=None):
    """Thư mục người dùng cũng là thư mục giả, nên dù máy chủ có quên hai biến kia thì vẫn không thấy sổ thật."""
    drop = ("SO_GIAO_DICH", "ONEDRIVE") + (("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY") if proxy else ())
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(drop)}
    env.update(SO_GIAO_DICH_DATA=str(root / "du-lieu"), SO_GIAO_DICH_SAO_LUU=str(root / "sao-luu"), USERPROFILE=str(root / "nha"), HOME=str(root / "nha"))
    if proxy:
        env.update(http_proxy=proxy, https_proxy=proxy)
    return env


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def ask(url, body=None):
    """(mã HTTP, kiểu nội dung, nội dung). Có body thì gửi POST."""
    r = urllib.request.Request(url, None if body is None else json.dumps(body).encode(), {"X-App": "so-giao-dich"})
    try:
        with local.open(r, timeout=60) as a:
            return a.status, a.headers["Content-Type"], a.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers["Content-Type"], e.read()


@contextmanager
def running(proxy=None, echo=False):
    """Máy chủ chạy trong khối with, ra khỏi khối thì dừng và xóa dữ liệu thử.

    proxy: mọi đường ra internet đi qua đó. echo: in ra màn hình những gì máy chủ in, kể cả lỗi.
    """
    with tempfile.TemporaryDirectory(prefix="so-thu-", ignore_cleanup_errors=True) as tmp:
        root = Path(tmp).resolve()
        for d in ("du-lieu", "sao-luu", "nha"):
            (root / d).mkdir()
        env = environment(root, proxy)
        guard(env)
        # --desktop: máy chủ tự thoát khi stdin đóng, nên bài kiểm tra có chết giữa chừng cũng không để lại máy chủ chạy ngầm
        cmd = [sys.executable, "-X", "utf8", "-u", str(APP), "--no-browser", "--desktop", "--port", str(free_port())]
        p = subprocess.Popen(cmd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
        log, lines = [], queue.Queue()

        def read():
            with p.stdout:
                for line in p.stdout:
                    log.append(line)
                    lines.put(line)
                    if echo:
                        print(line, end="", flush=True)
            lines.put(None)
        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        try:
            url = wait_for(r"Sổ giao dịch: (http://127\.0\.0\.1:\d+)/", lines, log)
            check(wait_for(r"Dữ liệu: (.+)", lines, log), root / "du-lieu")
            check(json.loads(ask(f"{url}/api/vault?market=vn")[2])["folder"], root)
            yield SimpleNamespace(url=url, log=log, process=p)
        except Unsafe:
            p.kill()
            raise
        finally:
            p.stdin.close()
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
            reader.join(5)


def wait_for(pattern, lines, log):
    """Đợi máy chủ in ra một dòng đúng mẫu."""
    end = time.time() + READY
    while time.time() < end:
        try:
            line = lines.get(timeout=1)
        except queue.Empty:
            continue
        if line is None:
            break
        m = re.match(pattern, line)
        if m:
            return m[1].strip()
    raise RuntimeError("Máy chủ không khởi động được:\n" + "".join(log[-20:]))


def main():
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    with running(echo=True) as s:
        print("Đây là dữ liệu thử. Bấm Ctrl+C để dừng và xóa.", flush=True)
        try:
            while s.process.poll() is None:
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
