"""Việc nền của bản web. Giá, canh giá và tin tức chạy một vòng cho mọi người như trên máy cá nhân, phần còn lại chia ở đây:

people    việc hằng ngày của từng người, mỗi người một lượt riêng, nên ai dùng AI chậm cũng không làm người khác phải chờ
common    bot đấu và phòng họp
chores    sao lưu, xóa nốt sổ của tài khoản đã xóa, bỏ phiên hết hạn, dọn kho dùng chung, tải lịch sử giá cho phần Thử chiến lược
"""
from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor

from core import tidy
from core.market import NotFound, Offline, now_vn

from . import net, quiet
from .house import Gone

WRITE = 300         # số giây tối đa cho việc hằng ngày của một người
OLD = 3600          # trang nhận giá trực tiếp quá một giờ thì cắt cho nối lại, để phiên hết hạn không sống mãi


class Jobs:
    def __init__(self, site):
        self.site, self.house, self.hub = site, site.house, site.house.hub
        self.pool, self.going, self.stop = ThreadPoolExecutor(12), set(), threading.Event()
        self.beat, self.day, self.rest, self.past = 0.0, None, 0.0, 0.0      # rest: sao lưu vừa hỏng thì nghỉ tới lúc này. past: lần thử tải lịch sử giá gần nhất

    def start(self):
        for x in (self.hub.live, self.hub.patrol, self.hub.room):
            x.start()
        for job, first, gap in ((self.house.wake, 0, None), (self.site.leave, 1, 1), (self.people, 25, 30), (self.common, 40, 30), (self.chores, 10, 60)):
            threading.Thread(target=self.loop, args=(job, first, gap), daemon=True).start()

    def loop(self, job, first, gap):
        """Làm đều đặn cho tới khi máy chủ dừng. gap=None: chỉ làm một lần."""
        while not self.stop.wait(first):
            self.safely(job)
            if gap is None:
                return
            first = gap

    def safely(self, job, *args):
        """Việc này hỏng thì ghi lại rồi làm việc khác."""
        try:
            job(*args)
        except (Offline, NotFound, Gone):
            pass
        except Exception as e:
            quiet.note(type(e), e.__traceback__)

    def people(self):
        for p in list(self.hub.people):
            if p.pid not in self.going:
                self.going.add(p.pid)
                self.pool.submit(self.one, p.pid)
        self.beat = time.time()

    def one(self, pid):
        def work():
            with net.within(WRITE), self.house.use(pid) as p:      # AI của người này chậm thì bản tin chỉ có số liệu, người khác không phải đợi theo
                p.daily.once()
        try:
            self.safely(work)
        finally:
            self.going.discard(pid)

    def common(self):
        try:
            self.hub.rounds.common()
        finally:
            self.hub.rounds.beat = time.time()

    def chores(self):
        for job in (self.erase, self.backup, self.sweep, self.history, self.refresh):
            self.safely(job)

    def erase(self):
        for pid in self.site.accounts.erasing():
            self.safely(self.house.destroy, pid)

    def backup(self):
        if self.site.keep.due() and time.monotonic() > self.rest:
            self.rest = time.monotonic() + 1800
            self.site.keep.all()

    def sweep(self):
        today = now_vn().date().isoformat()
        if self.day != today:
            self.site.accounts.sweep()
            self.day = today
        if tidy.due(self.hub.db):
            tidy.sweep(self.hub.db, self.hub.market, also=self.hub.patrol.symbols)

    def history(self):
        """Lịch sử giá mười năm cho phần Thử chiến lược: chưa có thì tải ngay khi kho giá đã sẵn sàng, cũ thì đợi tới đêm. Tải hỏng thì sáu giờ sau mới thử lại."""
        past, now = self.house.past.status(), time.monotonic()
        late = not past["ready"] or past["old"] and now_vn().hour < 6
        if late and not past["busy"] and self.hub.minds.board.day and (not self.past or now > self.past + 21_600):
            self.past = now
            self.house.past.fetch()

    def refresh(self):
        edge = time.monotonic() - OLD
        self.site.cut(lambda s: s.at < edge)
