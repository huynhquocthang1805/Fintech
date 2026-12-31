"""Tài khoản luyện tập: tiền ảo, giá thật. Lệnh khớp theo giá thị trường, không chọn được giá và không sửa được quá khứ.

Đặt lệnh lúc nào thì tiền bị giữ lại và nhật ký có dòng mới ngay lúc đó. Ngoài giờ, lệnh nằm chờ tới khi thị trường mở.
"""
from __future__ import annotations

import threading

from . import fmt, ledger
from .market import NotFound, Offline, clean, limit_of, now_vn, session, snap, tick_of
from .service import KINDS, Bad, Service, moved, told

SLIP = 0.001
START = {"vn": 50_000_000, "crypto": 2_000}


class Practice(Service):
    book = "paper"

    def __init__(self, db, market, bus=None):
        super().__init__(db, market, bus)
        self.turn = threading.Lock()
        for m in START:        # lệnh chờ của bản cũ nằm trong phần cài đặt
            for o in db.get(f"queue.{m}") or []:
                self.db.add_order(m, {**o, "state": "wait", "hold": self._need(m, o, o.get("near") or 0) if o["kind"] == "buy" else 0})
            db.run("DELETE FROM setting WHERE key=?", f"queue.{m}")

    def start(self, market, amount):
        """Mở tài khoản với số tiền ảo bằng số vốn thật định dùng. Lượt đang có được cất lại để xem sau."""
        try:
            amount = float(amount)
        except (TypeError, ValueError):
            raise Bad("Nhập số tiền ảo.")
        low, high = (1_000_000, 1e12) if market == "vn" else (50, 1e8)
        if not low <= amount <= high:
            raise Bad(f"Số tiền ảo nên từ {low:,.0f} trở lên.".replace(",", "."))
        txs = self.db.txs(market)
        if txs:
            s = self.state(market)["summary"]
            for o in self.queue(market):
                self.db.end_order(o["id"], "cancel", why="Mở lượt mới")
            self.db.shelve(market, {"from": txs[0]["ts"][:10], "to": now_vn().date().isoformat(), "start": s["invested"], "end": round(s["equity"], 2), "trades": sum(t["kind"] in ("buy", "sell") for t in txs)})
        tid = self.db.add_tx(market, {"kind": "deposit", "ts": now_vn().isoformat()[:16], "amount": amount, "fee": 0, "tax": 0, "tag": "", "note": "Tiền ảo ban đầu"})
        self.jot_tx(market, tid)
        return {}

    def queue(self, market):
        return self.db.orders(market, "wait")

    def hold(self, market):
        return sum(o["hold"] or 0 for o in self.queue(market))

    def state(self, market, extra=()):
        news = self.settle(market)
        out = super().state(market, extra)
        return {**out, "queue": self.queue(market), "filled": news, "demo": False, "rounds": self.db.rounds(market)}

    # ----- đặt lệnh -----

    def save_tx(self, market, raw, tid=None):
        if tid:
            raise Bad("Tài khoản luyện tập không sửa lệnh cũ, để kết quả phản ánh đúng quyết định lúc đó.")
        kind = raw.get("kind")
        if kind not in ("buy", "sell"):
            raise Bad("Tài khoản luyện tập chỉ có mua và bán.")
        if not self.db.txs(market):
            raise Bad("Mở tài khoản luyện tập trước.")
        symbol = clean(market, raw.get("symbol"))
        q = self._quote(market, symbol)
        t = self._check(market, {**raw, "price": q["price"], "ts": now_vn().isoformat()[:16], "amount": None, "fee": None, "tax": None})
        if kind == "buy" and not t["stop"]:
            raise Bad("Luyện tập thì bắt buộc đặt dừng lỗ trước khi mua. Đây là thói quen quan trọng nhất.")
        if kind == "buy" and not t["tag"]:
            raise Bad("Ghi lý do vào lệnh. Sau này bạn sẽ biết lý do nào kiếm ra tiền.")
        o = {k: t[k] for k in ("kind", "symbol", "qty", "stop", "target", "tag", "note")}
        o.update(made=now_vn().isoformat()[:19], near=q["price"], day=ledger.trade_day(now_vn()).isoformat(), noon=session(market) == "break")
        self._fits(market, o, q["price"])
        if session(market) == "open" and (market == "crypto" or q.get("traded", True)):
            oid = self.db.add_order(market, {**o, "state": "fill"})
            try:
                return self._fill(market, {**o, "id": oid}, q["price"], "Khớp theo giá thị trường")
            except Bad as e:
                self._drop(market, {**o, "id": oid}, str(e), "fail")
                raise
        o["hold"] = self._need(market, o, q["price"]) if kind == "buy" else 0.0
        oid = self.db.add_order(market, o)
        when = "khi phiên chiều mở cửa" if o["noon"] else f"ở giá mở cửa ngày {fmt.day(o['day'])}"
        name = symbol.replace("USDT", "") if market == "crypto" else symbol
        self.jot(market, "order", f"Đặt lệnh {KINDS[kind].lower()} {fmt.qty(o['qty'])} {name}, chờ khớp {when}" + (f". Tạm giữ {fmt.money(market, o['hold'])}" if o["hold"] else ""), symbol, key=f"dat.{oid}")
        return {"queued": True, "id": oid, "day": o["day"], "noon": o["noon"], "hold": o["hold"]}

    def delete_tx(self, market, tid):
        raise Bad("Tài khoản luyện tập không xóa lệnh cũ. Muốn làm lại thì mở lượt mới ở trang Học.")

    def cancel(self, market, oid=None, made=None, symbol=None):
        """Hủy lệnh đang chờ, trả lại tiền đang giữ."""
        with self.turn:
            for o in self.queue(market):
                if o["id"] == oid or (oid is None and (o["made"], o["symbol"]) == (made, symbol)):
                    self._drop(market, o, "Bạn đã hủy", "cancel")
        return {}

    def _drop(self, market, o, why, state="cancel"):
        self.db.end_order(o["id"], state, why=why)
        name = o["symbol"].replace("USDT", "") if market == "crypto" else o["symbol"]
        back = f" Trả lại {fmt.money(market, o['hold'])} đang giữ." if o.get("hold") else ""
        self.jot(market, "cancel", f"Hủy lệnh {KINDS[o['kind']].lower()} {fmt.qty(o['qty'])} {name}. {why.rstrip('.')}.{back}", o["symbol"], key=f"huy.{o['id']}")

    def demo(self, market):
        raise Bad("Tài khoản luyện tập không dùng dữ liệu mẫu.")

    def load(self, market, data, name, commit):
        raise Bad("Tài khoản luyện tập không nhập lệnh từ file.")

    # ----- khớp lệnh -----

    def _quote(self, market, symbol):
        if not symbol:
            raise Bad("Nhập mã giao dịch.")
        self._known(market, symbol)
        q = self.mk.quotes(market, [symbol]).get(symbol)
        if not q or not q.get("price"):
            raise Bad("Chưa lấy được giá nên chưa đặt lệnh luyện tập được. Kiểm tra mạng rồi thử lại.")
        return q

    def _need(self, market, o, px):
        """Tiền phải có để mua: giá, trượt giá và phí."""
        return round(o["qty"] * px * (1 + SLIP) * ledger.UNIT[market] * (1 + self.db.conf(market)["fee_buy"] / 100), 0 if market == "vn" else 4)

    def _fits(self, market, o, px, mine=None):
        """Bán thì phải có hàng đã về, mua thì phải đủ tiền dùng được. mine: chính lệnh chờ đang khớp, không tính vào phần bị giữ."""
        book = ledger.build(self.db.txs(market), market, now_vn().isoformat()[:16])
        waiting = [x for x in self.queue(market) if x["kind"] == o["kind"] and x["id"] != mine]
        if o["kind"] == "sell":
            p = book["positions"].get(o["symbol"])
            free = (p["qty"] - p["pending"] if p else 0) - sum(x["qty"] for x in waiting if x["symbol"] == o["symbol"])
            if o["qty"] > free * (1 + 1e-9):
                late = p and p["pending"] > 0 and o["qty"] <= p["qty"]
                raise Bad("Cổ phiếu mua chưa về tài khoản, phải chờ tới trưa T+2 mới bán được." if late else f"Chỉ còn bán được {fmt.qty(max(free, 0))} {o['symbol']}.")
            return
        need, cash = self._need(market, o, px), book["cash"] - book["coming"] - sum(x["hold"] or 0 for x in waiting)
        if need > cash + 1e-6:
            late = f" Còn {fmt.money(market, book['coming'])} tiền bán chờ về, sớm nhất trưa {fmt.day(book['due'][0][0])}." if book["due"] and need <= cash + book["coming"] else ""
            raise Bad(f"Không đủ tiền ảo: cần {fmt.money(market, need)}, dùng được {fmt.money(market, max(cash, 0))}.{late}")

    def _fill(self, market, o, px, note, at=None):
        self._fits(market, o, px, o.get("id"))
        buy, tick = o["kind"] == "buy", tick_of(market, self.mk.info(market, o["symbol"])["x"], o["symbol"], px)
        px = snap(px * (1 + SLIP if buy else 1 - SLIP), tick, buy)
        if buy and o.get("stop") and o["stop"] >= px:
            raise Bad("Giá đã xuống dưới mức dừng lỗ bạn đặt nên lệnh mua không còn ý nghĩa.")
        t = self._check(market, {**o, "price": px, "ts": (at or now_vn().isoformat())[:16], "target": o["target"] if o.get("target") and o["target"] > px else None})
        t["price"], t["note"] = px, " ".join(x for x in (o.get("note"), f"({note}.)") if x)
        self._replay(market, self.db.txs(market) + [{**t, "id": None}])
        tid = self.db.add_tx(market, t)
        self.db.end_order(o["id"], "done", price=px, change=moved(market, t), tx=tid, done=(at or now_vn().isoformat())[:19])
        after = ledger.build(self.db.txs(market), market)["positions"]
        if buy and o["symbol"] in after:
            old = self.db.plans(market).get(o["symbol"]) or {}
            self.db.set_plan(market, o["symbol"], t["stop"] or old.get("stop"), t["target"] or old.get("target"))
        self._tidy(market, after)
        self.jot(market, o["kind"], "Khớp " + told(market, t)[0].lower() + told(market, t)[1:], o["symbol"], moved(market, t), key=f"tx.{tid}")
        return {"id": tid, "price": px, "change": moved(market, t)}

    def settle(self, market):
        """Khớp các lệnh đặt ngoài giờ ở giá mở cửa phiên kế tiếp, lệnh đặt giờ nghỉ trưa ở giá ngay khi phiên chiều mở."""
        if not self.queue(market) or not self.turn.acquire(blocking=False):   # đang có luồng khác khớp thì thôi, tránh khớp hai lần
            return []
        try:
            return [x for o in self.queue(market) for x in self._try(market, o)]
        finally:
            self.turn.release()

    def _try(self, market, o):
        now, live = now_vn(), session(market) == "open"
        try:
            b = self.mk.bars(market, o["symbol"])
        except (NotFound, Offline):
            return
        k = next((i for i, d in enumerate(b["d"]) if d >= o["day"]), None)
        today, px, at = now.date().isoformat(), None, None
        over = k is not None and (b["d"][k] < today or now.hour >= 15)
        if live and (market == "crypto" or (o["noon"] and o["day"] == today)):
            q = self.mk.quotes(market, [o["symbol"]]).get(o["symbol"]) or {}
            px, at = q.get("price"), now.isoformat()[:19]
        elif over:
            px, at = b["c" if o["noon"] else "o"][k], b["d"][k] + ("T15:00:00" if o["noon"] else "T09:15:00")
        elif live and today >= o["day"] and not o["noon"]:
            q = self.mk.quotes(market, [o["symbol"]]).get(o["symbol"]) or {}
            px, at = (q.get("o") if q.get("traded") else None), today + "T09:15:00"
            k = len(b["d"]) if k is None else k
        if not px:
            return
        word, name = KINDS[o["kind"]].lower(), o["symbol"].replace("USDT", "") if market == "crypto" else o["symbol"]
        limit = limit_of(market, self.mk.info(market, o["symbol"])["x"] or "HOSE")
        ref = b["c"][k - 1] if k and not o["noon"] else None
        if limit and ref and (px >= ref * (1 + limit) * 0.997 if o["kind"] == "buy" else px <= ref * (1 - limit) * 1.003):
            why = f"Giá mở cửa {'kịch trần, không ai bán' if o['kind'] == 'buy' else 'kịch sàn, không ai mua'}"
            self._drop(market, o, why, "fail")
            yield self._tell(market, o, f"Lệnh {word} {name} không khớp vì {why[0].lower()}{why[1:]}.")
            return
        try:
            r = self._fill(market, o, px, "Đặt giờ nghỉ trưa" if o["noon"] else "Khớp ở giá mở cửa", max(at, o["made"]))
            yield self._tell(market, o, f"Đã khớp lệnh {word} {fmt.qty(o['qty'])} {name} ở {fmt.price(market, r['price'])}, {'trừ' if r['change'] < 0 else 'nhận'} {fmt.money(market, abs(r['change']))}.")
        except Bad as e:
            self._drop(market, o, str(e), "fail")
            yield self._tell(market, o, f"Lệnh {word} {name} bị hủy. {e}")

    def _tell(self, market, o, text):
        if self.bus:
            self.bus.say(text, f"{market}/nhat-ky/luyen-tap", 2, f"khop.{market}.{o['id']}", title="Tài khoản luyện tập")
        return text


__all__ = ["Practice", "START"]
