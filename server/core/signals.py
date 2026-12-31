"""Chỉ báo kỹ thuật, chấm điểm tín hiệu, gợi ý dừng lỗ và thử lại quy tắc trên quá khứ."""
from __future__ import annotations

BUY_AT = 50        # điểm từ mức này trở lên: nghiêng mua
SELL_AT = -20      # điểm từ mức này trở xuống: nghiêng bán, đang giữ thì thoát
STOP_ATR = 2.5     # dừng lỗ ban đầu cách giá vào bao nhiêu ATR
TRAIL_ATR = 4.0    # dừng lỗ kéo theo cách đỉnh bao nhiêu ATR
FAR_ATR = 2.5      # giá cao hơn MA20 quá mức này là mua đuổi
WARMUP = 210       # số nến tối thiểu để có đủ MA200 và độ dốc


# ---------- chỉ báo ----------

def sma(x, n):
    out, s = [None] * len(x), 0.0
    for i, v in enumerate(x):
        s += v
        if i >= n:
            s -= x[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out


def ema(x, n):
    out, prev, seed = [None] * len(x), None, []
    k = 2 / (n + 1)
    for i, v in enumerate(x):
        if v is None:
            continue
        if prev is None:
            seed.append(v)
            if len(seed) == n:
                prev = out[i] = sum(seed) / n
        else:
            prev = out[i] = v * k + prev * (1 - k)
    return out


def rsi(c, n=14):
    out = [None] * len(c)
    if len(c) <= n:
        return out
    d = [c[i] - c[i - 1] for i in range(1, len(c))]
    up = sum(max(v, 0) for v in d[:n]) / n
    dn = sum(max(-v, 0) for v in d[:n]) / n
    for i in range(n, len(c)):
        if i > n:
            v = d[i - 1]
            up = (up * (n - 1) + max(v, 0)) / n
            dn = (dn * (n - 1) + max(-v, 0)) / n
        out[i] = 50.0 if up == dn == 0 else 100 * up / (up + dn)
    return out


def atr(h, l, c, n=14):
    out = [None] * len(c)
    tr = [h[0] - l[0]] if c else []
    for i in range(1, len(c)):
        tr.append(max(h[i], c[i - 1]) - min(l[i], c[i - 1]))
    if len(c) < n:
        return out
    a = out[n - 1] = sum(tr[:n]) / n
    for i in range(n, len(c)):
        a = out[i] = (a * (n - 1) + tr[i]) / n
    return out


def macd(c):
    fast, slow = ema(c, 12), ema(c, 26)
    line = [a - b if a is not None and b is not None else None for a, b in zip(fast, slow)]
    sig = ema(line, 9)
    hist = [a - b if a is not None and b is not None else None for a, b in zip(line, sig)]
    return line, sig, hist


def money_flow(c, v, n=20):
    """Khối lượng ngày tăng trừ ngày giảm, chia tổng, trong n nến. Nằm trong [-1, 1]."""
    signed = [0.0] + [(v[i] if c[i] > c[i - 1] else -v[i] if c[i] < c[i - 1] else 0.0) for i in range(1, len(c))]
    a, b = sma(signed, n), sma(v, n)
    return [(x / y if y else 0.0) if x is not None and i >= n else None for i, (x, y) in enumerate(zip(a, b))]


def indicators(bars):
    o, h, l, c, v = (bars[k] for k in "ohlcv")
    line, sig, hist = macd(c)
    return {
        "ma20": sma(c, 20), "ma50": sma(c, 50), "ma200": sma(c, 200),
        "rsi": rsi(c), "atr": atr(h, l, c), "macd": line, "macds": sig, "macdh": hist,
        "flow": money_flow(c, v), "vol20": sma(v, 20),
    }


def regime(index_bars):
    """Trạng thái thị trường chung theo ngày: (trên MA50, trên MA200)."""
    if not index_bars or not index_bars["c"]:
        return {}
    c = index_bars["c"]
    a, b = sma(c, 50), sma(c, 200)
    return {d: (c[i] > a[i], c[i] > b[i]) for i, d in enumerate(index_bars["d"]) if b[i] is not None}


# ---------- chấm điểm ----------

def _clamp(x):
    return max(-1.0, min(1.0, x))


def parts_at(i, bars, ind, reg):
    """Năm nhóm điểm tại nến i, tổng nằm trong [-100, 100]."""
    c, m50, m200 = bars["c"][i], ind["ma50"][i], ind["ma200"][i]
    m50_old, r, mh, fl = ind["ma50"][i - 10], ind["rsi"][i], ind["macdh"][i], ind["flow"][i]
    side = reg.get(bars["d"][i]) if reg else None
    long_t = (15 if c > m200 else -15) + (15 if m50 > m200 else -15)
    mid_t = (10 if c > m50 else -10) + (10 if m50 > m50_old else -10)
    momentum = (10 if mh > 0 else -10) + 10 * _clamp((r - 50) / 5)
    flow = 15 * _clamp(fl / 0.3)
    market = 0.0 if side is None else (7.5 if side[0] else -7.5) + (7.5 if side[1] else -7.5)
    return [long_t, mid_t, momentum, flow, market]


def ready(i, ind):
    return i >= WARMUP and ind["ma200"][i] is not None and ind["macdh"][i] is not None


def scores(bars, ind, reg):
    return [sum(parts_at(i, bars, ind, reg)) if ready(i, ind) else None for i in range(len(bars["c"]))]


def far_from_ma(i, bars, ind):
    a = ind["atr"][i]
    return (bars["c"][i] - ind["ma20"][i]) / a if a else 0.0


def explain(i, bars, ind, reg, index_name, fmt):
    """Diễn giải từng nhóm điểm bằng lời, kèm số liệu thật."""
    c, m50, m200 = bars["c"][i], ind["ma50"][i], ind["ma200"][i]
    up50, r, mh, fl = m50 > ind["ma50"][i - 10], ind["rsi"][i], ind["macdh"][i], ind["flow"][i]
    long_t = {
        (True, True): f"Giá trên MA200 ({fmt(m200)}) và MA50 cũng ở trên MA200.",
        (True, False): f"Giá đã vượt MA200 ({fmt(m200)}) nhưng MA50 còn ở dưới.",
        (False, True): f"Giá đã thủng MA200 ({fmt(m200)}) dù MA50 còn ở trên.",
        (False, False): f"Giá và MA50 đều nằm dưới MA200 ({fmt(m200)}).",
    }[(c > m200, m50 > m200)]
    mid_t = {
        (True, True): f"Giá trên MA50 ({fmt(m50)}), MA50 đang dốc lên.",
        (True, False): f"Giá trên MA50 ({fmt(m50)}) nhưng MA50 còn dốc xuống.",
        (False, True): f"Giá dưới MA50 ({fmt(m50)}) dù MA50 còn dốc lên.",
        (False, False): f"Giá dưới MA50 ({fmt(m50)}), MA50 đang dốc xuống.",
    }[(c > m50, up50)]
    zone = ", vùng quá mua" if r >= 70 else ", vùng quá bán" if r <= 30 else ""
    momentum = f"RSI {r:.0f}{zone}. MACD {'trên' if mh > 0 else 'dưới'} đường tín hiệu."
    flow = f"Khối lượng 20 nến gần nhất dồn vào nến {'tăng' if fl > 0 else 'giảm'}, chênh {abs(fl) * 100:.0f}%."
    side = reg.get(bars["d"][i]) if reg else None
    if side is None:
        market = f"Chưa có dữ liệu {index_name} cùng ngày."
    else:
        market = {
            (True, True): f"{index_name} trên cả MA50 và MA200.",
            (True, False): f"{index_name} trên MA50 nhưng còn dưới MA200.",
            (False, True): f"{index_name} dưới MA50 nhưng còn trên MA200.",
            (False, False): f"{index_name} dưới cả MA50 và MA200.",
        }[side]
    names = ("Xu hướng dài hạn", "Xu hướng trung hạn", "Động lượng", "Dòng tiền", "Thị trường chung")
    tops = (30, 20, 20, 15, 15)
    vals = parts_at(i, bars, ind, reg)
    return [{"name": a, "value": round(v, 1), "max": m, "text": t}
            for a, v, m, t in zip(names, vals, tops, (long_t, mid_t, momentum, flow, market))]


def verdict(score, far, holding=False):
    if score <= SELL_AT:
        return "sell", "Nghiêng bán"
    if holding:
        return "keep", "Giữ"
    if score >= BUY_AT:
        return ("wait", "Chờ nhịp chỉnh") if far > FAR_ATR else ("buy", "Nghiêng mua")
    return "none", "Đứng ngoài"


# ---------- thử lại trên quá khứ ----------

def backtest(bars, ind, sc, cost, t_plus=0, limit=None, slip=0.001):
    """Chạy đúng quy tắc đang dùng để tư vấn, quyết định ở giá đóng cửa và khớp ở giá mở cửa phiên sau.

    cost = (phí mua, phí bán, thuế bán) dạng tỷ lệ. t_plus: số phiên phải chờ hàng về.
    limit: biên độ trần/sàn, dùng để bỏ qua lệnh không thể khớp.
    """
    o, h, l, c, d = (bars[k] for k in ("o", "h", "l", "c", "d"))
    n = len(c)
    start = next((i for i in range(n) if sc[i] is not None), None)
    if start is None or n - start < 120:
        return None
    fb, fs = cost[0], cost[1] + cost[2]
    cash, sh, pend = 1.0, 0.0, None
    ent = ent_px = stop = hi = risk = 0
    trades, curve, held = [], [], 0

    def sell(i, px, why):
        nonlocal cash, sh, pend
        cash = sh * px * (1 - slip) * (1 - fs)
        buy_cost = ent_px * (1 + fb)
        net = px * (1 - slip) * (1 - fs)
        trades.append({"in": d[ent], "out": d[i], "buy": ent_px, "sell": px * (1 - slip),
                       "ret": net / buy_cost - 1, "r": (net - buy_cost) / risk if risk else 0.0,
                       "bars": i - ent, "why": why})
        sh, pend = 0.0, None

    for i in range(start + 1, n):
        prev = c[i - 1]
        ceil_, floor_ = (prev * (1 + limit), prev * (1 - limit)) if limit else (None, None)
        if pend == "buy":
            pend = None
            if not (limit and o[i] >= ceil_ * 0.997):
                ent, ent_px = i, o[i] * (1 + slip)
                sh, cash = cash / (ent_px * (1 + fb)), 0.0
                stop = ent_px - STOP_ATR * ind["atr"][i - 1]
                risk, hi = ent_px - stop, ent_px
        elif sh and i - ent >= max(t_plus, 1):
            stuck = limit and h[i] <= floor_ * 1.003
            if not stuck:
                if pend == "sell":
                    sell(i, min(o[i], c[i]) if i - ent == t_plus else o[i], "signal")
                elif l[i] <= stop:
                    sell(i, min(c[i], stop) if i - ent == t_plus else min(o[i], stop), "stop")
        curve.append(cash + sh * c[i])
        if sh:
            held += 1
            hi = max(hi, c[i])
            stop = max(stop, hi - TRAIL_ATR * ind["atr"][i])
            if sc[i] <= SELL_AT:
                pend = "sell"
        elif sc[i] >= BUY_AT and far_from_ma(i, bars, ind) <= FAR_ATR:
            pend = "buy"

    base = o[start + 1] * (1 + slip) * (1 + fb)
    hold = [x / base for x in c[start + 1:]]
    years = max((n - start - 1) / _per_year(d), 0.1)
    wins = [t["ret"] for t in trades if t["ret"] > 0]
    loss = [t["ret"] for t in trades if t["ret"] <= 0]
    return {
        "from": d[start + 1], "to": d[-1], "years": years, "trades": trades,
        "n": len(trades), "win": len(wins) / len(trades) if trades else 0.0,
        "avg_win": sum(wins) / len(wins) if wins else 0.0,
        "avg_loss": sum(loss) / len(loss) if loss else 0.0,
        "avg_r": sum(t["r"] for t in trades) / len(trades) if trades else 0.0,
        "exposure": held / len(curve),
        "rule": _perf(curve, years), "hold": _perf(hold, years),
        "open": bool(sh), "curve": curve, "hold_curve": hold, "dates": d[start + 1:],
    }


def _per_year(d):
    """Số nến mỗi năm, suy ra từ chính dữ liệu."""
    from datetime import date
    a, b = date.fromisoformat(d[0][:10]), date.fromisoformat(d[-1][:10])
    return len(d) / max((b - a).days / 365.25, 0.05)


def _perf(curve, years):
    peak, dd = curve[0], 0.0
    for v in curve:
        peak = max(peak, v)
        dd = min(dd, v / peak - 1)
    total = curve[-1] - 1
    return {"total": total, "cagr": max(curve[-1], 1e-9) ** (1 / years) - 1, "dd": dd}
