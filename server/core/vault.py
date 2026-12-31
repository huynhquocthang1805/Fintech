"""Sao lưu sổ mỗi ngày vào OneDrive (không có thì Documents) và khôi phục từ một bản sao."""
from __future__ import annotations

import os
import re
import sqlite3
import tempfile
from pathlib import Path

from . import sheet
from .fmt import APP
from .market import now_vn

NAME = re.compile(r"^so-giao-dich-(\d{4}-\d\d-\d\d)\.db$")
DAYS = 30        # giữ từng ngày trong chừng này bản, cũ hơn thì mỗi tháng một bản
PRIVATE = ("ai.key.%", "phones", "push", "said")      # khóa AI, điện thoại đã ghép và kênh báo không đi theo bản sao


def copy(db):
    """Bản sao toàn bộ dữ liệu, chép an toàn cả khi phần mềm đang chạy."""
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "ban-sao.db"
        out = sqlite3.connect(str(f))
        with db.lock:
            db.con.backup(out)
        out.execute("DELETE FROM cache")
        for k in PRIVATE:
            out.execute("DELETE FROM setting WHERE key LIKE ?", (k,))
        out.commit()
        out.execute("VACUUM")
        out.close()
        return f.read_bytes()


def folder(db):
    """Nơi cất bản sao: chỗ người dùng chọn, OneDrive, hoặc Documents."""
    own = os.environ.get("SO_GIAO_DICH_SAO_LUU") or (db.get("vault") or {}).get("folder")
    if own:
        return Path(own)
    for k in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        if os.environ.get(k) and Path(os.environ[k]).is_dir():
            return Path(os.environ[k]) / "SoGiaoDich"
    home = Path.home()
    return (home / "OneDrive" if (home / "OneDrive").is_dir() else home / "Documents" if (home / "Documents").is_dir() else home) / "SoGiaoDich"


def files(db):
    """[(ngày, đường dẫn)] mới trước."""
    try:
        return sorted(((m[1], p) for p in folder(db).iterdir() for m in [NAME.match(p.name)] if m), reverse=True)
    except OSError:
        return []


def save(db, books):
    """Cất bản sao của hôm nay cùng file Excel lịch sử giao dịch. books: [(tên file, danh sách lệnh)]."""
    to, day = folder(db), now_vn().date().isoformat()
    to.mkdir(parents=True, exist_ok=True)
    f, tmp = to / f"so-giao-dich-{day}.db", to / "dang-chep.tmp"
    tmp.write_bytes(copy(db))
    os.replace(tmp, f)
    for name, txs in books:
        if txs:
            tmp.write_bytes(sheet.write(txs))
            try:
                os.replace(tmp, to / name)
            except OSError:      # đang mở trong Excel thì để lần sau
                tmp.unlink(missing_ok=True)
    seen = set()
    for n, (d, p) in enumerate(files(db)):
        month = d[:7]
        if n >= DAYS and month in seen:
            try:
                p.unlink()
            except OSError:
                pass
        seen.add(month)
    db.put("vault", {**(db.get("vault") or {}), "last": now_vn().isoformat()[:16], "path": str(f), "error": None})
    return str(f)


def before(db):
    """Cất sổ đang có trước khi bị thay bằng bản khác. Giữ ba bản gần nhất."""
    name = f"truoc-khoi-phuc-{now_vn():%Y-%m-%d-%H%M%S}.db"
    for to in (folder(db), Path(db.path).parent):
        try:
            to.mkdir(parents=True, exist_ok=True)
            (to / name).write_bytes(copy(db))
            for p in sorted(to.glob("truoc-khoi-phuc-*.db"))[:-3]:
                p.unlink()
            return str(to / name)
        except OSError:
            continue
    raise ValueError("Chưa cất được bản của sổ hiện tại nên chưa khôi phục. Kiểm tra ổ đĩa còn chỗ trống.")


def about(db):
    v = db.get("vault") or {}
    return {"on": v.get("on", True), "last": v.get("last"), "error": v.get("error"), "folder": str(folder(db)), "count": len(files(db))}


def restore(db, raw):
    """Thay dữ liệu đang có bằng một bản sao, sau khi đã cất bản hiện tại. Khóa AI, điện thoại đã ghép và giá đã lưu trên máy này được giữ nguyên."""
    if not raw.startswith(b"SQLite format 3\0"):
        raise ValueError(f"File này không phải bản sao lưu của {APP}.")
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "vao.db"
        f.write_bytes(raw)
        src = sqlite3.connect(str(f))
        try:
            have = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {"tx", "plan", "setting", "watch"} <= have:
                raise ValueError(f"File này không phải bản sao lưu của {APP}.")
            count = src.execute("SELECT COUNT(*) FROM tx").fetchone()[0]
            before(db)
            with db.lock:
                mine = {r[0] for r in db.con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                db.con.execute("BEGIN IMMEDIATE")
                try:
                    for t in sorted((mine & have) - {"cache", "sqlite_sequence"}):
                        cols = [r[1] for r in db.con.execute(f"PRAGMA table_info({t})")]
                        cols = [c for c in cols if c in {r[1] for r in src.execute(f"PRAGMA table_info({t})")}]
                        if t == "setting":
                            db.con.execute("DELETE FROM setting WHERE NOT (" + " OR ".join(["key LIKE ?"] * len(PRIVATE)) + ")", PRIVATE)
                        else:
                            db.con.execute(f"DELETE FROM {t}")
                        db.con.executemany(f"INSERT OR IGNORE INTO {t}({','.join(cols)}) VALUES({','.join('?' * len(cols))})", src.execute(f"SELECT {','.join(cols)} FROM {t}"))
                    for t in ({"log", "orders"} & mine) - have:      # bản sao từ phiên bản cũ chưa có nhật ký thì dựng lại sau
                        db.con.execute(f"DELETE FROM {t}")
                    db.con.execute("COMMIT")
                except Exception:
                    db.con.execute("ROLLBACK")
                    raise
        except sqlite3.DatabaseError:
            raise ValueError("Bản sao lưu này bị hỏng, không đọc được.")
        finally:
            src.close()
    return count
