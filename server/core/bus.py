"""Nơi mọi phần báo chuyện vừa xảy ra: khớp lệnh, chạm giá, tin mới. Trang đang mở, cửa sổ Windows và điện thoại cùng nghe từ đây."""
from __future__ import annotations

import threading
import traceback
from collections import deque

from .db import stamp
from .fmt import APP


class Bus:
    def __init__(self, db):
        self.db, self.n, self.rows, self.ears, self.guard = db, 0, deque(maxlen=60), [], threading.Lock()
        self.said = None      # những chuyện đã báo: đọc từ sổ một lần rồi nhớ, vì giá còn nằm dưới dừng lỗ thì nhịp giá nào cũng hỏi lại

    def say(self, text, to="", level=1, key=None, kind="note", title=APP):
        """level 1: hiện trong phần mềm. 2: báo thêm ra Windows và điện thoại. 3: như 2 nhưng gấp.

        Có key thì mỗi chuyện chỉ báo một lần, kể cả sau khi tắt mở lại phần mềm.
        """
        with self.guard:
            if key:
                if self.said is None:
                    self.said = self.db.get("said") or {}
                if key in self.said:
                    return False
                said = dict(sorted({**self.said, key: stamp()[:10]}.items(), key=lambda x: x[1])[-500:])
                self.db.put("said", said)      # ghi được vào sổ rồi mới coi là đã báo
                self.said = said
            self.n += 1
            row = {"id": self.n, "at": stamp(), "text": text, "to": to, "level": level, "kind": kind, "title": title}
            self.rows.append(row)
        for f in list(self.ears):
            try:
                f(row)
            except Exception:
                traceback.print_exc()
        return True
