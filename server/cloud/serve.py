"""Chạy bản web: python server/app.py --server. Cài đặt lấy từ biến môi trường, xem conf.py và docs/trien-khai.md."""
from __future__ import annotations

import os
import shutil
import signal
import sys
import tempfile
import threading
import time

from core import llm, sheet
from core.fmt import APP

from . import accounts as acc
from . import conf, gate, net, quiet
from .house import House
from .jobs import Jobs
from .keep import Keep
from .sealed import Safe

FILES = 20_000          # lệnh trong một file nhập vào
TEMP = "dang-chep"      # nằm trong thư mục sao lưu
OPEN = 12_000_000       # file Excel sau khi giải nén. File 12 MB ác ý cần tới 270 MB bộ nhớ để đọc


def only(folder):
    """Mỗi thư mục sổ chỉ một máy chủ được mở, nếu không thì cảnh báo và lệnh chờ chạy hai lần. Giữ file trả về tới khi thoát."""
    f = open(folder / "dang-chay.lock", "a+b")
    try:
        if sys.platform == "win32":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        raise conf.Wrong(f"Đang có một máy chủ khác dùng {folder}. Dừng nó trước đã.")
    return f


def prepare(c):
    """Tạo thư mục, chỉ tài khoản chạy máy chủ đọc được. Máy chủ thuê thường để giờ UTC, còn ngày trong sổ là ngày ở Việt Nam."""
    os.umask(0o077)
    if hasattr(time, "tzset"):
        os.environ["TZ"] = "<+07>-7"
        time.tzset()
    for to in (c.data, c.saves):
        try:
            to.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            raise conf.Wrong(f"Không tạo được thư mục {to}: {e.strerror}.")
        if not os.access(to, os.W_OK):
            raise conf.Wrong(f"Không ghi được vào thư mục {to}.")
    tempfile.tempdir = str(c.saves / TEMP)      # bản sao đang chép dở là cả một cuốn sổ, không để ở thư mục tạm chung của máy
    os.makedirs(tempfile.tempdir, exist_ok=True)


def limits():
    """Chỉnh Python và hệ điều hành cho hợp với nhiều người dùng cùng lúc."""
    sys.setswitchinterval(.001)      # mặc định một luồng được tính liền 5 ms. Lúc đông thì mỗi câu đọc sổ phải đợi vài lượt như vậy, và những người khác xếp hàng sau nó
    try:      # mỗi sổ đang mở giữ ba file, mỗi kết nối một file
        import resource
        most = resource.getrlimit(resource.RLIMIT_NOFILE)[1]
        resource.setrlimit(resource.RLIMIT_NOFILE, (most if 0 < most < 65_536 else 65_536, most))
    except (ImportError, ValueError, OSError):
        pass


def build(c, market=None, cost=acc.COST):
    """Ghép mọi phần lại, chưa mở cổng và chưa chạy việc nền."""
    llm.outside, sheet.MOST, sheet.UNPACKED = net.open, FILES, OPEN
    safe = Safe(c.secrets)
    accounts = acc.Accounts(c.data / "tai-khoan.db", safe, cost=cost)
    house = House(c, accounts, safe, market)
    site = gate.Site(c, accounts, house, Keep(house, accounts, c.saves))
    site.jobs = Jobs(site)
    return site


def finish(site, server, wait=8):
    """Dừng êm: thôi nhận người mới, cắt các trang đang nhận giá, chờ việc đang làm xong rồi mới đóng file."""
    end = time.monotonic() + wait
    site.jobs.stop.set()
    server.server_close()
    site.cut(lambda s: True)
    while site.turns.count("task") and time.monotonic() < end:
        time.sleep(.05)
    site.house.close(max(1, end - time.monotonic()))
    with site.accounts.lock:
        site.accounts.con.close()


def main():
    quiet.begin()
    try:
        c = conf.read()
        prepare(c)
        lock = only(c.data)      # noqa: F841, giữ file mở là giữ khóa
        shutil.rmtree(c.saves / TEMP)      # lần trước tắt ngang thì còn sót lại
        prepare(c)
        limits()
        site = build(c)
        server = gate.Server((c.address, c.port), site)
    except conf.Wrong as e:
        sys.exit(f"{APP} bản web chưa chạy được. {e}")
    except OSError as e:
        sys.exit(f"{APP} bản web chưa chạy được. Không mở được cổng {c.port}: {e.strerror}.")
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, lambda *_: threading.Thread(target=server.shutdown, daemon=True).start())
    site.jobs.start()
    if not site.accounts.one("SELECT 1 FROM person WHERE role='admin' AND state='on'"):
        print("Chưa có quản trị viên nào. Tạo người đầu tiên bằng lệnh: python server/quan_tri.py tao-quan-tri", flush=True)
    print(f"{APP} bản web: {'http' if c.plain else 'https'}://{sorted(c.hosts)[0]}{f':{server.server_port}' if c.plain else ''}/", flush=True)
    server.serve_forever()
    finish(site, server)
    print("Đã dừng.", flush=True)
    os._exit(0)      # các vòng nền còn chạy, không chờ chúng
