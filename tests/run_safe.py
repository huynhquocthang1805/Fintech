"""Chạy T - Trading trên dữ liệu thử, không bao giờ mở sổ thật.

    python tests/run_safe.py          bản trên máy cá nhân
    python tests/run_safe.py --web    bản web, có sẵn một quản trị viên, hai người dùng và một người đang chờ duyệt

Sổ, bản sao lưu và cả thư mục người dùng đều nằm trong một thư mục tạm mới, dừng lại là xóa.
Các bài kiểm tra test_smoke.py và test_serve.py cũng khởi động máy chủ qua file này.
"""
import json
import os
import queue
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager, nullcontext
from pathlib import Path
from types import SimpleNamespace

APP = Path(__file__).resolve().parents[1] / "server" / "app.py"
TOOL = APP.with_name("quan_tri.py")
REAL = "sogiaodich"      # sổ thật và bản sao lưu thật đều nằm trong thư mục tên SoGiaoDich
READY = 60               # giây chờ máy chủ khởi động
WORDS = "bien song nui rung may gio nang mua hoa la cay da cat thuyen lua ngo khoai tre tram sen cau tra ca phe muoi duong banh bep den nen sach but ban ghe cua nha vuon ao ho".split()      # ghép mật khẩu cho tài khoản mẫu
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
    env.setdefault("OPENBLAS_NUM_THREADS", "1")      # numpy giữ sẵn hơn 30 MB cho mỗi luồng tính toán, máy 20 luồng thì bản thử nào cũng chiếm hơn 600 MB
    if proxy:
        env.update(http_proxy=proxy, https_proxy=proxy)
    return env


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def ask(url, body=None, cookie=None):
    """(mã HTTP, kiểu nội dung, nội dung). Có body thì gửi POST."""
    r = urllib.request.Request(url, None if body is None else json.dumps(body).encode(), {"X-App": "so-giao-dich", **({"Cookie": cookie} if cookie else {})})
    try:
        with local.open(r, timeout=60) as a:
            return a.status, a.headers["Content-Type"], a.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers["Content-Type"], e.read()


@contextmanager
def folders():
    """Thư mục tạm mới cho một lần chạy, xong thì xóa."""
    with tempfile.TemporaryDirectory(prefix="so-thu-", ignore_cleanup_errors=True) as tmp:
        root = Path(tmp).resolve()
        for d in ("du-lieu", "sao-luu", "nha"):
            (root / d).mkdir()
        yield root


@contextmanager
def running(proxy=None, echo=False, web=False, root=None):
    """Máy chủ chạy trong khối with, ra khỏi khối thì dừng và xóa dữ liệu thử.

    proxy: mọi đường ra internet đi qua đó. echo: in ra màn hình những gì máy chủ in, kể cả lỗi. web: bản nhiều người.
    root: thư mục lấy từ folders(), để tắt mở máy chủ nhiều lần trên cùng dữ liệu.
    """
    with nullcontext(root) if root else folders() as root:
        env, port = environment(root, proxy), str(free_port())
        if web:
            secret = root / "bi-mat.txt"
            if not secret.exists():
                secret.write_text(secrets.token_urlsafe(48), encoding="ascii")
            env.update(SO_GIAO_DICH_BI_MAT_FILE=str(secret), SO_GIAO_DICH_TEN_MIEN="127.0.0.1,localhost", SO_GIAO_DICH_DIA_CHI=f"127.0.0.1:{port}")
        guard(env)
        # --desktop: máy chủ tự thoát khi stdin đóng, nên bài kiểm tra có chết giữa chừng cũng không để lại máy chủ chạy ngầm
        cmd = [sys.executable, "-X", "utf8", "-u", str(APP), "--desktop", *(["--server"] if web else ["--no-browser", "--port", port])]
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
            url = wait_for(r"T - Trading(?: bản web)?: (http://127\.0\.0\.1:\d+)/", lines, log)
            if web:
                if not (root / "du-lieu" / "tai-khoan.db").is_file():
                    raise Unsafe("Không chạy, vì máy chủ mở tài khoản ở chỗ khác.")
            else:
                check(wait_for(r"Dữ liệu: (.+)", lines, log), root / "du-lieu")
                check(json.loads(ask(f"{url}/api/vault?market=vn")[2])["folder"], root)
            yield SimpleNamespace(url=url, log=log, process=p, env=env, root=root)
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


def tool(env, *args, say=""):
    """Chạy server/quan_tri.py với cài đặt của máy chủ thử. say: những gì gõ vào. Trả về (mã thoát, chữ in ra)."""
    guard(env)
    p = subprocess.run([sys.executable, "-X", "utf8", str(TOOL), *args], env=env, input=say, capture_output=True, encoding="utf-8", timeout=120)
    return p.returncode, p.stdout + p.stderr


def enter(url, email, password):
    """Đăng nhập, trả về cookie."""
    r = urllib.request.Request(f"{url}/api/me/enter", json.dumps({"email": email, "password": password}).encode(), {"X-App": "so-giao-dich"})
    with local.open(r, timeout=60) as a:
        return a.headers["Set-Cookie"].split(";")[0]


def fill(s, names=("An", "Bình"), waiting=("Chi",)):
    """Tài khoản mẫu cho bản web: một quản trị viên, vài người dùng có sổ mẫu, vài người chờ duyệt. Trả về [(vai trò, email, mật khẩu)]."""
    word = lambda: "-".join(secrets.choice(WORDS) for _ in range(4))
    mail = lambda i, name: f"nguoi{i}@vidu.vn"
    out = [("quản trị viên", "quantri@vidu.vn", word())]
    code, text = tool(s.env, "tao-quan-tri", say=f"{out[0][1]}\nQuản trị viên\n{out[0][2]}\n{out[0][2]}\n")
    if code:
        raise RuntimeError(text)
    boss = enter(s.url, *out[0][1:])
    for i, name in enumerate((*names, *waiting), 1):
        row = ("người dùng" if i <= len(names) else "đang chờ duyệt", mail(i, name), word())
        ask(f"{s.url}/api/me/join", {"email": row[1], "name": name, "password": row[2]})
        out.append(row)
    for p in json.loads(ask(f"{s.url}/api/admin/people", cookie=boss)[2])["rows"]:
        if p["state"] == "wait" and p["name"] in names:
            ask(f"{s.url}/api/admin/approve", {"id": p["id"]}, boss)
    for role, *who in out:
        if role == "người dùng":
            cookie = enter(s.url, *who)
            for m in ("vn", "crypto"):
                ask(f"{s.url}/api/demo?market={m}", {}, cookie)
    return out


def main():
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8")
    web = "--web" in sys.argv[1:]
    with running(echo=True, web=web) as s:
        if web:
            print("Đang tạo tài khoản mẫu và lấy giá cho sổ mẫu, chờ khoảng nửa phút.", flush=True)
            for role, email, password in fill(s):
                print(f"  {role:16} {email:18} {password}", flush=True)
            print(f"Mở {s.url}/ bằng hai cửa sổ trình duyệt khác nhau, ví dụ một cửa sổ thường và một cửa sổ ẩn danh.", flush=True)
        print("Đây là dữ liệu thử. Bấm Ctrl+C để dừng và xóa.", flush=True)
        try:
            while s.process.poll() is None:
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
