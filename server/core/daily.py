"""Việc tự làm mỗi ngày. Của từng người: bản tin trước giờ mở cửa và sau khi đóng cửa, sao lưu, dọn dữ liệu. Chung: cho các bot đấu quyết định, họp phòng thị trường.

Có AI thì bot viết bản tin từ số liệu, chưa có thì phần mềm tự ghép số liệu thành bản tin ngắn.
"""
from __future__ import annotations

import threading
import time
import traceback
from datetime import timedelta

from . import facts, fmt, holidays, llm, tidy, vault
from .forum import CALLS
from .market import NotFound, Offline, now_vn, session, working

SLOTS = {"sang": ("Bản tin sáng", 510, 690), "chieu": ("Bản tin cuối phiên", 912, 1410)}      # phút trong ngày: từ 8:30 tới 11:30, từ 15:12 tới 23:30
HEADS = {"sang": ("QUA ĐÊM", "THỊ TRƯỜNG", "DANH MỤC", "VIỆC HÔM NAY"), "chieu": ("PHIÊN HÔM NAY", "DANH MỤC", "ĐÁNG CHÚ Ý", "CHUẨN BỊ PHIÊN SAU")}
ASK = {"sang": """Bạn là trưởng nhóm bot, viết bản tin ngắn trước giờ mở cửa cho người dùng.
Viết đúng bốn phần, mỗi phần bắt đầu bằng tên phần trên một dòng riêng:
QUA ĐÊM: một hoặc hai câu về thế giới, nói rõ điều gì có thể ảnh hưởng tới phiên hôm nay.
THỊ TRƯỜNG: hai câu về thế của VN-Index và mức thận trọng cần có.
DANH MỤC: việc gấp nói trước, mã nào có sự kiện hoặc tin đáng chú ý.
VIỆC HÔM NAY: tối đa ba gạch đầu dòng, việc cụ thể người dùng nên làm trong phiên. Không có gì để làm thì nói thẳng là nên ngồi yên.
Cả bài không quá 200 chữ.""", "chieu": """Bạn là trưởng nhóm bot, viết bản tin ngắn sau khi phiên đóng cửa cho người dùng.
Viết đúng bốn phần, mỗi phần bắt đầu bằng tên phần trên một dòng riêng:
PHIÊN HÔM NAY: hai câu, chỉ số ra sao, tiền vào hay ra, độ rộng thế nào.
DANH MỤC: danh mục lãi hay lỗ hôm nay, do mã nào, lệnh trong ngày có đúng kế hoạch không.
ĐÁNG CHÚ Ý: một hoặc hai điều đáng để tâm nhất từ tin tức và bảng giá.
CHUẨN BỊ PHIÊN SAU: tối đa ba gạch đầu dòng, kèm mốc giá nếu có.
Cả bài không quá 200 chữ."""}


class Daily:
    alone = True      # sổ này là của cả máy: tự sao lưu ra thư mục của chủ máy và dọn luôn kho giá. Bản web làm hai việc đó theo cách khác, xem cloud/

    def __init__(self, sv, pr, ai, guard, bus):
        self.sv, self.pr, self.ai, self.guard, self.bus, self.db = sv, pr, ai, guard, bus, sv.db
        self.busy, self.step, self.lock = False, "", threading.Lock()

    def conf(self):
        return {"on": True, **(self.db.get("daily.conf") or {})}

    def rows(self):
        return self.db.get("daily") or []

    def page(self):
        return {"on": self.conf()["on"], "rows": self.rows()[::-1], "busy": self.busy, "ai": bool(self.ai.conf.load())}

    # ----- gom số liệu -----

    def _events(self, days, codes):
        a, b = now_vn().date().isoformat(), (now_vn() + timedelta(days=days)).date().isoformat()
        return [f"{fmt.day(e['day'])} {e['s']}: {said(e)}" for e in self.ai.info.events() if a <= e["day"] <= b and e["s"] in codes][:10]

    def blocks(self, slot):
        sv, st = self.sv, self.sv.state("vn")
        held, codes = {p["symbol"] for p in st["positions"]}, set(sv.watched("vn")) | {p["symbol"] for p in st["positions"]}
        news = [r for r in (self.ai.info.room.page(self.guard, "vn", "mine", size=14)["rows"] if self.ai.info.room else []) if r["at"][:10] >= (now_vn() - timedelta(days=1)).date().isoformat()]
        heads = [f"{', '.join(s for s in r['syms'] if s in codes)}: {r['title']} ({r['source']}, {r['at'][11:16]})" for r in news[:8]]
        top = [f"{x['title']} ({x['source']})" for x in self.ai.info.feed("vn", 1)[:6]]
        world = [f"{x['name']} {fmt.num(x['price'], x['d'])}{x['unit']}, {facts.sp(x['price'] / x['ref'] - 1, 2)}" for x in self.ai.info.world() if x["ref"]]
        book, todo = facts.book_lines(st, "vn"), facts.todo_lines(st)
        due = [f"Tiền bán {fmt.money('vn', v)} về trưa {fmt.day(d)}." for d, v in st["summary"]["due"]]
        if slot == "sang":
            ideas = self.ai.idea_lines(self.ai.ideas(sv, "vn"), "vn")
            return [("Qua đêm", world or ["Chưa lấy được số liệu thế giới."]), ("Thị trường", facts.market_lines(sv, "vn") + self.ai.view.lines("vn")[0][:3] + self.ai.forum.lines()), ("Danh mục", book + todo + due), ("Lịch sự kiện 7 ngày tới", self._events(7, codes) or ["Không có sự kiện nào của mã bạn giữ hoặc theo dõi."]),
                    ("Tin về mã của bạn", heads or ["Không có tin mới."]), ("Gợi ý theo quy tắc", ideas[:6]), ("Tin chính", top)]
        live = self.ai.board.live()[1]
        moved = [(s, r[0] / r[1] - 1, r[8] or 0) for s, r in live.items() if r[7] and r[1]]
        up, down = sum(c > 1e-9 for _, c, _ in moved), sum(c < -1e-9 for _, c, _ in moved)
        foreign, big = sum(r[11] or 0 for r in live.values()), [x for x in moved if x[2] >= 10]
        ends = lambda rev: ", ".join(f"{s} {facts.sp(c)}" for s, c, _ in sorted(big, key=lambda x: x[1], reverse=rev)[:5])
        market = facts.market_lines(sv, "vn") + ([f"{up} mã tăng, {down} mã giảm trên cả thị trường. Giá trị khớp lệnh {fmt.num(sum(v for _, _, v in moved))} tỷ đồng, khối ngoại {'mua' if foreign >= 0 else 'bán'} ròng {fmt.num(abs(foreign))} tỷ.", f"Tăng mạnh trong nhóm giao dịch từ 10 tỷ: {ends(True)}.", f"Giảm mạnh: {ends(False)}."] if moved else [])
        day = now_vn().date().isoformat()
        orders = [f"{'Luyện tập: ' if b is self.pr else ''}{r['text']}" for b in (self.sv, self.pr) for r in b.db.notes("vn", 60) if r["at"][:10] == day and r["kind"] in ("buy", "sell", "stop", "target", "cancel")][:10]
        s = st["summary"]
        mine = [f"Hôm nay danh mục {'lãi' if s['day'] >= 0 else 'lỗ'} {fmt.money('vn', abs(s['day']))}."] if held else []
        mine += [f"{p['symbol']}: {'lãi' if p['day'] >= 0 else 'lỗ'} {fmt.money('vn', abs(p['day']))} trong phiên." for p in sorted(st["positions"], key=lambda p: -abs(p["day"]))[:4]]
        return [("Phiên hôm nay", market), ("Danh mục", mine + book + todo), ("Lệnh trong ngày", orders or ["Hôm nay không có lệnh nào."]), ("Tin về mã của bạn", heads or ["Không có tin mới."]), ("Tin chính", top), ("Lịch sắp tới", self._events(5, codes) + due or ["Không có sự kiện nào."])]

    # ----- viết -----

    def write(self, slot):
        """Viết một bản tin rồi cất lại. Trả về bản tin."""
        with self.lock:
            self.busy = True
            try:
                data = self.blocks(slot)
                out = {"slot": slot, "day": now_vn().date().isoformat(), "at": now_vn().isoformat()[:16], "name": SLOTS[slot][0], "data": data, "parts": None, "model": None, "odd": []}
                try:
                    cfg = self.ai._cfg()
                    user = "DỮ LIỆU\n" + "\n\n".join(f"{k.upper()}:\n" + ("<tin>\n" + "\n".join(v) + "\n</tin>" if k.startswith("Tin") else "\n".join(v)) for k, v in data)
                    from .bots import rules, sections, tidy
                    text = self.ai._ask(cfg, f"{ASK[slot]}\n\n{rules('vn')}", user, llm.Stop())
                    got = sections(text, list(HEADS[slot]))
                    if got:
                        out.update(parts=[[k.capitalize(), got[k]] for k in HEADS[slot] if got.get(k)], model=cfg["model"], odd=facts.odd_numbers(tidy(text), user))
                except llm.LLMError:
                    pass       # chưa nối AI hoặc AI đang lỗi: vẫn có bản số liệu
                old = [r for r in self.rows() if (r["day"], r["slot"]) != (out["day"], slot)]
                self.db.put("daily", (old + [out])[-40:])
                return out
            finally:
                self.busy = False

    def due(self):
        """Buổi nào đang tới lượt mà chưa viết."""
        n = now_vn()
        if not self.conf()["on"] or not working(n.date()):
            return None
        m, done = n.hour * 60 + n.minute, {(r["day"], r["slot"]) for r in self.rows()}
        for k, (_, a, b) in SLOTS.items():
            if a <= m < b and (n.date().isoformat(), k) not in done:
                return k
        return None

    def tell(self, out):
        first = (out["parts"] or [[None, " ".join(out["data"][1 if out["slot"] == "sang" else 0][1][:2])]])[0][1]
        self.bus.say(f"{out['name']} {fmt.day(out['day'])}: {first.replace(chr(10), ' ')[:260]}", "vn/bot", 2, f"tin.{out['day']}.{out['slot']}", "brief", out["name"])

    # ----- tới giờ thì làm -----

    def once(self):
        slot = self.due()
        if slot and (slot == "sang" or (self.ai.board.live()[3] or "") >= now_vn().date().isoformat()):
            self.tell(self.write(slot))
        v = self.db.get("vault") or {}
        n = now_vn()
        if holidays.missing(n.date()):
            self.bus.say(holidays.warning(n.date()), "vn/danh-muc", 1, f"lich-nghi.{holidays.missing(n.date())}", title="Lịch nghỉ giao dịch")
        stale = (v.get("last") or "")[:10] < n.date().isoformat() or (n.hour >= 15 and (v.get("last") or "") < n.date().isoformat() + "T15:00")
        if self.alone and v.get("on", True) and stale and (v.get("tried") or "") < (n - timedelta(minutes=30)).isoformat()[:16]:
            self.save()
        if tidy.due(self.db):
            tidy.sweep(self.db, self.sv.mk if self.alone else None)

    def save(self):
        self.db.put("vault", {**(self.db.get("vault") or {}), "tried": now_vn().isoformat()[:16]})
        try:
            books = [(f"lich-su-{name}-{m}.xlsx", b.db.txs(m)) for name, b in (("so-that", self.sv), ("luyen-tap", self.pr)) for m in ("vn", "crypto")]
            return {"path": vault.save(self.db, books), **vault.about(self.db)}
        except OSError as e:
            self.db.put("vault", {**(self.db.get("vault") or {}), "error": str(e)[:160]})
            return vault.about(self.db)


class Rounds:
    """Một vòng lặp cho mọi người: việc của từng người trước, rồi tới việc chung."""

    def __init__(self, people, arena, forum):
        self.people, self.arena, self.forum, self.beat = people, arena, forum, 0.0      # beat: lần gần nhất đi hết một vòng

    def common(self):
        self.arena.step()
        got = self.forum.auto()
        for p in list(self.people) if got else ():
            p.bus.say(f"Phòng họp thị trường chốt: {CALLS[got['final']['call']].lower()}. {got['final']['brief']}", "vn/xu-huong", 1, f"hop.{got['day']}", "forum", "Phòng họp thị trường")

    def once(self):
        for job in [p.daily.once for p in list(self.people)] + [self.common]:
            try:
                job()
            except (Offline, NotFound):
                pass
            except Exception:
                traceback.print_exc()
        self.beat = time.time()

    def loop(self):
        time.sleep(25)          # nhường lúc mới mở cho trang hiện lên trước
        while True:
            self.once()
            time.sleep(20 if session("vn") == "open" else 45)

    def start(self):
        threading.Thread(target=self.loop, daemon=True).start()


def said(e, qty=0):
    """Một sự kiện viết thành câu, có giữ cổ phiếu thì kèm phần bạn nhận."""
    if e["k"] == "cash":
        v = e["cash"] or 0
        return f"cổ tức tiền {fmt.num(v)} đ mỗi cổ phiếu, phải có trước ngày này mới được nhận" + (f", tiền về {fmt.day(e['pay'])}" if e.get("pay") else "") + (f". Bạn nhận khoảng {fmt.money('vn', v * qty * 0.95)} sau thuế" if qty and v else "") + "."
    if e["k"] == "stock":
        return f"{e['name'].lower()}" + (f" tỷ lệ {fmt.num(e['ratio'], 1 if e['ratio'] % 1 else 0)}%" if e.get("ratio") else "") + (f", bạn nhận khoảng {fmt.qty(int(qty * e['ratio'] / 100))} cổ phiếu" if qty and e.get("ratio") else "") + "."
    if e["k"] == "issue":
        return "được mua cổ phiếu phát hành thêm" + (f" giá {fmt.num(e['price'])} đ" if e.get("price") else "") + (f", tỷ lệ {fmt.num(e['ratio'], 1)}%" if e.get("ratio") else "") + ". Không mua thì phần sở hữu bị loãng."
    return e["name"].lower() + (f": {e['note']}" if e.get("note") else "") + "."
