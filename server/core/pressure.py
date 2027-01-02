"""Sức mua bán và nến của một mã: hôm nay bên nào chủ động hơn, 20 phiên qua tiền vào hay ra, vùng giá nào giao dịch nhiều, nến nói gì.

Cổ phiếu: SSI và VPS (mua bán chủ động, sổ lệnh, từng lần khớp), DNSE (nến 1 phút), VNDirect (khối ngoại, tự doanh). Crypto: Binance.
"""
from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import numpy as np

from . import candles, fmt
from . import market as mk
from .board import RICH, SSI, VPS, num
from .info import FINFO

SPAN = 20            # số phiên tính vùng giá giao dịch nhiều
BINS = 40
BIG, MID = 1e9, 2e8  # một lệnh từ mức này trở lên là lệnh lớn, lệnh vừa (đồng)
QUIET = ("squeeze", "absorb", "dry_up")   # nói về khối lượng và biên độ, không vẽ dấu trên biểu đồ
bn = lambda x, d=1: f"{fmt.num(abs(x), 0 if abs(x) >= 100 else d)} tỷ"
way = lambda x: "mua ròng" if x > 0 else "bán ròng"


class Pressure:
    most = 160      # số liệu nhớ sẵn, mỗi mã cổ phiếu cần ba món

    def __init__(self, db, market, info, board, learner):
        self.db, self.mk, self.info, self.board, self.ml = db, market, info, board, learner
        self.nen, self.pool = board.nen, ThreadPoolExecutor(8)
        self.memo, self.lock, self.told = {}, threading.Lock(), (None, {})

    def _nen(self, what, x, work):
        """Điều bot nến nói về đúng một chuỗi nến thì không đổi tới khi cả thị trường được chấm lại, mà tính lại tốn vài trăm mili giây CPU."""
        others, got = self.told
        if others is not self.board.X:
            got = {}
            self.told = self.board.X, got
        key = what, x.tobytes()
        if key not in got:
            got[key] = work()
        return got[key]

    def _keep(self, key, live, idle, load, market="vn"):
        """Lưu trong bộ nhớ: trong phiên thì ngắn, ngoài giờ thì lâu. Nguồn hỏng thì trả bản cũ hoặc None."""
        at, body = self.memo.get(key, (0, None))
        if time.time() - at < (live if mk.session(market) == "open" else idle):
            return body
        try:
            body = load()
        except (mk.Offline, mk.NotFound, KeyError, TypeError, ValueError, IndexError):
            at = time.time() - (live if mk.session(market) == "open" else idle) + 25   # thử lại sau nửa phút
            self.memo[key] = (at, body)
            return body
        with self.lock:
            self.memo[key] = (time.time(), body)
            for k in sorted(self.memo, key=lambda k: self.memo[k][0])[:-self.most]:
                del self.memo[k]
        return body

    # ---------- từng nguồn ----------

    def _now_vn(self, s):
        """Bảng điện của một mã: mua bán chủ động, ba giá chờ tốt nhất mỗi bên, khối ngoại."""
        def ssi():
            r = mk.fetch(f"{SSI}/{s}", 10)["data"]
            x = self.board.ssi_row(r)
            d = str(r.get("tradingDate") or "")
            lv = lambda k: [[num(r[f"best{i}{k}"]) / 1000, num(r[f"best{i}{k}Vol"])] for i in (1, 2, 3) if num(r.get(f"best{i}{k}")) and num(r.get(f"best{i}{k}Vol"))]
            return {"row": x, "day": f"{d[:4]}-{d[4:6]}-{d[6:]}" if len(d) == 8 else None, "bids": lv("Bid"), "asks": lv("Offer")}

        def vps():
            r = mk.fetch(f"{VPS}/getliststockdata/{s}", 10)[0]
            lv = lambda ks: [[num(p), num(v) * 10] for p, v in (str(r.get(k) or "").split("|")[:2] for k in ks if str(r.get(k) or "").count("|") >= 1) if num(p) and num(v)]
            return {"row": self.board.vps_row(r), "day": mk.now_vn().date().isoformat(), "bids": lv(("g1", "g2", "g3")), "asks": lv(("g4", "g5", "g6"))}
        f = self.board.feed
        if f and f.mode["vn"] == "live" and s in f.joined["vn"] and s in f.depth and f.rows["vn"][s][9] is not None:
            return {"row": list(f.rows["vn"][s]), "day": mk.now_vn().date().isoformat(), "bids": f.depth[s]["B"], "asks": f.depth[s]["S"]}
        got = self._keep(f"now.{s}", 12, 300, lambda: mk.first(ssi, vps))
        if f and got and got["row"]:
            f.merge({s: got["row"]}, got["day"])      # nhờ vậy lượng mua bán chủ động có số gốc để cộng dồn tiếp
        return got

    def _ticks(self, s):
        """Từng lần khớp trong phiên, gộp các lần khớp cùng giây cùng bên thành một lệnh. Đang có giá trực tiếp thì chỉ hỏi nguồn một lần rồi nối tiếp."""
        f = self.board.feed
        live = bool(f and f.mode["vn"] == "live" and s in f.joined["vn"])
        if live and s not in f.tape:
            self.memo.pop(f"tape.{s}", None)      # từ giờ mới bắt đầu giữ từng lệnh của mã này, nên phần đã hỏi từ trước phải hỏi lại cho liền mạch
        tape = f.watch_tape(s) if live else ()

        def load():
            rows = [(r["time"], num(r["lastPrice"]), (num(r["lastVol"]) or 0) * 10, r.get("side") or "", (num(r.get("totalVol")) or 0) * 10) for r in mk.fetch(f"{VPS}/getliststocktrade/{s}", 20)]
            rows = [r for r in rows if r[1] and r[2] > 0 and len(r[0]) >= 5]
            rows.sort(key=lambda r: (r[0], r[4]))
            return rows
        rows = self._keep(f"tape.{s}", 900 if live else 40, 1200, load) or []
        top = rows[-1][4] if rows else 0
        rows = rows + [r for r in list(tape) if r[4] > top]
        if not rows:
            return None
        bars, net, orders = {}, 0.0, []
        for t, p, v, side, _ in rows:
            m = int(t[:2]) * 60 + int(t[3:5])
            k = f"{m // 5 * 5 // 60:02d}:{m // 5 * 5 % 60:02d}"
            net += v * p / 1e6 * (1 if side == "B" else -1 if side == "S" else 0)
            bars[k] = (p, net)
            if orders and orders[-1][0] == t and orders[-1][1] == side:
                orders[-1][2] += v * p * 1000
            else:
                orders.append([t, side, v * p * 1000])
        size = []
        for name, lo, hi in (("Từ 1 tỷ đồng", BIG, 1e18), ("200 triệu đến 1 tỷ", MID, BIG), ("Dưới 200 triệu", 0, MID)):
            got = {k: [x for _, side, x in orders if side == k and lo <= x < hi] for k in "BS"}
            size.append({"name": name, "buy": round(sum(got["B"]) / 1e9, 2), "sell": round(sum(got["S"]) / 1e9, 2), "nb": len(got["B"]), "ns": len(got["S"])})
        return {"t": list(bars), "price": [x[0] for x in bars.values()], "net": [round(x[1], 2) for x in bars.values()], "size": size, "unit": "tỷ", "to": rows[-1][0][:5],
                "tape": [[r[0][:8], r[1], r[2], r[3]] for r in rows[-30:]][::-1]}

    def _minutes(self, s):
        """Nến 1 phút của hơn 20 phiên gần nhất: (ngày, phút trong ngày, o, h, l, c, v)."""
        def load():
            since, now = int(time.time()) - 36 * 86400, int(time.time()) + 3600
            j = mk.first(lambda: mk.fetch(f"https://services.entrade.com.vn/chart-api/v2/ohlcs/stock?from={since}&to={now}&symbol={s}&resolution=1", 25),
                         lambda: mk.fetch(f"https://dchart-api.vndirect.com.vn/dchart/history?resolution=1&symbol={s}&from={since}&to={now}", 25))
            if not j.get("t"):
                raise mk.NotFound()
            t = np.array(j["t"], np.int64) + 7 * 3600
            return {"day": t // 86400, "m": t % 86400 // 60, **{k: np.array(j[k], float) for k in "ohlcv"}}
        return self._keep(f"min.{s}", 60, 1200, load)

    def _who(self, s, table, day):
        """Khối ngoại hoặc tự doanh mua bán ròng 20 phiên gần nhất, tỷ đồng."""
        def load():
            j = mk.fetch(f"{FINFO}/{table}?q=code:{s}&sort={day}:desc&size=20&fields={day},netVal", 12)
            rows = [[r[day], round(float(r["netVal"]) / 1e9, 2)] for r in j["data"]][::-1]
            if not rows:
                raise mk.NotFound()
            return rows
        return self.info._keep(f"{table}.{s}", 1800, load)

    # ---------- crypto ----------

    def _book_coin(self, s):
        """Sổ lệnh trong khoảng 1% quanh giá."""
        def load():
            def one(host):
                j = mk.fetch(f"https://{host}/api/v3/depth?symbol={s}&limit=1000", 10)
                b, a = ([[float(p), float(q)] for p, q in j[k]] for k in ("bids", "asks"))
                mid = (b[0][0] + a[0][0]) / 2
                return {"bid": sum(q for p, q in b if p >= mid * 0.99), "ask": sum(q for p, q in a if p <= mid * 1.01)}
            return mk.first(lambda: one("data-api.binance.vision"), lambda: one("api.binance.com"))
        return self._keep(f"book.{s}", 15, 15, load, "crypto")

    def _day_coin(self, s):
        """24 giờ qua theo nến 5 phút, Binance ghi sẵn khối lượng mua chủ động."""
        def load():
            def one(host):
                r = mk.fetch(f"https://{host}/api/v3/klines?symbol={s}&interval=5m&limit=288", 12)
                v, b, c, t = ([float(x[k]) for x in r] for k in (5, 9, 4, 0))
                net = np.cumsum([(2 * y - x) * p / 1e6 for x, y, p in zip(v, b, c)])
                return {"t": [datetime.fromtimestamp(x / 1000, timezone.utc).astimezone(mk.VN_TZ).strftime("%H:%M") for x in t], "price": c, "net": [round(float(x), 3) for x in net], "size": None, "unit": "triệu USDT",
                        "buy": sum(b), "sell": sum(v) - sum(b), "to": None}
            return mk.first(lambda: one("data-api.binance.vision"), lambda: one("api.binance.com"))
        return self._keep(f"day.{s}", 60, 60, load, "crypto")

    # ---------- vùng giá ----------

    @staticmethod
    def profile(h, l, c, v, tick, days):
        """Chia khối lượng theo mức giá: nơi giao dịch nhiều nhất và khoảng giá chứa 70% khối lượng."""
        lo, hi = float(l.min()), float(h.max())
        if hi <= lo or v.sum() <= 0:
            return None
        step = max((hi - lo) / BINS, tick)
        n = int(np.ceil((hi - lo) / step)) or 1
        a, b = np.clip(((l - lo) / step).astype(int), 0, n - 1), np.clip(((h - lo) / step - 1e-9).astype(int), 0, n - 1)
        b, d = np.maximum(a, b), np.zeros(n + 1)
        share = v / (b - a + 1)
        np.add.at(d, a, share)
        np.add.at(d, b + 1, -share)
        x = np.maximum(np.cumsum(d)[:-1], 0)
        k = i = j = int(np.argmax(x))
        while x[i:j + 1].sum() < 0.7 * x.sum():
            left, right = x[i - 1] if i > 0 else -1, x[j + 1] if j < n - 1 else -1
            if left >= right:
                i -= 1
            else:
                j += 1
        at = lambda q: lo + q * step
        return {"lo": lo, "step": step, "bins": [round(float(q), 3) for q in x / x.max()], "poc": at(k + 0.5), "va": [at(i), at(j + 1)], "vwap": float(((h + l + c) / 3 * v).sum() / v.sum()), "days": days}

    # ---------- ghép lại ----------

    def read(self, sv, market, symbol):
        sg = sv.signal(market, symbol, "1d")
        b, i = sg["bars"], sg["i"]
        vn, q = market == "vn", self.mk.quotes(market, [symbol]).get(symbol) or {}
        px = q.get("price") or b["c"][-1]
        jobs = {"now": self._now_vn, "ticks": self._ticks, "min": self._minutes, "foreign": lambda s: self._who(s, "foreigns", "tradingDate"), "own": lambda s: self._who(s, "proprietary_trading", "date")} if vn else \
            {"book": self._book_coin, "ticks": self._day_coin, "hours": lambda s: self._hours(s)}
        got = {k: f.result() for k, f in {k: self.pool.submit(self._safe, f, symbol) for k, f in jobs.items()}.items()}
        out = {"symbol": symbol, "market": market, "day": b["d"][i] if i >= 0 else None, "price": px, "ticks": got.get("ticks")}
        look = slice(max(0, i - 399), i + 1)
        A = [np.array(b[k][look], float) for k in "ohlcv"] if i >= 0 else None
        ready = A is not None and len(A[0]) >= 30
        g = candles.gauges(*A) if ready else None
        val = float(np.mean(A[3][-20:] * A[4][-20:])) * (1000 if vn else 1) if ready else 0
        out["thin"] = bool(vn and val < RICH)
        out["now"] = self._now(market, got, q, val, b)
        out["days"] = self._days(market, symbol, g, got, val, b, i) if ready else []
        out["profile"] = self._zone(market, got, q, px)
        out["pace"] = self._pace(got.get("min")) if vn else None
        out["candles"] = self._candles(market, symbol, b, i, A) if ready else None
        out["verdict"] = self._verdict(out)
        out["last"] = self._last(b, i, got.get("now") if vn else None, vn)
        return out

    @staticmethod
    def _last(b, i, n, vn, count=16):
        """Các cây nến cuối để vẽ phóng to, kèm cây đang chạy nếu có."""
        if i < 1:
            return None
        k0, avg = max(0, i + 1 - count), float(np.mean(b["v"][max(0, i - 19):i + 1])) or 1.0
        out = {k: list(b[k][k0:i + 1]) for k in "dohlcv"}
        x = n and n["row"]
        if vn and x and x[7] and n["day"] and n["day"] > b["d"][i]:
            for k, v in zip("dohlcv", (n["day"], x[4] or x[0], x[5] or x[0], x[6] or x[0], x[0], x[7])):
                out[k].append(v)
        elif not vn and i + 1 < len(b["c"]):
            for k in "dohlcv":
                out[k].append(b[k][-1])
        out["r"] = [round(v / avg, 2) for v in out["v"]]
        out["open"] = len(out["c"]) > i + 1 - k0
        return out

    @staticmethod
    def _safe(f, s):
        try:
            return f(s)
        except (mk.Offline, mk.NotFound):
            return None

    def _hours(self, s):
        for tf, n in (("1h", 480), ("4h", 120)):
            try:
                b = self.mk.bars("crypto", s, tf)
                return {k: np.array(b[k][-n:], float) for k in "hlcv"}
            except (mk.Offline, mk.NotFound):
                continue

    def _now(self, market, got, q, val, b):
        """Phiên đang chạy hoặc phiên vừa xong: bên nào chủ động hơn."""
        if market == "crypto":
            d, k = got.get("ticks"), got.get("book")
            if not d or d["buy"] + d["sell"] <= 0:
                return None
            net = (d["buy"] - d["sell"]) / (d["buy"] + d["sell"])
            past = [(2 * x - v) / v for x, v in zip(b.get("b", [])[-121:-1], b["v"][-121:-1]) if v > 0]
            band = np.percentile(past, (10, 25, 50, 75, 90)).tolist() if len(past) >= 40 else [-0.06, -0.03, -0.005, 0.02, 0.045]
            return self._side({"buy": d["buy"], "sell": d["sell"], "bid": k and k["bid"], "ask": k and k["ask"], "levels": None, "day": None, "change": q["price"] / q["ref"] - 1 if q.get("ref") else None, "foreign": None, "case": None}, net, band)
        n = got.get("now")
        x = n and n["row"]
        if not x or not x[7]:
            return None
        buy, sell = x[9], x[10]
        if buy is None and got.get("ticks"):   # nguồn dự phòng không có tổng thì cộng từ từng lần khớp
            size = got["ticks"]["size"]
            buy, sell = sum(z["buy"] for z in size) * 1e6 / x[0], sum(z["sell"] for z in size) * 1e6 / x[0]
        out = {"buy": buy, "sell": sell, "bid": x[12] or None, "ask": x[13] or None, "levels": {"bids": n["bids"], "asks": n["asks"]}, "day": n["day"], "change": x[0] / x[1] - 1, "foreign": x[11], "value": x[8], "vol": x[7], "case": None}
        if not buy and not sell:
            return self._side(out, None, None)
        net = (buy - sell) / (buy + sell)
        out["case"] = self.nen.case(out["change"], net)
        return self._side(out, net, self.nen.usual(val / 1e9))

    @staticmethod
    def _side(out, net, band):
        if net is None:
            return {**out, "net": None, "lean": 0, "band": None}
        lo, a, mid, c, hi = band
        lean = (net - mid) / max(hi - mid, 1e-9) if net >= mid else (net - mid) / max(mid - lo, 1e-9)
        return {**out, "net": round(net, 3), "lean": round(max(-1.0, min(1.0, lean)), 2), "band": [round((1 + a) / 2, 3), round((1 + mid) / 2, 3), round((1 + c) / 2, 3)],
                "level": "cao hơn hẳn" if net > hi else "cao hơn" if net > c else "thấp hơn hẳn" if net < lo else "thấp hơn" if net < a else "trong khoảng"}

    def _days(self, market, symbol, g, got, val, b, i):
        """Các thước đo trên nhiều phiên. lean: −1 nghiêng hẳn về bên bán, 1 nghiêng hẳn về bên mua."""
        at = lambda k: float(g[k][-1])
        rows, vn = [], market == "vn"
        known = lambda k, v: {**self.nen.gauge(k, v), **({} if vn else {"edge": None, "t": None})}
        cmf, mfi, ud, gom, xa, vw = at("cmf20"), at("mfi14"), at("ud20"), at("gom"), at("xa"), at("vw20")
        sp = lambda x, d=0: fmt.signed(x * 100, d) + "%"
        rows.append({"id": "cmf", "name": "Đóng cửa gần giá cao hay giá thấp", "sub": "CMF 20 phiên", "value": fmt.signed(cmf, 2), **known("cmf20", cmf),
                     "text": "Hay đóng cửa gần giá cao nhất phiên khi khối lượng lớn." if cmf > 0.05 else "Hay đóng cửa gần giá thấp nhất phiên khi khối lượng lớn." if cmf < -0.05 else "Đóng cửa ở giữa biên độ, chưa bên nào giữ được cuối phiên."})
        rows.append({"id": "mfi", "name": "Tiền vào so với tiền ra", "sub": "MFI 14 phiên", "value": f"{fmt.num(mfi * 100)}/100", **known("mfi14", mfi),
                     "text": f"{fmt.pct(mfi, 0)} giá trị giao dịch rơi vào những phiên giá đi lên. Mức thường thấy là 53%."})
        k = known("ud20", ud)
        rows.append({"id": "ud", "name": "Khối lượng phiên tăng trừ phiên giảm", "sub": "20 phiên", "value": sp(ud), **k,
                     "text": "Phiên tăng hút khối lượng hơn mức thường thấy." if k["lean"] > 0.15 else "Phiên giảm có khối lượng lớn hơn phiên tăng." if ud < -0.03 else "Phiên tăng hút ít khối lượng hơn mức thường thấy." if k["lean"] < -0.15 else "Gần như mức thường thấy của một mã bất kỳ."})
        rows.append({"id": "acc", "name": "Phiên gom và phiên xả", "sub": "25 phiên", "value": f"{fmt.num(gom)} và {fmt.num(xa)}", **known("acc25", gom - xa),
                     "text": "Phiên gom là giá tăng kèm khối lượng lớn hơn hôm trước, phiên xả thì ngược lại."})
        P = lambda x: fmt.price(market, x)
        if at("vwap20") > 0:
            rows.append({"id": "vwap", "name": "Giá so với giá vốn trung bình", "sub": f"20 phiên, {P(at('vwap20'))}", "value": sp(vw, 1), **known("vw20", vw),
                         "text": f"Người mua trong 20 phiên qua đang {'lãi' if vw >= 0 else 'lỗ'} trung bình {fmt.pct(abs(vw))}."})
        act = [[d, x, v - x] for d, x, v in zip(b["d"][i - 19:i + 1], b["b"][i - 19:i + 1], b["v"][i - 19:i + 1])] if b.get("b") and i >= 19 else self.board.active(symbol) if vn else []
        if len(act) >= 5:
            x, y = sum(r[1] for r in act), sum(r[2] for r in act)
            net = (x - y) / max(x + y, 1e-9)
            lo, _, mid, _, hi = self.nen.j["active"]["twenty"] if vn else (-0.03, -0.015, -0.004, 0.008, 0.02)
            c = self.nen.j["active"]["cases"]["long_sell" if net <= -0.2 else "long_buy"]["5"] if vn and (net <= -0.2 or net >= 0.05) and len(act) >= 15 else None
            rows.append({"id": "active", "name": "Mua trừ bán chủ động", "sub": f"{len(act)} phiên", "value": sp(net, 0 if vn else 1), "lean": round(max(-1, min(1, (net - mid) / ((hi - mid) if net >= mid else (mid - lo)))), 2), "edge": c and c["edge"], "t": c and c["t"],
                         "text": f"Thường ngày bên bán chủ động nhỉnh hơn, mức giữa là {sp(mid, 0 if vn else 1)}."})
        turn = val / 1e9
        for key, name, scale in (("foreign", "Khối ngoại", 0.1), ("own", "Tự doanh công ty chứng khoán", 0.05)):
            r = got.get(key)
            if r:
                s = sum(v for _, v in r)
                share = s / max(turn * len(r), 1e-6)
                rows.append({"id": key, "name": name, "sub": f"{len(r)} phiên, tới {r[-1][0][8:]}/{r[-1][0][5:7]}", "value": f"{way(s)} {bn(s)}", "lean": round(max(-1, min(1, share / scale)), 2), "edge": None, "t": None, "path": [v for _, v in r],
                             "text": (f"Bằng {fmt.pct(abs(share), 1 if abs(share) < 0.095 else 0)} giá trị giao dịch. " if abs(share) >= 0.001 else "Gần như không đáng kể so với giá trị giao dịch. ") + ("Quá khứ chưa cho thấy điều này báo trước giá." if key == "foreign" else "Chưa có số liệu để kiểm chứng ảnh hưởng.")})
        return rows

    def _zone(self, market, got, q, px):
        tick = mk.tick_of(market, q.get("board") or "HOSE", "XXX", px)
        if market == "crypto":
            h = got.get("hours")
            return h and self.profile(h["h"], h["l"], h["c"], h["v"], tick, 20)
        m = got.get("min")
        if m is None:
            return None
        days = np.unique(m["day"])[-SPAN:]
        k = m["day"] >= days[0]
        return self.profile(m["h"][k], m["l"][k], m["c"][k], m["v"][k], tick, len(days))

    @staticmethod
    def _pace(m):
        """Khối lượng tới giờ này so với cùng giờ của các phiên trước."""
        if m is None:
            return None
        days = np.unique(m["day"])
        if len(days) < 8:
            return None
        last = m["m"][m["day"] == days[-1]].max()
        cum = [m["v"][(m["day"] == d) & (m["m"] <= last)].sum() for d in days[-21:]]
        base = float(np.mean(cum[:-1]))
        return {"ratio": round(float(cum[-1]) / base, 2), "at": f"{last // 60:02d}:{last % 60:02d}", "days": len(cum) - 1} if base > 0 else None

    def _candles(self, market, symbol, b, i, A):
        hit, n, P = candles.detect(*A), len(A[0]), lambda x: fmt.price(market, x)
        o, h, l, c, v = A
        first, found = i + 1 - n, []
        for ago in range(5):
            t = n - 1 - ago
            for k in (k for k in candles.PATTERNS if hit[k][t] and all(f["id"] != k for f in found)):   # mẫu lặp lại thì chỉ giữ lần gần nhất
                x = self.nen.pattern(k)
                span = slice(max(0, t + 1 - min(x["n"], 3)), t + 1)
                hi, lo, after, state = float(h[span].max()), float(l[span].min()), c[t + 1:], ""
                if x["side"]:
                    yes, no = (after > hi, after < lo) if x["side"] > 0 else (after < lo, after > hi)
                    fy, fn = (int(np.argmax(z)) if z.any() else 99 for z in (yes, no))
                    state = "" if fy == fn else "Đã xác nhận" if fy < fn else "Đã hỏng"
                    x["confirm"] = f"đóng cửa {'trên' if x['side'] > 0 else 'dưới'} {P(hi if x['side'] > 0 else lo)}"
                    x["fail"] = f"đóng cửa {'dưới' if x['side'] > 0 else 'trên'} {P(lo if x['side'] > 0 else hi)}"
                if market == "crypto":
                    x.update(stat=None, say=None, kind=None)
                found.append({**x, "day": b["d"][first + t], "ago": ago, "state": state})
        out = {"found": found, "score": None, "note": None}
        if market == "crypto":
            out["note"] = "Tỷ lệ kiểm chứng và điểm nến được học từ cổ phiếu Việt Nam nên không dùng cho crypto."
            return out
        if float(np.mean(c[-20:] * v[-20:])) * 1000 < RICH:
            out["note"] = "Mã này giao dịch dưới 1 tỷ đồng mỗi phiên. Vài lệnh nhỏ cũng đủ làm méo cây nến nên không chấm điểm."
            return out
        if n < 65:
            out["note"] = f"Mới có {n} phiên giá, cần 65 phiên để chấm điểm nến."
            return out
        x, row = candles.features(*A)[-1], self.board.row(symbol) or {}
        same = row.get("day") == b["d"][i] and row.get("nen") is not None
        rank = row["nen"] if same else self._nen("điểm", x, lambda: self.nen.place(float(self.nen.raw(x[None])[0])))
        one, ml = self.nen.meaning(rank), self.ml.table()
        r = (ml.get("rows") or {}).get(symbol)
        out["score"] = {"rank": rank, "n": len(self.board.Xn) if same else None, **one, "why": self._nen("vì sao", x, lambda: self.nen.why(x, self.board.X)) if self.board.X is not None else None,
                        "timing": self.nen.timing(rank, (r["rank"] - 0.5) / ml["n"]) if r else None}
        return out

    def _verdict(self, d):
        """Gộp thành một câu: bên nào đang mạnh hơn. Đây là mô tả hiện tại, không phải dự báo."""
        rows = [r for r in d["days"] if r["id"] not in ("foreign", "own")]
        lean = [r["lean"] for r in rows]
        now = d["now"] and d["now"]["net"] is not None
        if not lean and not now:
            return None
        s = (float(np.mean(lean)) if lean else 0) * (0.6 if now else 1) + (d["now"]["lean"] * (0.4 if lean else 1) if now else 0)
        votes = lean + ([d["now"]["lean"]] if now else [])
        up, down = sum(x > 0.15 for x in votes), sum(x < -0.15 for x in votes)
        key = "buy" if s >= 0.22 else "sell" if s <= -0.22 else "even"
        text = f"{down if key == 'sell' else up} trong {len(votes)} thước đo nghiêng về bên {'bán' if key == 'sell' else 'mua'}" + (f", {up if key == 'sell' else down} nghiêng về bên {'mua' if key == 'sell' else 'bán'}." if (up if key == "sell" else down) else ".")
        return {"key": key, "score": round(s, 2), "title": {"buy": "Bên mua đang mạnh hơn", "sell": "Bên bán đang mạnh hơn", "even": "Hai bên đang giằng co"}[key], "text": text}

    # ---------- cho bot ngôn ngữ ----------

    def lines(self, sv, market, symbol):
        """Bản chữ gọn cho hội đồng và trợ lý."""
        try:
            d = self.read(sv, market, symbol)
        except (mk.Offline, mk.NotFound):
            return []
        P, out, n, z, c = (lambda x: fmt.price(market, x)), [], d["now"], d["profile"], d["candles"]
        if d["verdict"]:
            out.append(f"Tóm tắt sức mua bán: {d['verdict']['title'].lower()}. {d['verdict']['text']}")
        if n and n["net"] is not None:
            share = (1 + n["net"]) / 2
            out.append(f"{'24 giờ qua' if market == 'crypto' else 'Phiên gần nhất'}: mua chủ động {fmt.pct(share, 0)}, bán chủ động {fmt.pct(1 - share, 0)}. Thường ngày mua chủ động từ {fmt.pct(n['band'][0], 0)} đến {fmt.pct(n['band'][2], 0)}.")
            if n["case"]:
                out.append(n["case"]["text"])
        if n and n["bid"] and n["ask"]:
            out.append(f"Sổ lệnh quanh giá: chờ mua {fmt.num(n['bid'])}, chờ bán {fmt.num(n['ask'])}." if market == "vn" else f"Sổ lệnh trong 1% quanh giá: chờ mua bằng {fmt.num(n['bid'] / n['ask'], 2)} lần chờ bán.")
        t = d["ticks"]
        if t and t["size"] and (t["size"][0]["nb"] or t["size"][0]["ns"]):
            x = t["size"][0]
            out.append(f"Lệnh từ 1 tỷ đồng trong phiên: mua chủ động {x['nb']} lệnh, {fmt.num(x['buy'], 1)} tỷ; bán chủ động {x['ns']} lệnh, {fmt.num(x['sell'], 1)} tỷ.")
        if d["pace"]:
            out.append(f"Khối lượng tới {d['pace']['at']} bằng {fmt.num(d['pace']['ratio'], 1)} lần cùng giờ của {d['pace']['days']} phiên trước.")
        for r in d["days"]:
            tail = f" Những lần ở mức này, 5 phiên sau {'hơn' if r['edge'] > 0 else 'kém'} trung bình thị trường {fmt.pct(abs(r['edge']))}." if r["edge"] and abs(r["t"]) >= 2 else ""
            out.append(f"{r['name']} ({r['sub']}): {r['value']}. {r['text']}{tail}")
        if z:
            px = d["price"]
            out.append(f"Vùng giá giao dịch nhiều nhất trong {z['days']} phiên: quanh {P(z['poc'])}. 70% khối lượng nằm trong {P(z['va'][0])} đến {P(z['va'][1])}, giá đang ở {'trên' if px > z['va'][1] else 'dưới' if px < z['va'][0] else 'trong'} vùng này.")
        if c:
            for x in c["found"][:4]:
                out.append(f"Mẫu nến {x['name']}, {'phiên gần nhất' if not x['ago'] else str(x['ago']) + ' phiên trước'}: {x['look']} Sách nói: {x['book']}" + (f" Thực tế: {x['stat']} {x['say']}" if x["stat"] else "") + (f" Xác nhận khi {x['confirm']}, hỏng khi {x['fail']}." if x["side"] else ""))
            if not c["found"]:
                out.append("Năm phiên gần nhất không có mẫu nến nào.")
            if c["score"]:
                out += self.nen.lines(c["score"]["rank"]) + ([c["score"]["timing"]["text"]] if c["score"]["timing"] else [])
        return out


def marks(b, i, last=250):
    """{ngày: [[tên mẫu nến, phe]]} của các nến đã đóng, để đánh dấu trên biểu đồ. Mẫu chỉ nói về khối lượng và biên độ thì không vẽ dấu."""
    n = min(i + 1, last + 60)
    if n < 30:
        return {}
    hit = candles.detect(*[b[k][i + 1 - n:i + 1] for k in "ohlcv"])
    out = {}
    for k in candles.PATTERNS:
        for t in np.where(hit[k][-last:])[0]:
            out.setdefault(b["d"][i + 1 - min(last, n) + int(t)], []).append([candles.PATTERNS[k][0], 0 if k in QUIET else candles.PATTERNS[k][1]])
    return out


def money_flow(b, i):
    """Hai đường dòng tiền cho khung dưới của biểu đồ, bỏ trống ở nến chưa đóng."""
    if i < 20:
        return {"cmf": [None] * len(b["c"]), "mfi": [None] * len(b["c"])}
    g = candles.gauges(*[b[k][:i + 1] for k in "ohlcv"])
    rest = [None] * (len(b["c"]) - i - 1)
    clean = lambda x, d: [None if not np.isfinite(v) else round(float(v), d) for v in x] + rest
    return {"cmf": clean(g["cmf20"], 3), "mfi": clean(g["mfi14"] * 100, 1)}
