"""Thử chiến lược của người dùng trên lịch sử: chọn điều kiện mua bán, chạy lại từng phiên trên mọi mã đủ thanh khoản, trừ phí và thuế.

Tín hiệu tính ở giá đóng cửa, mua ở giá mở cửa phiên sau. Mua xong phải chờ T+2 mới bán được. Giá mở cửa kịch trần thì không mua được.
So với hai mốc: giữ đều mọi mã cùng nhóm, và chọn mã ngẫu nhiên với đúng cách thoát lệnh đó.
"""
from __future__ import annotations

import os
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from . import candles
from . import market as mk

YEARS = 10
OLD = 10 * 86400         # lịch sử dài cũ hơn 10 ngày thì tải lại
# mã điều kiện: (tên, [(tham số, giá trị sẵn, thấp nhất, cao nhất, đơn vị)])
CONDS = {
    "above": ("Giá nằm trên MA", [("n", 50, 5, 250, "phiên")]), "below": ("Giá nằm dưới MA", [("n", 50, 5, 250, "phiên")]),
    "up": ("Giá vừa cắt lên MA", [("n", 20, 5, 250, "phiên")]), "down": ("Giá vừa cắt xuống MA", [("n", 20, 5, 250, "phiên")]),
    "order": ("MA50 nằm trên MA200", []), "rsi_low": ("RSI 14 thấp hơn", [("v", 30, 5, 95, "")]), "rsi_high": ("RSI 14 cao hơn", [("v", 70, 5, 95, "")]),
    "high": ("Đóng cửa vượt đỉnh", [("n", 20, 5, 250, "phiên")]), "low": ("Đóng cửa thủng đáy", [("n", 20, 5, 250, "phiên")]),
    "drop": ("Đã giảm ít nhất", [("v", 10, 1, 60, "%"), ("n", 10, 1, 120, "phiên")]), "rise": ("Đã tăng ít nhất", [("v", 10, 1, 200, "%"), ("n", 20, 1, 250, "phiên")]),
    "vol": ("Khối lượng ít nhất, so với TB20", [("v", 1.5, 0.5, 10, "lần")]), "dry": ("Khối lượng tối đa, so với TB20", [("v", 0.6, 0.1, 2, "lần")]),
    "macd": ("MACD vừa cắt lên đường tín hiệu", []), "near": ("Cách đỉnh 1 năm không quá", [("v", 10, 1, 60, "%")]),
    "candle": ("Vừa có mẫu nến", [("p", "hammer", None, None, "")]), "market": ("VN-Index nằm trên MA", [("n", 200, 10, 250, "phiên")]),
}
SAMPLES = (
    {"name": "Vượt đỉnh có khối lượng", "buy": [{"k": "high", "n": 60}, {"k": "vol", "v": 1.5}, {"k": "market", "n": 200}], "sell": [{"k": "down", "n": 20}], "stop": 8, "take": 0, "trail": 0, "hold": 60, "slots": 10, "liq": 5, "pick": "strong", "years": 10},
    {"name": "Bắt đáy khi RSI thấp", "buy": [{"k": "rsi_low", "v": 30}, {"k": "above", "n": 200}], "sell": [{"k": "rsi_high", "v": 55}], "stop": 10, "take": 0, "trail": 0, "hold": 20, "slots": 10, "liq": 5, "pick": "liquid", "years": 10},
    {"name": "Theo xu hướng MA", "buy": [{"k": "order"}, {"k": "up", "n": 20}], "sell": [{"k": "below", "n": 50}], "stop": 10, "take": 0, "trail": 15, "hold": 0, "slots": 10, "liq": 5, "pick": "strong", "years": 10},
    {"name": "Cạn cung gần đỉnh", "buy": [{"k": "near", "v": 10}, {"k": "dry", "v": 0.6}, {"k": "above", "n": 50}], "sell": [], "stop": 7, "take": 20, "trail": 0, "hold": 30, "slots": 10, "liq": 5, "pick": "strong", "years": 10},
)


# ---------- tính chỉ báo trên cả bảng (phiên, mã), ô trống là chưa niêm yết ----------

FULL = 0.9        # thiếu vài phiên không khớp lệnh vẫn tính, thiếu hơn một phần mười thì coi như chưa đủ lịch sử


def mean(x, n):
    """Trung bình n phiên gần nhất, gần đủ n phiên mới có số."""
    ok = np.isfinite(x)
    s, k = np.cumsum(np.where(ok, x, 0.0), 0), np.cumsum(ok, 0)
    s[n:], k[n:] = s[n:] - s[:-n].copy(), k[n:] - k[:-n].copy()
    out = np.where(k >= max(1, np.ceil(n * FULL)), s / np.maximum(k, 1), np.nan)
    out[:n - 1] = np.nan
    return out


def smooth(x, a, first):
    """Trung bình mũ hệ số a, khởi đầu bằng trung bình first phiên đầu của từng mã."""
    out, run, got, tot = np.full(x.shape, np.nan), np.full(x.shape[1], np.nan), np.zeros(x.shape[1]), np.zeros(x.shape[1])
    for t in range(len(x)):
        v, ok = x[t], np.isfinite(x[t])
        live = np.isfinite(run)
        run = np.where(live & ok, run + a * (np.where(ok, v, 0) - np.where(live, run, 0)), run)
        fresh = ok & ~live
        got, tot = got + fresh, tot + np.where(fresh, v, 0)
        run = np.where(fresh & (got >= first), tot / np.maximum(got, 1), run)
        out[t] = run
    return out


def extreme(x, n, top=True):
    """Cao nhất hoặc thấp nhất của n phiên TRƯỚC phiên đang xét."""
    pad, f = np.full((1, x.shape[1]), np.nan), np.fmax if top else np.fmin
    y, span = np.concatenate([pad, x[:-1]]), 1
    while span * 2 <= n:                       # gộp đôi dần nên cửa sổ dài vẫn nhanh
        z = y.copy()
        z[span:] = f(y[span:], y[:-span])
        y, span = z, span * 2
    if span < n:
        k, z = n - span, y.copy()
        z[k:] = f(y[k:], y[:-k])
        y = z
    ok = np.cumsum(np.concatenate([np.zeros((1, x.shape[1])), np.isfinite(x[:-1])]), 0)
    ok[n:] = ok[n:] - ok[:-n].copy()
    y[:n] = np.nan
    return np.where(ok >= np.ceil(n * FULL), y, np.nan)


def back(x, n):
    out = np.full(x.shape, np.nan)
    out[n:] = x[n:] / x[:-n] - 1
    return out


class Sheet:
    """Bảng giá đang thử, chỉ báo nào dùng tới mới tính."""

    def __init__(self, dates, A, index):
        self.dates, self.A, self.memo = dates, A, {}
        at, last, px = dict(zip(index["d"], index["c"])), np.nan, []
        for d in dates:
            last = at.get(d, last)
            px.append(last)
        self.index = np.array(px, float)[:, None]

    def get(self, key, f):
        if key not in self.memo:
            self.memo[key] = f()
        return self.memo[key]

    def ma(self, n):
        return self.get(("ma", n), lambda: mean(self.A["c"], n))

    def rsi(self):
        def f():
            d = np.full(self.A["c"].shape, np.nan)
            d[1:] = self.A["c"][1:] - self.A["c"][:-1]
            up, dn = smooth(np.where(np.isfinite(d), np.maximum(d, 0), np.nan), 1 / 14, 14), smooth(np.where(np.isfinite(d), np.maximum(-d, 0), np.nan), 1 / 14, 14)
            return 100 - 100 / (1 + up / np.maximum(dn, 1e-12))
        return self.get("rsi", f)

    def mask(self, x):
        """Bảng đúng/sai của một điều kiện ở giá đóng cửa từng phiên."""
        c, v, k, n = self.A["c"], self.A["v"], x["k"], int(x.get("n") or 20)
        q = float(x["v"]) if isinstance(x.get("v"), (int, float)) else 0.0
        with np.errstate(invalid="ignore", divide="ignore"):
            if k in ("above", "below"):
                return c > self.ma(n) if k == "above" else c < self.ma(n)
            if k in ("up", "down"):
                m = self.ma(n)
                now, was = (c > m, c[:-1] <= m[:-1]) if k == "up" else (c < m, c[:-1] >= m[:-1])
                return now & np.concatenate([np.zeros((1, c.shape[1]), bool), was])
            if k == "order":
                return self.ma(50) > self.ma(200)
            if k in ("rsi_low", "rsi_high"):
                return self.rsi() < q if k == "rsi_low" else self.rsi() > q
            if k == "high":
                return c > self.get(("hi", n), lambda: extreme(self.A["h"], n))
            if k == "low":
                return c < self.get(("lo", n), lambda: extreme(self.A["l"], n, False))
            if k in ("drop", "rise"):
                r = self.get(("r", n), lambda: back(c, n))
                return r <= -q / 100 if k == "drop" else r >= q / 100
            if k in ("vol", "dry"):
                r = v / self.get("v20", lambda: mean(v, 20))
                return r >= q if k == "vol" else (r <= q) & (v > 0)
            if k == "macd":
                def f():
                    m = smooth(c, 2 / 13, 12) - smooth(c, 2 / 27, 26)
                    return m - smooth(m, 2 / 10, 9)
                h = self.get("macd", f)
                return (h > 0) & np.concatenate([np.zeros((1, c.shape[1]), bool), h[:-1] <= 0])
            if k == "near":
                return c >= self.get(("hi", 250), lambda: extreme(self.A["h"], 250)) * (1 - q / 100)
            if k == "market":
                return np.broadcast_to(self.index > self.get(("ix", n), lambda: mean(self.index, n)), c.shape)
            if k == "candle":
                return self.candle(str(x.get("p") or "hammer"))
        raise ValueError(k)

    def candle(self, p):
        def f():
            out = np.zeros(self.A["c"].shape, bool)
            for j in range(out.shape[1]):
                t = np.where(np.isfinite(self.A["c"][:, j]) & (self.A["v"][:, j] > 0))[0]
                if len(t) > 40:
                    out[t, j] = candles.detect(*(self.A[k][t, j] for k in "ohlcv"))[p]
            return out
        return self.get(("nen", p), f)


# ---------- chạy lại từng phiên ----------

def edges(last):
    """Giá trần và giá sàn của phiên, làm tròn theo bước giá như sàn HOSE."""
    tick = np.where(last < 10, 0.01, np.where(last < 50, 0.05, 0.1))
    return np.floor(last * 1.07 / tick + 1e-6) * tick, np.ceil(last * 0.93 / tick - 1e-6) * tick


def run(S, want, leave, x, cost, start, rng=None):
    """Danh mục tối đa x['slots'] mã, mỗi mã một phần đều nhau. want, leave: bảng tín hiệu mua, bán."""
    O, H, L, C = (S.A[k] for k in "ohlc")
    T, N = C.shape
    fb, fs, slots = cost[0], cost[1] + cost[2], int(x["slots"])
    stop, take, trail, hold = x["stop"] / 100, x["take"] / 100, x["trail"] / 100, int(x["hold"])
    order = S.order
    cash, pos, curve, trades = 1.0, {}, np.ones(T - start), []
    last = np.full(N, np.nan)
    for t in range(start, T):
        o, h, l, c = O[t], H[t], L[t], C[t]
        top, low = edges(last)
        for j in list(pos):
            p = pos[j]
            if not np.isfinite(c[j]):
                continue
            p["n"] += 1
            px, line = None, max(p["px"] * (1 - stop) if stop else 0, p["top"] * (1 - trail) if trail else 0)
            if p["n"] == 2:                     # hàng về trưa T+2, chỉ kịp bán lúc đóng cửa
                if p["out"] or (line and c[j] <= line):
                    px = c[j]
            elif p["n"] > 2:
                if p["out"]:
                    px = o[j]
                else:
                    if line and l[j] <= line:
                        px = min(o[j], line)
                    elif take and h[j] >= p["px"] * (1 + take):
                        px = max(o[j], p["px"] * (1 + take))
            if px is not None and not (np.isfinite(low[j]) and px <= low[j] + 1e-9):     # kịch sàn thì không ai mua
                got = p["q"] * px * 0.999 * (1 - fs)
                cash += got
                trades.append((j, p["t"], t, got / p["paid"] - 1, p["n"]))
                del pos[j]
                continue
            p["top"] = max(p["top"], h[j])
            if leave[t, j] or (hold and p["n"] >= hold - 1):
                p["out"] = True
        if t > start and len(pos) < slots:
            pick = np.where(want[t - 1] & np.isfinite(o) & np.isfinite(last) & (o < top - 1e-9))[0]
            if len(pick):
                pick = pick[np.argsort(rng.random(len(pick)) if rng is not None else -order[t - 1, pick])]
                worth = cash + sum(p["q"] * (last[j] if np.isfinite(last[j]) else p["px"]) for j, p in pos.items())
                for j in pick:
                    if len(pos) >= slots:
                        break
                    if j in pos:
                        continue
                    pay = min(worth / slots, cash)
                    if pay < worth / slots * 0.25:
                        break
                    px = o[j] * 1.001
                    pos[j] = {"q": pay / (px * (1 + fb)), "px": px, "paid": pay, "top": h[j], "t": t, "n": 0, "out": False}
                    cash -= pay
        last = np.where(np.isfinite(c), c, last)
        curve[t - start] = cash + sum(p["q"] * last[j] for j, p in pos.items())
    return curve, trades, pos


def score(curve, dates):
    n = len(curve)
    top = np.maximum.accumulate(curve)
    return {"total": float(curve[-1] - 1), "cagr": float(curve[-1] ** (250 / max(n, 60)) - 1) if curve[-1] > 0 else -1.0, "dd": float((curve / top - 1).min())}


class Past:
    """Kho lịch sử dài của mọi mã, nặng nên cả phần mềm chỉ giữ một bản."""

    def __init__(self, market, board, path):
        self.mk, self.board, self.path = market, board, path
        self.busy, self.step, self.error, self.lock, self.deep = False, "", None, threading.Lock(), None

    def load(self):
        if self.deep is None and self.path.exists():
            try:
                with np.load(self.path, allow_pickle=False) as z:
                    self.deep = {"dates": [str(d) for d in z["dates"]], "names": [str(s) for s in z["names"]], "A": {k: z[k].astype(np.float64) for k in "ohlcv"}, "at": float(z["at"])}
            except (OSError, KeyError, ValueError, EOFError, mk.zlib.error):
                self.deep = None
        return self.deep

    def status(self):
        d = self.load()
        return {"busy": self.busy, "step": self.step, "error": self.error, "ready": bool(d), "names": len(d["names"]) if d else 0, "from": d["dates"][0] if d else None, "to": d["dates"][-1] if d else None, "old": bool(d) and time.time() - d["at"] > OLD}

    def fetch(self):
        with self.lock:
            if self.busy:
                return self.status()
            self.busy, self.error, self.step = True, None, "Đang chuẩn bị"
        threading.Thread(target=self._fetch, daemon=True).start()
        return self.status()

    def _fetch(self):
        try:
            st = self.board.store
            val = st.value() if st.dates else None
            names = [s for j, s in enumerate(st.names) if val[j] >= 1e9] if st.dates else []
            names = sorted(set(names) | self.board.core)
            if len(names) < 30:
                raise mk.Offline("chưa có danh sách mã")
            ix, got, done = self.mk.index("vn"), {}, [0]
            dates = ix["d"][:mk.last_closed("vn", "1d", ix) + 1][-YEARS * 250:]      # phiên đang chạy chưa tính

            def one(s):
                for k in range(3):
                    try:
                        got[s] = self.mk.recent(s, int(YEARS * 366))
                        break
                    except mk.NotFound:
                        break
                    except mk.Offline:
                        time.sleep(1.5 * (k + 1))
                done[0] += 1
                self.step = f"Đang tải lịch sử {YEARS} năm, {done[0]}/{len(names)} mã"
            with ThreadPoolExecutor(6) as pool:
                list(pool.map(one, names))
            if len(got) < len(names) * 0.7:
                raise mk.Offline("thiếu nhiều mã")
            names = [s for s in names if s in got]
            row, A = {d: i for i, d in enumerate(dates)}, {k: np.full((len(dates), len(names)), np.nan) for k in "ohlcv"}
            for j, s in enumerate(names):
                b = got[s]
                t = [(i, row[d]) for i, d in enumerate(b["d"]) if d in row and b["v"][i] > 0]
                for k in "ohlcv":
                    A[k][[r for _, r in t], j] = [b[k][i] for i, _ in t]
            tmp = str(self.path) + ".moi.npz"
            np.savez_compressed(tmp, dates=np.array(dates), names=np.array(names), at=np.array(time.time()), **{k: A[k].astype(np.float32) for k in "ohlcv"})
            os.replace(tmp, self.path)
            self.deep = {"dates": dates, "names": names, "A": A, "at": time.time()}
        except (mk.Offline, mk.NotFound):
            self.error = "Chưa tải đủ lịch sử giá. Kiểm tra mạng rồi thử lại."
        except Exception as e:
            traceback.print_exc()
            self.error = f"Phần tải lịch sử gặp lỗi: {type(e).__name__}."
        finally:
            self.busy = False


class Lab:
    """Chiến lược của một người và phần chạy thử trên kho lịch sử dài."""

    def __init__(self, db, market, board, past=None):
        self.db, self.mk, self.board = db, market, board
        self.past = past or Past(market, board, db.path.parent / "lich-su-dai.npz")
        self.load, self.status, self.fetch = self.past.load, self.past.status, self.past.fetch

    # ----- chạy thử -----

    @staticmethod
    def tidy(x):
        """Chỉ nhận điều kiện có trong danh sách và số nằm trong khoảng cho phép."""
        from .service import Bad

        def one(c):
            if not isinstance(c, dict) or c.get("k") not in CONDS:
                raise Bad("Có điều kiện không hợp lệ.")
            out = {"k": c["k"]}
            for name, base, lo, hi, _ in CONDS[c["k"]][1]:
                if name == "p":
                    out["p"] = c.get("p") if c.get("p") in candles.PATTERNS else "hammer"
                    continue
                try:
                    v = float(c.get(name, base))
                except (TypeError, ValueError):
                    raise Bad("Có ô số chưa đúng.")
                if not lo <= v <= hi:
                    raise Bad(f"{CONDS[c['k']][0]}: nhập số từ {lo:g} đến {hi:g}.")
                out[name] = int(v) if name == "n" else v
            return out

        def number(k, base, lo, hi):
            try:
                v = float(x.get(k) if x.get(k) not in (None, "") else base)
            except (TypeError, ValueError):
                raise Bad("Có ô số chưa đúng.")
            return min(hi, max(lo, v))
        buy, sell = [one(c) for c in (x.get("buy") or [])[:6]], [one(c) for c in (x.get("sell") or [])[:4]]
        if not buy:
            raise Bad("Chọn ít nhất một điều kiện mua.")
        out = {"name": str(x.get("name") or "")[:60], "buy": buy, "sell": sell, "stop": number("stop", 0, 0, 60), "take": number("take", 0, 0, 500), "trail": number("trail", 0, 0, 60), "hold": number("hold", 0, 0, 500),
               "slots": int(number("slots", 10, 1, 20)), "liq": number("liq", 5, 1, 500), "pick": x.get("pick") if x.get("pick") in ("strong", "liquid", "weak") else "strong", "years": int(number("years", 10, 2, YEARS))}
        if not (sell or out["stop"] or out["take"] or out["trail"] or out["hold"]):
            raise Bad("Cần ít nhất một cách thoát: điều kiện bán, cắt lỗ, chốt lời hoặc số phiên giữ tối đa.")
        return out

    def _sheet(self, d, liq, pick):
        S = Sheet(d["dates"], d["A"], self.mk.index("vn"))
        with np.errstate(invalid="ignore", divide="ignore"):
            val = mean(np.nan_to_num(S.A["c"] * S.A["v"]), 20) / 1e6       # tỷ đồng mỗi phiên
            S.liquid = (val >= liq) & np.isfinite(S.A["c"])
            S.order = np.nan_to_num(val if pick == "liquid" else back(S.A["c"], 60) if pick == "strong" else -back(S.A["c"], 20), nan=-9.0)
        return S

    def signal(self, S, x):
        want = S.liquid.copy()
        for c in x["buy"]:
            want &= S.mask(c)
        leave = np.zeros(want.shape, bool)
        for c in x["sell"]:
            leave |= S.mask(c)
        return want, leave

    def test(self, raw, conf):
        from .service import Bad
        x, d = self.tidy(raw), self.load()
        if not d:
            raise Bad("Chưa có lịch sử dài. Bấm tải lịch sử trước.")
        S = self._sheet(d, x["liq"], x["pick"])
        want, leave = self.signal(S, x)
        T, start = len(S.dates), max(252, len(S.dates) - x["years"] * 250)
        if T - start < 250:
            raise Bad("Lịch sử còn quá ngắn để thử.")
        cost = (conf["fee_buy"] / 100, conf["fee_sell"] / 100, conf["tax_sell"] / 100)
        curve, trades, pos = run(S, want, leave, x, cost, start)
        dates, ix = S.dates[start:], S.index[start:, 0]
        ix = ix / ix[0]
        C = S.A["c"]
        with np.errstate(invalid="ignore", divide="ignore"):
            r = C[1:] / C[:-1] - 1
            ok = S.liquid[:-1] & np.isfinite(r)
            every = np.where(ok.sum(1) > 0, np.where(ok, np.clip(r, -0.16, 0.16), 0).sum(1) / np.maximum(ok.sum(1), 1), 0.0)
        flat = np.concatenate([[1.0], np.cumprod(1 + every[start:])])
        gains = np.array([g for *_, g, _ in trades]) if trades else np.zeros(0)
        half = len(curve) // 2
        luck = self._luck(S, want, leave, x, cost, start) if len(trades) >= 20 else None
        mine = score(curve, dates)
        years = []
        for y in sorted({t[:4] for t in dates}):
            k = [i for i, t in enumerate(dates) if t[:4] == y]
            a, b = max(k[0] - 1, 0), k[-1]
            if b - a >= 20:
                years.append([y, float(curve[b] / curve[a] - 1), float(ix[b] / ix[a] - 1), float(flat[b] / flat[a] - 1)])
        step = max(1, len(curve) // 420)
        keep = sorted(set(range(0, len(curve), step)) | {len(curve) - 1})
        names = d["names"]
        out = {"x": x, "from": dates[0], "to": dates[-1], "n": len(trades), "mine": mine, "index": score(ix, dates), "all": score(flat, dates), "win": float((gains > 0).mean()) if len(gains) else None,
               "avg_win": float(gains[gains > 0].mean()) if (gains > 0).any() else None, "avg_loss": float(gains[gains <= 0].mean()) if (gains <= 0).any() else None, "hold": float(np.mean([n for *_, n in trades])) if trades else None,
               "halves": [float(curve[half] ** (250 / half) - 1), float((curve[-1] / curve[half]) ** (250 / max(len(curve) - half - 1, 1)) - 1)], "luck": luck, "years": years, "universe": len(names),
               "d": [dates[i] for i in keep], "curve": [round(float(curve[i]), 4) for i in keep], "ix": [round(float(ix[i]), 4) for i in keep], "flat": [round(float(flat[i]), 4) for i in keep],
               "trades": [{"symbol": names[j], "buy": S.dates[a], "sell": S.dates[b], "ret": float(g), "n": n} for j, a, b, g, n in trades[-60:]][::-1], "now": self.today(x)}
        out["verdict"] = verdict(out)
        return out

    def _luck(self, S, want, leave, x, cost, start, times=12):
        """Mỗi phiên chọn bừa đúng bằng ấy mã trong nhóm đủ thanh khoản, giữ nguyên cách thoát. Hơn được bao nhiêu lần chọn bừa?"""
        rng, got = np.random.default_rng(7), []
        mine = run(S, want, leave, x, cost, start)[0][-1]
        n = want.sum(1)
        for _ in range(times):
            z = np.where(S.liquid, rng.random(want.shape), 2.0)
            cut = np.sort(z, 1)[np.arange(len(z)), np.minimum(n, z.shape[1] - 1)]
            got.append(float(run(S, z < cut[:, None], leave, x, cost, start, rng)[0][-1]))
        days = len(S.dates) - start
        return {"beat": int(sum(mine > g for g in got)), "times": times, "mid": float(np.median(got) ** (250 / days) - 1)}

    def today(self, x):
        """Mã đang khớp điều kiện mua ở phiên vừa đóng, trên bảng giá mới nhất."""
        st = self.board.store
        if len(st.dates) < 60:
            return None
        with np.errstate(invalid="ignore"):
            S = self._sheet({"dates": st.dates, "A": {k: np.where(st.A["v"] > 0, st.A[k], np.nan) for k in "ohlcv"}}, x["liq"], x["pick"])
            want = self.signal(S, {**x, "sell": []})[0][-1]
        hit = np.where(want)[0]
        hit = hit[np.argsort(-S.order[-1, hit])]
        return {"day": st.dates[-1], "n": int(len(hit)), "symbols": [st.names[j] for j in hit[:30]]}

    # ----- chiến lược đã lưu -----

    def saved(self):
        return self.db.get("lab.saved") or []

    def save(self, raw):
        from .service import Bad
        x = self.tidy(raw)
        if not x["name"].strip():
            raise Bad("Đặt tên cho chiến lược trước khi lưu.")
        self.db.put("lab.saved", [s for s in self.saved() if s["name"] != x["name"]][-29:] + [x])
        return self.saved()

    def drop(self, name):
        self.db.put("lab.saved", [s for s in self.saved() if s["name"] != name])
        return self.saved()

    def page(self):
        return {"status": self.status(), "conds": {k: [n, [list(p) for p in ps]] for k, (n, ps) in CONDS.items()}, "samples": SAMPLES, "saved": self.saved(), "patterns": {k: v[0] for k, v in candles.PATTERNS.items()}}


def verdict(r):
    """Kết luận thẳng, không khen khi chưa đủ bằng chứng."""
    m, a, h, k = r["mine"], r["all"], r["halves"], r["luck"]
    if r["n"] < 30:
        return ["flat", "Quá ít lệnh để kết luận", f"Mới có {r['n']} lệnh. Nới điều kiện hoặc chọn khoảng thời gian dài hơn, từ 100 lệnh trở lên mới đáng tin."]
    sure = k and k["beat"] >= round(k["times"] * 0.9)
    if m["cagr"] > a["cagr"] and sure and min(h) > 0:
        return ["good", "Có dấu hiệu thật, đáng thử tiếp bằng tiền ảo", "Lãi hơn giữ đều mọi mã, hơn hầu hết các lần chọn bừa, và lãi ở cả nửa đầu lẫn nửa sau. Quá khứ vẫn không bảo đảm tương lai."]
    if m["cagr"] <= a["cagr"]:
        more = " Bù lại sụt giảm nhẹ hơn." if m["dd"] > a["dd"] + 0.05 else ""
        return ["bad", "Chưa bằng giữ đều mọi mã", f"Bỏ công mua bán mà lãi ít hơn cách không làm gì.{more}"]
    if k and not sure:
        return ["flat", "Chưa hơn may rủi", f"Chỉ hơn {k['beat']} trong {k['times']} lần chọn mã bừa với cùng cách thoát. Phần lãi có thể chỉ do cách thoát lệnh hoặc do thị trường lên."]
    return ["flat", "Lãi không đều", "Phần lớn lãi nằm ở một nửa giai đoạn, nửa kia gần như không có. Dễ là khớp quá mức với quá khứ."]
