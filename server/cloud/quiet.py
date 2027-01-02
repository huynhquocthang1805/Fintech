"""Nhật ký của bản web: lỗi gì, ở dòng nào, mấy lần. Không bao giờ in nội dung lỗi, vì trong đó có thể có lệnh, số tiền hay khóa của người dùng."""
from __future__ import annotations

import sys
import threading
import traceback
from collections import OrderedDict
from pathlib import Path

from core.db import stamp

ROWS, LOCK = OrderedDict(), threading.Lock()      # {(loại lỗi, chỗ): [số lần, lần đầu, lần cuối, lần in gần nhất]}


def where(tb, deep=3):
    """Vài khung trong cùng, trong trước: service.py:120 signal < app.py:300 api."""
    return " < ".join(f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in traceback.extract_tb(tb)[::-1][:deep])


def note(kind, tb):
    key, now = (getattr(kind, "__name__", str(kind)), where(tb)), stamp()
    with LOCK:
        row = ROWS.setdefault(key, [0, now, now, ""])
        row[0], row[2] = row[0] + 1, now
        ROWS.move_to_end(key)
        while len(ROWS) > 60:
            ROWS.popitem(last=False)
        say, row[3] = row[3] != now[:16], now[:16]      # cùng một lỗi thì mỗi phút in một dòng
    if say:
        print(f"{now} lỗi {key[0]} ở {key[1] or '?'}" + (f", đã {row[0]} lần" if row[0] > 1 else ""), file=sys.stderr, flush=True)


def rows():
    """Các lỗi gần đây cho trang quản trị, mới trước."""
    with LOCK:
        return [{"kind": k, "where": w, "n": n, "first": a, "last": b} for (k, w), (n, a, b, _) in reversed(ROWS.items())]


def _print_exc(limit=None, file=None, chain=True):
    kind, _, tb = sys.exc_info()
    if kind:
        note(kind, tb)


def begin():
    """Thay mọi chỗ in lỗi của Python trong tiến trình này."""
    traceback.print_exc = _print_exc
    threading.excepthook = lambda a: note(a.exc_type, a.exc_traceback)
    sys.excepthook = lambda kind, e, tb: note(kind, tb)
    sys.unraisablehook = lambda a: note(a.exc_type, a.exc_traceback)
