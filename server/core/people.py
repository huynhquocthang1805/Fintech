"""Hai nhóm phần của phần mềm. Shared là phần chung: dựng một lần, chạy một lần dù có bao nhiêu người. Person là phần của riêng một người.

Trên máy cá nhân có một Shared và một Person, cùng dùng một file dữ liệu.
Thêm phần mới thì xếp vào đúng nhóm: có đọc sổ, danh sách theo dõi, cảnh báo, chat hay khóa AI của ai đó thì thuộc Person.
"""
from __future__ import annotations

from . import tidy
from .arena import Arena
from .bots import Bots, Minds
from .bus import Bus
from .daily import Daily, Rounds
from .db import PaperDB
from .guard import Guard, Patrol
from .lab import Lab
from .ledger import LedgerError
from .live import Live
from .market import COINS, Market
from .newsroom import Newsroom
from .play import Play
from .practice import Practice
from .service import MARKETS, Service
from .today import Today


class Shared:
    """Giá, bảng giá, mô hình, tin tức, bot đấu, và các vòng chạy nền. conf: kết nối AI trả tiền cho phòng họp và bot đấu."""

    def __init__(self, db, conf, market=None):
        self.db, self.market, self.people = db, market or Market(db), []
        self.patrol = Patrol(self.market)
        self.minds = Minds(db, self.market, conf)
        board, ml, info = self.minds.board, self.minds.ml, self.minds.info
        self.live = Live(self.market, board, self.patrol)
        self.live.hooks.append(self.patrol.tick)
        self.big = set(ml.profile["core"]) if ml.profile else set()
        self.room = info.room = Newsroom(db, info, self.patrol, lambda m: {r["s"] for r in self.market.symbols(m)}, self.core)
        self.arena = Arena(db, self.market, board, ml, self.minds)
        self.today = Today(self.market, self.minds.press, board)
        self.rounds = Rounds(self.people, self.arena, self.minds.forum)

    def core(self, m):
        """Mã mà bản tin nhắc tên trống không cũng nhận ra: nhóm mã lớn và mã người dùng đang theo dõi."""
        return self.big | self.patrol.symbols("vn") if m == "vn" else set(COINS)

    def join(self, person):
        """Từ giờ đường giá, vòng canh, phòng tin và việc hằng ngày tính cả người này."""
        self.people.append(person)
        self.patrol.guards.append(person.guard)

    def leave(self, person):
        """Thôi tính người này: không canh giá, không báo tin nữa, và đóng các trang người đó đang mở."""
        for xs, x in ((self.people, person), (self.patrol.guards, person.guard)):
            if x in xs:
                xs.remove(x)
        for sub in list(self.live.subs):
            if sub.who is person.guard:
                sub.cut()

    def start(self):
        """Chạy các việc nền, mỗi việc một vòng cho mọi người: giá trực tiếp, canh giá, đọc tin, việc hằng ngày."""
        for x in (self.live, self.patrol, self.room, self.rounds):
            x.start()


class Person:
    """Sổ thật, tài khoản luyện tập, cảnh báo, kết nối AI và việc hằng ngày của một người."""

    def __init__(self, db, hub, conf=None, past=None):
        """conf: kết nối AI của người này. past: kho lịch sử dài dùng chung. Bỏ trống thì lấy trong chính sổ này."""
        self.db, self.hub, self.bus = db, hub, Bus(db)
        self.sv, self.pr = Service(db, hub.market, self.bus), Practice(PaperDB(db), hub.market, self.bus)
        self.guard = self.sv.watcher = self.pr.watcher = Guard(self.sv, self.pr, self.bus)
        self.bus.ears.append(lambda row: hub.live.hear(self.guard, row))
        self.ai, self.play, self.lab = Bots(db, hub.market, hub.minds, conf), Play(db), Lab(db, hub.market, hub.minds.board, past)
        self.daily = Daily(self.sv, self.pr, self.ai, self.guard, self.bus)
        self.push = self.door = None      # điện thoại, chỉ có trên máy cá nhân
        self.prepare()

    def prepare(self):
        """Sổ có từ bản cũ hoặc vừa khôi phục thì dựng nhật ký cho đủ, và ghi nhận các mã đã xem."""
        tidy.start(self.db)
        for s in (self.sv, self.pr):
            for m in MARKETS:
                try:
                    s.seed(m)
                except LedgerError:
                    pass
