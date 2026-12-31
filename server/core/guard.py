"""Canh giá cho cả hai sổ và hai thị trường, kể cả khi không mở trang nào: cảnh báo giá, dừng lỗ, mục tiêu, lệnh chờ khớp, tiền và hàng về."""
from __future__ import annotations

import threading
import time
import traceback

from . import fmt, ledger
from .market import NotFound, Offline, now_vn, session

MARKETS = ("vn", "crypto")


class Guard:
    def __init__(self, sv, pr, bus):
        self.books, self.db, self.mk, self.bus = {"real": sv, "paper": pr}, sv.db, sv.mk, bus
        self.memo, self.lock = {}, threading.Lock()

    # ----- đang phải canh những gì -----

    def rules(self, m):
        """{mã: (cảnh báo giá, [(sổ, dừng lỗ, mục tiêu)])}, đọc lại mỗi 3 giây."""
        at, got = self.memo.get(m, (0, None))
        if got is not None and time.time() - at < 3:
            return got
        got = {}
        for a in self.db.all("SELECT * FROM alert WHERE market=? AND hit IS NULL", m):
            got.setdefault(a["symbol"], ([], []))[0].append(a)
        for name, sv in self.books.items():
            held, plans = ledger.build(sv.db.txs(m), m)["positions"], sv.db.plans(m)
            for s in held:
                p = plans.get(s) or {}
                got.setdefault(s, ([], []))[1].append((name, p.get("stop"), p.get("target")))
        self.memo[m] = (time.time(), got)
        return got

    def symbols(self, m):
        """Các mã luôn cần giá mới: đang giữ, đang theo dõi, có cảnh báo, có lệnh chờ."""
        out = {r["symbol"] for r in self.db.all("SELECT symbol FROM watch WHERE market=?", m)}
        return out | set(self.rules(m)) | {o["symbol"] for o in self.books["paper"].queue(m)}

    def vital(self, m):
        """Các mã phải canh cả khi không mở trang nào: đang giữ, có cảnh báo, có lệnh chờ."""
        return set(self.rules(m)) | {o["symbol"] for o in self.books["paper"].queue(m)}

    def changed(self):
        self.memo = {}

    # ----- khi giá đổi -----

    def tick(self, m, s, px, was=None):
        r = self.rules(m).get(s)
        if not r:
            return
        name = s.replace("USDT", "") if m == "crypto" else s
        for a in r[0]:
            if px >= a["price"] if a["op"] == ">=" else px <= a["price"]:
                self.fire(m, a, px, name)
        day, loud = now_vn().date().isoformat(), 2 if session(m) == "open" else 1
        for book, stop, target in r[1]:
            whose, title = (" ở tài khoản luyện tập", "Tài khoản luyện tập") if book == "paper" else ("", "Sổ giao dịch")
            if stop and px <= stop:
                if self.bus.say(f"{name}{whose}: giá {fmt.price(m, px)} đã thủng dừng lỗ {fmt.price(m, stop)}. Theo kế hoạch bạn đặt là bán.", f"{m}/phan-tich/{s}", max(loud, 1) + (loud == 2), f"dung.{m}.{book}.{s}.{stop}.{day}", "stop", title):
                    self.books[book].jot(m, "stop", f"{name} thủng dừng lỗ {fmt.price(m, stop)}, giá {fmt.price(m, px)}", s)
            elif target and px >= target:
                if self.bus.say(f"{name}{whose}: giá {fmt.price(m, px)} đã tới mục tiêu {fmt.price(m, target)}. Cân nhắc chốt bớt hoặc nâng dừng lỗ.", f"{m}/phan-tich/{s}", loud, f"dich.{m}.{book}.{s}.{target}.{day}", "target", title):
                    self.books[book].jot(m, "target", f"{name} tới mục tiêu {fmt.price(m, target)}, giá {fmt.price(m, px)}", s)

    def fire(self, m, a, px, name=None):
        name = name or (a["symbol"].replace("USDT", "") if m == "crypto" else a["symbol"])
        with self.lock:
            if not self.db.run("UPDATE alert SET hit=? WHERE id=? AND hit IS NULL", now_vn().isoformat(timespec="minutes"), a["id"]).rowcount:
                return False
        self.memo.pop(m, None)
        text = f"{name} đã {'lên tới' if a['op'] == '>=' else 'xuống tới'} {fmt.price(m, a['price'])}, giá hiện tại {fmt.price(m, px)}."
        self.bus.say(text, f"{m}/phan-tich/{a['symbol']}", 2, None, "alert", "Cảnh báo giá")
        self.books["real"].jot(m, "alert", text, a["symbol"])
        return True

    # ----- vòng canh -----

    def once(self):
        for m in MARKETS:
            for sv in self.books.values():
                if hasattr(sv, "settle"):
                    if sv.settle(m):
                        self.changed()
                sv.arrivals(m)
            rules = self.rules(m)
            if rules:
                for s, q in self.mk.quotes(m, list(rules)).items():
                    if q.get("price") and (m == "crypto" or q.get("traded", True)):
                        self.tick(m, s, q["price"])


class Patrol:
    """Người canh của mọi người dùng, chạy chung một vòng. Các phần dùng chung chỉ hỏi qua đây."""

    def __init__(self):
        self.guards = []

    def symbols(self, m):
        return set().union(*(g.symbols(m) for g in list(self.guards)))

    def vital(self, m):
        return set().union(*(g.vital(m) for g in list(self.guards)))

    def each(self, act):
        """Làm cho từng người, người này lỗi thì người khác vẫn được canh."""
        for g in list(self.guards):
            try:
                act(g)
            except (Offline, NotFound):
                pass
            except Exception:
                traceback.print_exc()

    def tick(self, m, s, px, was=None):
        self.each(lambda g: g.tick(m, s, px, was))

    def loop(self, gap=5):
        while True:
            self.each(lambda g: g.once())
            time.sleep(gap)

    def start(self):
        threading.Thread(target=self.loop, daemon=True).start()
