"""Bot học máy: xếp hạng cổ phiếu Việt Nam theo khả năng hơn mức trung bình thị trường trong 20 phiên tới.

Gộp transformer học trước bằng nến của hơn năm nghìn cổ phiếu Trung Quốc rồi học tiếp bằng cổ phiếu Việt Nam, và nhiều loại cây (xem ho-so.json). Trọng số giữa các mô hình
được chỉnh tiếp trên máy người dùng bằng kết quả của những phiên sau ngày huấn luyện, theo cách cập nhật Bayes.
"""
from __future__ import annotations

import json
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .. import fmt
from ..market import NotFound, Offline, last_closed
from ..signals import BUY_AT, SELL_AT

HERE = Path(__file__).resolve().parent
LOOK = 460        # số ngày lịch cộng thêm để đủ 260 phiên khởi động
BACK = 45         # số phiên gần nhất tính lại điểm, để đối chiếu với kết quả thật
SPLIT = (0.1, 0.3, 0.7, 0.9)   # các mốc chia bảng xếp hạng khi gộp với quy tắc kỹ thuật
MIN_VALUE = 1e9   # giao dịch trung bình dưới mức này mỗi phiên thì không chấm
GROUPS = (
    ("Xu hướng dài hạn", ("r60", "r120", "r250", "mom12_1", "ma50", "ma200", "slope50", "slope200", "high250", "low250", "resid60")),
    ("Đà ngắn hạn", ("r1", "r3", "r5", "r10", "r20", "ma5", "ma20", "slope20", "high20", "high60", "low20", "low60", "since_high", "since_low", "rsi14", "rsi5", "macd", "boll", "stoch", "night20", "day20", "resid20")),
    ("Mức dao động", ("vol20", "vol60", "vol_ratio", "atr", "range20", "down_vol", "skew60", "max20", "min20", "ceil20", "floor20", "beta", "corr", "idio")),
    ("Khối lượng và dòng tiền", ("value20", "v_now", "v_trend", "flow20", "flow5", "rv_corr", "illiq", "v_vol")),
    ("So với cùng ngành", ("ind_r5", "ind_r20", "ind_gap")),
)


class Learner:
    def __init__(self, db, market, board=None):
        self.db, self.mk, self.board = db, market, board
        self.guard, self.busy, self.step, self.error = threading.Lock(), False, "", None
        self.bars, self.model, self.tried = {}, None, 0
        try:
            self.profile = json.loads((HERE / "ho-so.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.profile = None

    # ----- giao diện -----

    def session_day(self):
        """Phiên gần nhất đã đóng, theo chỉ số chung."""
        ix = self.mk.index("vn")
        return ix["d"][last_closed("vn", "1d", ix)] if ix["d"] else None

    def table(self, want=None):
        """Bảng xếp hạng gần nhất. Cũ rồi hoặc thiếu mã đang cần thì tính lại ở phía sau."""
        if not self.profile:
            return {"ready": False}
        _, body = self.db.cached("ml.table")
        day = self.session_day()
        stale = body is None or (day and body["day"] < day) or body.get("model") != self.profile["id"] or (want and want not in body["rows"] and want not in body["out"]) or (self.wide(day) and not body.get("wide"))
        if stale and not self.busy and time.time() - self.tried > (20 if self.error else 0):
            self.start(want)
        return {"ready": True, "busy": self.busy, "step": self.step, "error": self.error if not self.busy else None, **({k: body.get(k) for k in ("day", "n", "rows", "out", "live", "weights", "trend", "sectors", "deep")} if body else {"day": None, "rows": {}, "out": {}})}

    def wide(self, day):
        """Đã có giá của cả thị trường thì chấm mọi mã đủ thanh khoản, chưa có thì chấm nhóm mã gốc trước."""
        return self.board.rich(day) if self.board else []

    def kept(self):
        """Bảng đã lưu, không khởi động tính lại."""
        return self.db.cached("ml.table")[1] or {}

    def overview(self):
        t = self.table()
        if not t["ready"]:
            return t
        rows = {s: {k: x[k] for k in ("rank", "prob", "edge", "price", "liq")} for s, x in t["rows"].items()}
        return {**{k: v for k, v in t.items() if k not in ("trend", "sectors")}, "rows": rows, "profile": {k: self.profile.get(k) for k in ("id", "trained", "tested", "base", "models", "tried")}}

    def one(self, symbol):
        t = self.table(symbol)
        if not t["ready"]:
            return t
        return {**{k: t[k] for k in ("ready", "busy", "step", "error", "day")}, "n": t.get("n"), "row": t["rows"].get(symbol), "out": t["out"].get(symbol),
                "horizon": 20, "profile": {"tested": {k: v for k, v in self.profile["tested"].items() if k not in ("curve", "years")}, **{k: self.profile[k] for k in ("trained", "id", "base")}}}

    @staticmethod
    def level(row, day, bars):
        """Đưa giá trong bảng chấm về mặt bằng giá đang hiện: quanh ngày giao dịch không hưởng quyền, giá cũ bị điều chỉnh mỗi nguồn một lúc."""
        at = {d: c for d, c in zip(bars["d"][-40:], bars["c"][-40:])}.get(day) if bars else None
        k = at / row["price"] if at and row.get("price") else 1.0
        return {**row, **{x: row[x] * k for x in ("price", "low", "mid", "high") if row.get(x)}} if abs(k - 1) > 0.008 else row

    def lines(self, symbol, bars=None):
        """Vài dòng cho các bot ngôn ngữ đọc. bars: chuỗi giá đang hiện của mã."""
        if not self.profile:
            return []
        _, body = self.db.cached("ml.table")
        r = body and body["rows"].get(symbol)
        if not r:
            return []
        r = self.level(r, body["day"], bars)
        P, k = (lambda x: fmt.price("vn", x)), self.profile["tested"]
        out = [f"Bot học máy (học sâu và cây) xếp {symbol} hạng {r['rank']} trên {body['n']} mã về khả năng hơn mức trung bình thị trường trong 20 phiên tới.",
               f"Các mã từng được xếp ở nhóm này hơn mức trung bình trong {fmt.pct(r['prob'], 0)} số lần, một mã bất kỳ là {fmt.pct(self.profile['base'], 0)}. Chênh trung bình {fmt.signed(r['edge'] * 100, 1)}%.",
               f"Khoảng giá sau 20 phiên, 8 trên 10 lần nằm trong: {P(r['low'])} đến {P(r['high'])}."]
        up, down = [g["name"] for g in r["why"] if g["value"] > 0.15], [g["name"] for g in r["why"] if g["value"] < -0.15]
        if up or down:
            out.append("Điểm được kéo lên bởi: " + (", ".join(up) or "không có gì rõ") + ". Điểm bị kéo xuống bởi: " + (", ".join(down) or "không có gì rõ") + ".")
        out.append(f"Kiểm chứng {k['from']} đến {k['to']} trên các năm mô hình chưa từng thấy: mua đều 10 mã đứng đầu lãi {fmt.pct(k['top']['year'], 0)} mỗi năm sau phí, trung bình mọi mã {fmt.pct(k['all']['year'], 0)}. Có lúc tài khoản sụt {fmt.pct(-k['top']['drop'], 0)} từ đỉnh.")
        return out

    def joint(self, symbol, score, above):
        """Gộp hạng học máy, quy tắc kỹ thuật và thị trường chung: những lần y như vậy từ 2018 đã ra sao."""
        _, body = self.db.cached("ml.table")
        r = body and body["rows"].get(symbol)
        if not self.profile or not r or score is None or above is None:
            return None
        g = sum((r["rank"] - 0.5) / body["n"] > e for e in SPLIT)
        rule = "buy" if score >= BUY_AT else "sell" if score <= SELL_AT else "flat"
        c = self.profile["cross"]["up" if above else "down"][rule][g]
        place = ("trong 10% đầu bảng", "ở phần khá của bảng", "ở giữa bảng", "ở phần yếu của bảng", "trong 10% cuối bảng")[g]
        says = {"buy": "quy tắc nghiêng mua", "flat": "quy tắc chưa rõ", "sell": "quy tắc nghiêng bán"}[rule]
        sure = abs(c["t"]) >= 2 and c["days"] >= 200
        call = "good" if sure and c["edge"] > 0 and c["gain"] > 0 else "bad" if sure and c["edge"] <= -0.01 else "flat"
        return {"call": call, "title": {"good": "Đáng cân nhắc mua", "bad": "Nên tránh", "flat": "Chưa đủ lý do để mua"}[call], **c,
                "text": f"Từ 2018, những lúc VN-Index {'trên' if above else 'dưới'} MA200, mã nằm {place} và {says}: 20 phiên sau {'lãi' if c['gain'] >= 0 else 'lỗ'} trung bình {fmt.pct(abs(c['gain']))} sau phí, có lãi {fmt.pct(c['win'], 0)} số lần, "
                        f"{'hơn' if c['edge'] >= 0 else 'kém'} trung bình thị trường {fmt.pct(abs(c['edge']))}. " + ("Khác biệt này khá rõ." if sure else "Khác biệt này còn nhỏ so với may rủi, chưa dựa vào được.")}

    def below(self):
        """Khi VN-Index dưới MA200: bảng xếp hạng từng còn lợi thế bao nhiêu, và giảm nửa quy mô thì được mất gì."""
        k = (self.profile or {}).get("tested")
        if not k:
            return None
        d, u, r = k["side"]["down"], k["side"]["up"], k["rule"]
        edge = ("bảng xếp hạng gần như không còn lợi thế" if d["t"] < 1 else
                f"10 mã đứng đầu hơn mức trung bình {fmt.pct(d['edge'])} sau 20 phiên, kém lúc chỉ số trên MA200 ({fmt.pct(u['edge'])})" + (" và chưa đủ chắc để loại trừ may rủi" if d["t"] < 2 else ""))
        return (f"VN-Index đang dưới MA200. Từ {k['from']}, những lúc như vậy {edge}. Nên mua nửa quy mô: đợt sụt sâu nhất khi đó là {fmt.pct(-r['half']['drop'], 0)} thay vì {fmt.pct(-r['full']['drop'], 0)}, "
                f"đổi lại lãi mỗi năm {fmt.pct(r['half']['year'], 0)} thay vì {fmt.pct(r['full']['year'], 0)}.")

    # ----- tính toán ở phía sau -----

    def start(self, want=None):
        with self.guard:
            if self.busy:
                return
            self.busy, self.error, self.step, self.tried = True, None, "Đang chuẩn bị", time.time()
        threading.Thread(target=self._run, args=(want,), daemon=True).start()

    def _run(self, want):
        try:
            self.compute(want)
        except (Offline, NotFound):
            self.error = "Chưa lấy đủ giá để chấm. Kiểm tra mạng, phần mềm sẽ tự thử lại."
        except Exception as e:
            traceback.print_exc()
            self.error = f"Bot học máy gặp lỗi: {type(e).__name__}."
        finally:
            self.busy = False

    def compute(self, want=None):
        from . import brain
        if self.model is None:
            self.step = "Đang nạp mô hình"
            self.model = brain.Brain(HERE / "mo-hinh.npz", self.profile)
        day = self.session_day()
        if not day:
            raise Offline("chưa có chỉ số")
        extra = set(self.db.get("ml.extra") or [])
        if want:
            extra = set(sorted(extra | {want})[-60:])
            self.db.put("ml.extra", sorted(extra))
        mine = {r["symbol"] for r in self.db.all("SELECT symbol FROM watch WHERE market='vn'")} | {r["symbol"] for r in self.db.all("SELECT DISTINCT symbol FROM tx WHERE market IN ('vn','vn.paper') AND symbol IS NOT NULL")}
        wide = self.wide(day)
        need = sorted(set(self.profile["core"]) | mine | extra | set(wide))
        self._fetch(need, day)
        self.step = "Đang tính đặc trưng và chấm điểm"
        got = {s: b for s, (d, b) in self.bars.items() if d == day and b and s in need}
        if len(got) < 60:
            raise Offline("thiếu dữ liệu")
        near = self.board.lately(day, got) if self.board and wide else {}
        self.db.keep("ml.table", {**brain.score(self.model, self.profile, {**near, **got}, day, self.db, need), "wide": len(wide)})

    def _fetch(self, need, day):
        todo, done = [s for s in need if self.bars.get(s, ("",))[0] != day], [0]

        def one(s):
            kept = self.board.bars(s, day) if self.board else None
            if kept:
                self.bars[s] = (day, kept)
                done[0] += 1
                return
            for k in range(3):
                try:
                    self.bars[s] = (day, self.mk.recent(s, int((260 + BACK) * 1.46) + 40))
                    break
                except NotFound:
                    self.bars[s] = (day, None)
                    break
                except Offline:
                    time.sleep(2 * (k + 1))
            done[0] += 1
            self.step = f"Đang lấy giá {done[0]}/{len(todo)} mã"
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(one, todo))
