"""Việc quản trị làm ngay trên máy chủ của bản web. Cần đúng các biến môi trường mà máy chủ đang dùng, xem docs/trien-khai.md.

python server/quan_tri.py tao-bi-mat                  in một khóa bí mật mới
python server/quan_tri.py tao-quan-tri                tạo quản trị viên đầu tiên
python server/quan_tri.py cap-quyen <email>           cho một tài khoản đang có làm quản trị viên
python server/quan_tri.py ma-dat-lai <email>          tạo mã đặt lại mật khẩu
python server/quan_tri.py kiem-tra                    xem cài đặt, sổ và bản sao lưu có ổn không
python server/quan_tri.py sao-luu                     sao lưu ngay, máy chủ vẫn chạy bình thường
python server/quan_tri.py ban-sao [email]             liệt kê bản sao lưu
python server/quan_tri.py khoi-phuc <email> <ngày>    đưa sổ của một người về một bản sao, máy chủ phải đang dừng
python server/quan_tri.py khoi-phuc-het <ngày>        dựng lại cả máy chủ từ bản sao, máy chủ phải đang dừng
"""
from __future__ import annotations

import argparse
import getpass
import secrets
import shutil
import sqlite3
import sys
import threading
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cloud import conf, keep, serve
from cloud.accounts import Accounts, Refused, mail
from cloud.house import ERASED, PID
from cloud.sealed import Safe
from core.fmt import day
from core.market import now_vn

STATES = {"wait": "chờ duyệt", "on": "đang dùng", "off": "bị khóa"}


class Files:
    """Các file trên ổ đĩa, đưa cho Keep thay cho House: chỉ mở để đọc nên máy chủ đang chạy cũng không sao."""

    def __init__(self, c):
        self.data = c.data
        self.hub = SimpleNamespace(db=self.read(c.data / "chung" / "du-lieu.db"))

    def folder(self, pid):
        if not PID.fullmatch(pid):
            raise ValueError("mã tài khoản")
        return self.data / "nguoi" / pid

    @staticmethod
    def read(path):
        if not path.exists():
            return None
        return SimpleNamespace(con=sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, check_same_thread=False), lock=threading.RLock(), path=path)

    @contextmanager
    def use(self, pid):
        db = self.read(self.folder(pid) / "du-lieu.db")
        if not db:
            raise Missing()
        try:
            yield SimpleNamespace(db=db)
        finally:
            db.con.close()


class Missing(Exception):
    """Tài khoản chưa vào lần nào nên chưa có sổ."""


def typed(prompt, hidden=False):
    """Hỏi trên màn hình. Mật khẩu không bao giờ nhận từ dòng lệnh, vì lịch sử lệnh giữ lại nó."""
    if hidden and sys.stdin.isatty():
        return getpass.getpass(prompt)
    print(prompt, end="", flush=True)
    line = sys.stdin.readline()
    if not line:
        raise Refused("Chưa nhập đủ.")
    return line.rstrip("\r\n")


def person(a, email):
    p = a.one("SELECT * FROM person WHERE email=?", mail(email) or "?")
    if not p:
        raise Refused("Không có tài khoản nào dùng email này.")
    return p


def aside(path, stamp):
    """Dời một file hoặc thư mục đang có sang tên khác chứ không xóa."""
    if path.exists():
        path.rename(path.with_name(f"{path.name}.cu-{stamp}"))


def put_back(c, pid, name, stamp):
    """Đặt một bản sao vào chỗ sổ của một người. Sổ đang có được dời sang bên cạnh."""
    raw = keep.unpack(keep.files(c.saves / "nguoi" / pid)[name].read_bytes())
    n, folder = keep.sound(raw), c.data / "nguoi" / pid
    folder.mkdir(parents=True, exist_ok=True)
    for tail in ("", "-wal", "-shm"):
        aside(folder / f"du-lieu.db{tail}", stamp)
    (folder / "du-lieu.db").write_bytes(raw)
    return n


# ---------- từng lệnh ----------

def make_secret(c, a, o):
    print(secrets.token_urlsafe(48))


def make_admin(c, a, o):
    email, name, word = typed("Email: "), typed("Tên: "), typed("Mật khẩu, ít nhất 10 ký tự: ", True)
    if typed("Nhập lại mật khẩu: ", True) != word:
        raise Refused("Hai lần nhập mật khẩu không giống nhau.")
    a.make_admin(email, name, word)
    print("Đã tạo quản trị viên. Mở trang web và đăng nhập bằng email này.")


def raise_up(c, a, o):
    a.raise_up(o.email)
    print("Tài khoản này đã là quản trị viên.")


def reset_code(c, a, o):
    print(f"Mã đặt lại mật khẩu, dùng một lần trong 24 giờ: {a.code('server', person(a, o.email)['id'])['code']}")


def check(c, a, o):
    """Trả về 1 nếu có chỗ hỏng, để máy khác hẹn giờ gọi được."""
    bad, who = [], a.all("SELECT id, state, role FROM person")
    print(f"Cài đặt: đúng. Tên miền {', '.join(sorted(c.hosts))}, {len(c.secrets)} khóa bí mật, {'thử trên máy này' if c.plain else 'chạy sau máy giữ HTTPS'}.")
    print(f"Ổ đĩa: còn trống {shutil.disk_usage(c.data).free / 1e9:.1f} GB.")
    print("Tài khoản: " + (", ".join(f"{sum(p['state'] == k for p in who)} {v}" for k, v in STATES.items())) + f", {sum(p['role'] == 'admin' and p['state'] == 'on' for p in who)} quản trị viên.")
    files, n = Files(c), 0
    for p in who:
        try:
            with files.use(p["id"]) as x:
                if x.db.con.execute("PRAGMA quick_check(1)").fetchone()[0] != "ok":
                    raise sqlite3.DatabaseError
                n += 1
        except Missing:
            pass
        except sqlite3.DatabaseError:
            bad.append(f"sổ {p['id']} bị hỏng")
    print(f"Sổ: {n} sổ đọc được.")
    last = next(iter(keep.files(c.saves / "tai-khoan")), None)
    if not last:
        bad.append("chưa có bản sao lưu nào")
    elif last < now_vn().date().isoformat() and now_vn().hour >= 3:
        bad.append(f"bản sao lưu mới nhất là ngày {day(last)}, hôm nay chưa có")
    good = 0
    for folder in [c.saves / "tai-khoan", c.saves / "chung", *(c.saves / "nguoi" / p["id"] for p in who)]:
        for name, path in list(keep.files(folder).items())[:1]:
            try:
                keep.sound(keep.unpack(path.read_bytes()))
                good += 1
            except (ValueError, OSError):
                bad.append(f"bản sao {folder.name}/{name} bị hỏng")
    print(f"Sao lưu: {good} bản mới nhất mở được" + (f", lần gần nhất ngày {day(last)}." if last else "."))
    for x in bad:
        print("CẦN XEM: " + x)
    return int(bool(bad))


def backup(c, a, o):
    k = keep.Keep(Files(c), a, c.saves)
    k.all(skip=Missing)
    print(f"Đã sao lưu {k.count} sổ." + (f" {k.error}." if k.error else ""))
    return int(bool(k.error))


def backups(c, a, o):
    folder = c.saves / "nguoi" / person(a, o.email)["id"] if o.email else c.saves / "tai-khoan"
    for name, path in keep.files(folder).items():
        print(f"{name}  {path.stat().st_size / 1e6:.2f} MB")


def restore_one(c, a, o):
    p, lock = person(a, o.email), serve.only(c.data)
    try:
        if o.ngay not in keep.files(c.saves / "nguoi" / p["id"]):
            raise Refused("Không có bản sao này. Xem các bản đang có bằng lệnh ban-sao.")
        n = put_back(c, p["id"], o.ngay, f"{now_vn():%Y%m%d-%H%M%S}")
        a.told("restore", "server", p["id"], o.ngay)
        print(f"Đã khôi phục {n} lệnh. Sổ cũ nằm trong {c.data / 'nguoi' / p['id']}, tên có đuôi .cu, xem xong thì xóa đi. Người dùng cần nhập lại khóa AI.")
    finally:
        lock.close()


def restore_all(c, a, o):
    """Không cần file tài khoản đang có, vì lệnh này dùng cả khi ổ đĩa vừa hỏng."""
    lock, stamp = serve.only(c.data), f"{now_vn():%Y%m%d-%H%M%S}"
    try:
        if o.ngay not in keep.files(c.saves / "tai-khoan"):
            raise Refused("Không có bản sao của ngày này. Xem các bản đang có bằng lệnh ban-sao.")
        if not o.dong_y and typed(f"Mọi sổ sẽ trở về ngày {day(o.ngay)}, mọi người phải đăng nhập lại. Gõ DONG Y để làm: ").strip().upper() != "DONG Y":
            raise Refused("Chưa làm gì cả.")
        raw = keep.unpack(keep.files(c.saves / "tai-khoan")[o.ngay].read_bytes())
        keep.sound(raw)
        for name in ("tai-khoan.db", "tai-khoan.db-wal", "tai-khoan.db-shm", "nguoi", "chung"):
            aside(c.data / name, stamp)
        (c.data / "tai-khoan.db").write_bytes(raw)
        b = Accounts(c.data / "tai-khoan.db", Safe(c.secrets))
        try:
            gone = set((c.saves / ERASED).read_text(encoding="ascii").split()) if (c.saves / ERASED).exists() else set()
            with b.write():
                for t in ("session", "code"):
                    b.con.execute(f"DELETE FROM {t}")
                for pid in gone:      # người đã xóa tài khoản sau ngày của bản sao thì vẫn là đã xóa
                    b.con.execute("DELETE FROM person WHERE id=?", (pid,))
                b.note("restore-all", by="server", note=o.ngay)
            none = 0
            for p in b.all("SELECT id FROM person"):
                name = next((k for k in keep.files(c.saves / "nguoi" / p["id"]) if keep.DAY.fullmatch(k) and k <= o.ngay), None)
                if name:
                    put_back(c, p["id"], name, stamp)
                else:
                    none += 1
            shared = next((f for k, f in keep.files(c.saves / "chung").items() if k <= o.ngay), None)
            (c.data / "chung").mkdir(exist_ok=True)
            if shared:
                (c.data / "chung" / "du-lieu.db").write_bytes(keep.unpack(shared.read_bytes()))
            n = b.one("SELECT COUNT(*) AS n FROM person")["n"]
            print(f"Đã khôi phục {n} tài khoản, {n - none} sổ. Dữ liệu trước đó vẫn còn trong {c.data}, tên có đuôi .cu, xem xong thì xóa đi.")
        finally:
            b.con.close()
    finally:
        lock.close()


COMMANDS = {
    "tao-bi-mat": (make_secret, "in một khóa bí mật mới"), "tao-quan-tri": (make_admin, "tạo quản trị viên"), "cap-quyen": (raise_up, "cho một tài khoản đang có làm quản trị viên", "email"),
    "ma-dat-lai": (reset_code, "tạo mã đặt lại mật khẩu", "email"), "kiem-tra": (check, "xem mọi thứ có ổn không"), "sao-luu": (backup, "sao lưu ngay"), "ban-sao": (backups, "liệt kê bản sao lưu", "email?"),
    "khoi-phuc": (restore_one, "đưa sổ của một người về một bản sao", "email", "ngay"), "khoi-phuc-het": (restore_all, "dựng lại cả máy chủ từ bản sao", "ngay", "--dong-y")}


def main(argv=None):
    for s in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Quản trị bản web trên máy chủ.")
    sub = ap.add_subparsers(dest="lenh", required=True, metavar="lệnh")
    for name, (_, text, *args) in COMMANDS.items():
        p = sub.add_parser(name, help=text, description=text)
        for x in args:
            p.add_argument(x.rstrip("?"), **({"action": "store_true", "help": "không hỏi lại"} if x.startswith("--") else {"nargs": "?"} if x.endswith("?") else {}))
    o = ap.parse_args(argv)
    a = None
    try:
        if o.lenh == "tao-bi-mat":
            return make_secret(None, None, o)
        c = conf.read()
        serve.prepare(c)
        if o.lenh != "khoi-phuc-het":
            a = Accounts(c.data / "tai-khoan.db", Safe(c.secrets))
        return COMMANDS[o.lenh][0](c, a, o)
    except (conf.Wrong, Refused, ValueError) as e:
        print(e, file=sys.stderr)
        return 1
    finally:
        if a:
            a.con.close()


if __name__ == "__main__":
    sys.exit(main())
