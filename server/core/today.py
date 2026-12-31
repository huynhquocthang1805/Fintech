"""Phiên hôm nay nhìn theo từng phút: chỉ số chung chạy ra sao, danh mục của bạn chạy ra sao, và lệnh bạn đặt rơi vào lúc nào. Crypto không có phiên nên nhìn 24 giờ vừa qua."""
from __future__ import annotations

import time
from datetime import datetime, timedelta

import numpy as np

from . import ledger, market as mk
from .market import now_vn, session

INDEX = "VNINDEX"
OPEN, CLOSE = 555, 885      # phút trong ngày: 9:15 tới 14:45


class Today:
    def __init__(self, market, press, board):
        self.mk, self.press, self.board, self.kept = market, press, board, {}

    def _index(self):
        """Mỗi phút một điểm của VN-Index trong phiên gần nhất có giao dịch: (ngày tính từ 1970, phút, giá)."""
        at, got = self.kept.get("ix", (0, None))
        if got and time.time() - at < (45 if mk.session("vn") == "open" else 900):
            return got
        since, now = int(time.time()) - 9 * 86400, int(time.time()) + 3600
        try:
            j = mk.first(lambda: mk.fetch(f"https://services.entrade.com.vn/chart-api/v2/ohlcs/index?from={since}&to={now}&symbol={INDEX}&resolution=1", 15),
                         lambda: mk.fetch(f"https://dchart-api.vndirect.com.vn/dchart/history?resolution=1&symbol={INDEX}&from={since}&to={now}", 15))
            t, c = np.array(j["t"], np.int64) + 7 * 3600, np.array(j["c"], float)
            inside = (t % 86400 // 60 >= OPEN) & (t % 86400 // 60 <= CLOSE) & (c > 0)      # nguồn dự phòng kèm vài điểm trước giờ mở cửa với giá vô nghĩa
            t, c = t[inside], c[inside]
            if not len(t):
                raise mk.NotFound()
        except (mk.Offline, mk.NotFound, KeyError, TypeError, ValueError):
            return got
        day = t // 86400
        keep = day == day[-1]
        before = c[~keep]
        got = {"n": int(day[-1]), "m": (t[keep] % 86400 // 60).tolist(), "c": c[keep].tolist(), "ref": float(before[-1]) if len(before) else None}
        self.kept["ix"] = (time.time(), got)
        return got

    def read(self, sv, market):
        """Phần trăm so với tham chiếu, từng phút một."""
        if market != "vn":
            return self._coins(sv)
        ix = self._index()
        if not ix:
            return {"day": None}
        q = self.mk.index_quote("vn")
        day = np.datetime_as_string(np.datetime64(ix["n"], "D"))
        ref = (q or {}).get("ref") if day == now_vn().date().isoformat() else ix["ref"]
        ref = ref or ix["ref"] or ix["c"][0]
        out = {"day": day, "ref": ref, "m": ix["m"], "ix": [round(c / ref - 1, 6) for c in ix["c"]], "mine": None, "orders": []}
        txs = [t for t in sv.db.txs("vn") if t["ts"][:10] == day and t["kind"] in ("buy", "sell")]
        out["orders"] = [{"m": int(t["ts"][11:13]) * 60 + int(t["ts"][14:16]), "kind": t["kind"], "s": t["symbol"], "qty": t["qty"], "px": t["price"]} for t in txs]
        out["mine"] = self._mine(sv, ix, day)
        out["hot"] = self._hot()
        return out

    def _hot(self, live=None, floor=20, n=6):
        """Những mã đổi giá mạnh nhất trong nhóm có giá trị giao dịch từ chừng ấy trở lên."""
        rows = [(s, r) for s, r in (self.board.live()[1] if live is None else live).items() if r and r[0] and r[1] and (r[8] or 0) >= floor]
        rows.sort(key=lambda x: -abs(x[1][0] / x[1][1] - 1))
        return [{"s": s, "price": r[0], "ref": r[1], "ceil": r[2], "floor": r[3], "o": r[4], "h": r[5], "l": r[6], "val": round(r[8], 1)} for s, r in rows[:n]]

    def _quarters(self, s):
        """Nến 15 phút của một coin trong 24 giờ vừa qua: [(giây mở nến, giá mở, giá đóng)]."""
        at, got = self.kept.get(s, (0, None))
        if got and time.time() - at < 50:
            return got

        def binance(host):
            return lambda: [(r[0] / 1000, float(r[1]), float(r[4])) for r in mk.fetch(f"https://{host}/api/v3/klines?symbol={s}&interval=15m&limit=97", 10)]

        def okx():
            j = mk.fetch(f"https://www.okx.com/api/v5/market/candles?instId={mk._okx_id(s)}&bar=15m&limit=97", 10)
            return [(int(r[0]) / 1000, float(r[1]), float(r[4])) for r in reversed(j["data"])]
        try:
            got = mk.first(binance("data-api.binance.vision"), binance("api.binance.com"), okx) or got
        except (mk.Offline, mk.NotFound, KeyError, TypeError, ValueError, IndexError):
            return got
        self.kept[s] = (time.time(), got)
        return got

    def _coins(self, sv):
        """24 giờ vừa qua của Bitcoin và của danh mục, mỗi 15 phút một điểm, phút 0 là lúc này hôm qua."""
        bars, now = self._quarters(mk.INDEX["crypto"]), time.time()
        start = now - 86400
        bars = [b for b in bars or [] if b[0] + 900 > start]
        if len(bars) < 2:
            return {"day": None}
        ref = (self.mk.index_quote("crypto") or {}).get("ref") or bars[0][1]
        end = np.minimum([b[0] + 900 for b in bars], now)
        day, since = now_vn().date().isoformat(), (now_vn() - timedelta(days=1)).isoformat()[:16]
        out = {"day": day, "roll": True, "start": round(start), "ref": ref, "m": [0] + [round((t - start) / 60) for t in end], "ix": [0.0] + [round(b[2] / ref - 1, 6) for b in bars], "mine": None}
        txs = sv.db.txs("crypto")
        out["orders"] = [{"m": round((datetime.fromisoformat(t["ts"]) - datetime.fromisoformat(since)).total_seconds() / 60), "kind": t["kind"], "s": t["symbol"], "qty": t["qty"], "px": t["price"]} for t in txs if t["ts"] >= since and t["kind"] in ("buy", "sell")]
        book = ledger.build([t for t in txs if t["ts"] < since], "crypto")
        base, move = book["cash"], np.zeros(len(end))
        for s, p in book["positions"].items():
            own = [b for b in self._quarters(s) or [] if b[0] + 900 > start]
            if not own:
                break
            base += p["qty"] * own[0][1]
            at = np.searchsorted([b[0] for b in own], [b[0] for b in bars], side="right") - 1
            move += p["qty"] * (np.array([b[2] for b in own])[np.maximum(at, 0)] - own[0][1])
        else:
            if book["positions"] and base > 0:
                out["mine"] = [0.0] + [round(float(x), 6) for x in move / base]
        live = self.board.coins() or {}
        out["hot"] = self._hot(live, 2e7)
        busy = [r[0] / r[1] - 1 for r in live.values() if (r[8] or 0) >= 1e6]
        out["crowd"] = [sum(x > 0 for x in busy), sum(x < 0 for x in busy)]
        return out

    def _mine(self, sv, ix, day):
        """Giá trị cổ phiếu đang giữ từ đầu phiên, từng phút, so với giá trị ở giá tham chiếu, chia cho tổng tài sản đầu phiên."""
        book = ledger.build([t for t in sv.db.txs("vn") if t["ts"][:10] < day], "vn")
        held = {s: p["qty"] for s, p in book["positions"].items()}
        if not held:
            return None
        quotes, base, move = self.mk.quotes("vn", list(held)), book["cash"], np.zeros(len(ix["m"]))
        for s, n in held.items():
            q = quotes.get(s) or {}
            ref = q.get("ref")
            if not ref:
                return None
            base += n * ref * 1000
            b = self.press._safe(self.press._minutes, s)
            if not b:
                continue
            k = b["day"] == ix["n"]
            if not k.any():
                continue
            m, c = b["m"][k], b["c"][k]
            at = np.searchsorted(m, ix["m"], side="right") - 1
            move += np.where(at >= 0, c[np.maximum(at, 0)] - ref, 0.0) * n * 1000
        return [round(float(x), 6) for x in move / base] if base > 0 else None

    def peek(self, sv, market, names):
        """Thẻ nhỏ của vài mã: giá, đường giá 60 phiên, ngành, điểm quy tắc nếu đã tính. Lấy từ kho trước, thiếu mới hỏi mạng."""
        names = [s for s in dict.fromkeys(names) if s][:8]
        # rê chuột thì thẻ phải hiện ngay: sàn đóng cửa giá không đổi nên lấy giá có sẵn, đang giao dịch thì chấp nhận cũ vài giây
        quotes, groups = self.mk.quotes(market, names, 15 if session(market) == "open" else 1800), self.board.groups() if market == "vn" else {}
        out = {}
        for s in names:
            b = self.board.store.bars(s) if market == "vn" else None
            if not b:
                try:
                    b = self.mk.bars(market, s, "1d")
                except (mk.Offline, mk.NotFound):
                    b = None
            info, q = self.mk.info(market, s), quotes.get(s)
            spark = [round(x, 4) for x in b["c"][-60:]] if b else []
            if q and spark and b["d"][-1] < now_vn().date().isoformat() and q.get("traded", True):
                spark = spark[1:] + [q["price"]]
            out[s] = {"name": info.get("n") or "", "ex": info.get("x") or "", "group": groups.get(s), "quote": q, "spark": spark}
        return out
