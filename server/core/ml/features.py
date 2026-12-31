"""Đặc trưng cho bot học máy, tính bằng numpy. Dùng chung cho lúc huấn luyện và lúc dự báo để hai bên không lệch nhau.

Mỗi giá trị tại phiên t chỉ dùng dữ liệu tới hết phiên t.
"""
from __future__ import annotations

import numpy as np

SEQ = 60          # số phiên mạng học sâu nhìn lại
WARM = 260        # số phiên cần có trước khi tính đủ đặc trưng
SPANS = (5, 20)   # dự báo cho 5 và 20 phiên tới
BREAK = 0.25      # giá nhảy quá mức này trong một phiên là do chia tách chưa điều chỉnh, không phải lãi lỗ thật

# đặc trưng của từng mã, đem xếp hạng so với các mã khác trong cùng ngày
STOCK = ("r1", "r3", "r5", "r10", "r20", "r60", "r120", "r250", "mom12_1", "night20", "day20",
         "ma5", "ma20", "ma50", "ma200", "slope20", "slope50", "slope200", "high20", "high60", "high250", "low20", "low60", "low250", "since_high", "since_low",
         "rsi14", "rsi5", "macd", "boll", "stoch",
         "vol20", "vol60", "vol_ratio", "atr", "range20", "down_vol", "skew60", "max20", "min20", "ceil20", "floor20",
         "value20", "v_now", "v_trend", "flow20", "flow5", "rv_corr", "illiq", "v_vol",
         "beta", "corr", "idio", "resid20", "resid60", "ind_r5", "ind_r20", "ind_gap")
# trạng thái chung của thị trường, giống nhau cho mọi mã trong ngày
MARKET = ("m_r5", "m_r20", "m_r60", "m_vol20", "m_breadth", "m_disp", "m_draw", "m_ceil")
SHOWN = ("r5", "r20", "r60", "r250", "ma50", "ma200", "vol20", "v_trend", "flow20", "ind_gap", "ind_r20", "beta")   # giá trị thô giữ lại để giải thích cho người dùng
CHANNELS = 8      # số kênh của chuỗi đưa vào mạng học sâu
MCHANNELS = 5     # số kênh của chuỗi thị trường chung


# ---------- phép tính trượt ----------

def _roll(x, n):
    """Tổng n giá trị gần nhất, NaN ở chỗ chưa đủ."""
    c = np.concatenate([[0.0], np.cumsum(x)])
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = c[n:] - c[:-n]
    return out


def mean(x, n):
    return _roll(x, n) / n


def std(x, n):
    m = mean(x, n)
    return np.sqrt(np.maximum(mean(x * x, n) - m * m, 0))


def _win(x, n):
    return np.lib.stride_tricks.sliding_window_view(x, n)


def _edge(f, x, n):
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = f(_win(x, n), axis=1)
    return out


def hi(x, n):
    return _edge(np.max, x, n)


def lo(x, n):
    return _edge(np.min, x, n)


def lag(x, n):
    out = np.full(len(x), np.nan)
    if n < len(x):
        out[n:] = x[:-n] if n else x
    return out


def ema(x, n):
    out, k, p = np.empty(len(x)), 2 / (n + 1), x[0]
    for i, v in enumerate(x):
        p = p + k * (v - p)
        out[i] = p
    return out


def wilder_rsi(r, n):
    up, dn = np.maximum(r, 0), np.maximum(-r, 0)
    a, b = _smooth(up, n), _smooth(dn, n)
    return a / np.maximum(a + b, 1e-12)


def _smooth(x, n):
    out, p = np.empty(len(x)), x[0]
    for i, v in enumerate(x):
        p += (v - p) / n
        out[i] = p
    return out


# ---------- làm sạch ----------

def heal(o, h, l, c, v):
    """Nối liền các chỗ giá nhảy bất thường do chia tách, coi lãi/lỗ của riêng phiên đó bằng 0."""
    c = np.asarray(c, float)
    r = c[1:] / c[:-1]
    bad = np.where(np.abs(r - 1) > BREAK)[0]
    f = np.ones(len(c))
    for i in bad:
        f[:i + 1] *= r[i]
    return tuple(np.asarray(x, float) * f for x in (o, h, l)) + (c * f, np.asarray(v, float) / f)


# ---------- từng mã ----------

def one(o, h, l, c, v, mr):
    """Đặc trưng thô của một mã. mr: lãi/lỗ trung bình toàn thị trường theo đúng các phiên của mã này."""
    o, h, l, c, v = heal(o, h, l, c, v)
    p = np.concatenate([[c[0]], c[:-1]])
    lr, night, day = np.log(c / p), np.log(np.maximum(o, 1e-9) / p), np.log(c / np.maximum(o, 1e-9))
    r, val = c / p - 1, c * v
    R = lambda k: c / lag(c, k) - 1
    tr = np.maximum(h, p) - np.minimum(l, p)
    atr = _smooth(tr, 14)
    ma = {k: mean(c, k) for k in (5, 20, 50, 200)}
    s20, s60 = std(lr, 20), std(lr, 60)
    hh, ll = {k: hi(h, k) for k in (14, 20, 60, 250)}, {k: lo(l, k) for k in (14, 20, 60, 250)}
    ms, rs = mean(mr, 60), mean(r, 60)
    vm, cov = np.maximum(mean(mr * mr, 60) - ms * ms, 1e-12), mean(mr * r, 60) - ms * rs
    vr = np.maximum(mean(r * r, 60) - rs * rs, 1e-12)
    beta = cov / vm
    f = {f"r{k}": R(k) for k in (1, 3, 5, 10, 20, 60, 120, 250)}
    f["mom12_1"] = (1 + f["r250"]) / (1 + f["r20"]) - 1
    f["night20"], f["day20"] = _roll(night, 20), _roll(day, 20)
    for k in ma:
        f[f"ma{k}"] = c / ma[k] - 1
    f["slope20"], f["slope50"], f["slope200"] = ma[20] / lag(ma[20], 5) - 1, ma[50] / lag(ma[50], 10) - 1, ma[200] / lag(ma[200], 20) - 1
    for k in (20, 60, 250):
        f[f"high{k}"], f[f"low{k}"] = c / hh[k] - 1, c / ll[k] - 1
    f["since_high"] = _edge(lambda w, axis: np.argmax(w[:, ::-1], axis=1), h, 60)
    f["since_low"] = _edge(lambda w, axis: np.argmin(w[:, ::-1], axis=1), l, 60)
    f["rsi14"], f["rsi5"] = wilder_rsi(r, 14), wilder_rsi(r, 5)
    line = ema(c, 12) - ema(c, 26)
    f["macd"] = (line - ema(line, 9)) / np.maximum(atr, 1e-9)
    f["boll"] = (c - ma[20]) / np.maximum(std(c, 20), 1e-9)
    f["stoch"] = (c - ll[14]) / np.maximum(hh[14] - ll[14], 1e-9)
    f["vol20"], f["vol60"], f["vol_ratio"], f["atr"] = s20, s60, s20 / np.maximum(s60, 1e-9), atr / c
    f["range20"] = mean((h - l) / c, 20)
    f["down_vol"] = np.sqrt(mean(np.minimum(lr, 0) ** 2, 20)) / np.maximum(s20, 1e-9)
    m60 = mean(lr, 60)
    f["skew60"] = (mean(lr ** 3, 60) - 3 * m60 * mean(lr ** 2, 60) + 2 * m60 ** 3) / np.maximum(s60, 1e-9) ** 3
    f["max20"], f["min20"] = hi(r, 20), lo(r, 20)
    f["ceil20"], f["floor20"] = _roll((r > 0.062).astype(float), 20), _roll((r < -0.062).astype(float), 20)
    v20, v60 = np.maximum(mean(v, 20), 1e-9), np.maximum(mean(v, 60), 1e-9)
    f["value20"], f["v_now"], f["v_trend"] = np.log(np.maximum(mean(val, 20), 1e-3)), v / v20, mean(v, 5) / v60
    sv = np.sign(r) * v
    f["flow20"], f["flow5"] = _roll(sv, 20) / (v20 * 20), _roll(sv, 5) / (v20 * 5)
    lv = np.log1p(v)
    f["rv_corr"] = (mean(lr * lv, 20) - mean(lr, 20) * mean(lv, 20)) / np.maximum(s20 * std(lv, 20), 1e-9)
    f["illiq"] = np.log(np.maximum(mean(np.abs(r) / np.maximum(val, 1e-3), 20), 1e-15))
    f["v_vol"] = std(v, 20) / v20
    f["beta"], f["corr"] = beta, cov / np.sqrt(vm * vr)
    f["idio"] = np.sqrt(np.maximum(vr - beta * cov, 0))
    f["resid20"], f["resid60"] = _roll(r, 20) - beta * _roll(mr, 20), _roll(r, 60) - beta * _roll(mr, 60)
    # chuỗi cho mạng học sâu: chia theo mức dao động để mã nào cũng cùng thang đo
    sc = np.maximum(np.nan_to_num(s60, nan=0.02), 0.004)
    seq = np.stack([lr / sc, night / sc, np.log(h / np.maximum(l, 1e-9)) / sc, (2 * c - h - l) / np.maximum(h - l, 1e-9) * (h > l), (r - mr) / sc,
                    np.log(np.maximum(v, 1) / np.maximum(v20, 1)), (c / ma[20] - 1) / sc / 4.5, (c / hh[60] - 1) / sc / 8], axis=1)
    return f, np.clip(np.nan_to_num(seq, nan=0.0), -6, 6).astype(np.float32), val, r


# ---------- cả thị trường ----------

def rank(x):
    """Xếp hạng trong ngày, đổi về khoảng −0,5 đến 0,5. x: (ngày, mã), NaN là không có."""
    out = np.full(x.shape, np.nan, np.float32)
    for t in range(len(x)):
        ok = np.isfinite(x[t])
        n = int(ok.sum())
        if n >= 5:
            y = x[t, ok]
            order = np.argsort(y, kind="stable")
            k = np.empty(n)
            k[order] = np.arange(n)
            u, inv, cnt = np.unique(y, return_inverse=True, return_counts=True)
            if len(u) < n:   # các mã bằng nhau thì cùng hạng
                k = (np.bincount(inv, k) / cnt)[inv]
            out[t, ok] = (k + 0.5) / n - 0.5
    return out


def build(dates, bars, groups, start=0, least=0, core=()):
    """dates: danh sách ngày tăng dần. bars: {mã: {"d","o","h","l","c","v"}}. groups: {mã: ngành}.
    Ngày nào cũng chỉ so sánh giữa các mã giao dịch trung bình 20 phiên từ least đồng tính tới ngày ấy, cộng nhóm mã gốc core, đúng như lúc huấn luyện.

    Trả về X (ngày, mã, đặc trưng), S (ngày, mã, kênh), M (ngày, kênh), ok (ngày, mã), close, open, names.
    """
    names, at = sorted(bars), {d: i for i, d in enumerate(dates)}
    T, N = len(dates), len(names)
    pos = [np.array([at[d] for d in bars[s]["d"] if d in at], int) for s in names]
    pick = [np.array([d in at for d in bars[s]["d"]], bool) for s in names]
    raw = [[np.asarray(bars[s][k], float)[m] for k in "ohlcv"] for s, m in zip(names, pick)]
    ret = np.full((T, N), np.nan)
    for j, (p, x) in enumerate(zip(pos, raw)):
        if len(p) > 1:
            c = heal(*x)[3]
            ret[p[1:], j] = c[1:] / c[:-1] - 1
    keep = _rich(pos, raw, T, least) | np.array([s in core for s in names], bool)[None] if least else np.ones((T, N), bool)
    ret = np.where(keep, ret, np.nan)
    cnt = np.isfinite(ret).sum(1)
    mr = np.where(cnt >= 5, np.nansum(np.clip(ret, -0.16, 0.16), 1) / np.maximum(cnt, 1), 0.0)
    F = {k: np.full((T, N), np.nan) for k in STOCK}
    S = np.zeros((T, N, CHANNELS), np.float32)
    val, C, O = np.full((T, N), np.nan), np.full((T, N), np.nan), np.full((T, N), np.nan)
    for j, (p, x) in enumerate(zip(pos, raw)):
        if len(p) < 30:
            continue
        f, seq, vv, _ = one(*x, mr[p])
        for k, y in f.items():
            F[k][p, j] = y
        S[p, j], val[p, j] = seq, vv
        o, _, _, c, _ = heal(*x)
        C[p, j], O[p, j] = c, o
    g = np.array([hash_group(groups.get(s)) for s in names])
    for k, src in (("ind_r5", "r5"), ("ind_r20", "r20")):
        F[k] = _peers(np.where(keep, F[src], np.nan), g)
    F["ind_gap"] = F["r20"] - F["ind_r20"]
    above = np.where(np.isfinite(F["ma50"]) & keep, F["ma50"] > 0, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        idx = np.cumprod(1 + mr)
        breadth = np.nansum(above, 1) / np.maximum(np.isfinite(above).sum(1), 1)
        disp = _spread(np.where(keep, F["r5"], np.nan))
        ceil = np.nansum(ret > 0.062, 1) / np.maximum(cnt, 1) - np.nansum(ret < -0.062, 1) / np.maximum(cnt, 1)
    M = {"m_r5": idx / lag(idx, 5) - 1, "m_r20": idx / lag(idx, 20) - 1, "m_r60": idx / lag(idx, 60) - 1, "m_vol20": std(mr, 20), "m_breadth": breadth,
         "m_disp": mean(disp, 10), "m_draw": idx / _edge(np.max, idx, 250) - 1, "m_ceil": mean(ceil, 10)}
    ok = np.isfinite(F["r250"]) & np.isfinite(F["vol60"]) & np.isfinite(C)
    X = np.empty((T - start, N, len(STOCK) + len(MARKET)), np.float32)
    for i, k in enumerate(STOCK):
        X[:, :, i] = rank(np.where(ok & keep, F[k], np.nan)[start:])
    for i, k in enumerate(MARKET):
        X[:, :, len(STOCK) + i] = np.nan_to_num(M[k][start:, None], nan=0.0)
    ms = np.maximum(np.nan_to_num(std(mr, 60), nan=0.01), 0.003)
    Q = np.stack([mr / ms, (breadth - 0.5) * 3, np.nan_to_num(disp, nan=0.03) * 20 - 1, ceil * 5, np.nan_to_num(M["m_draw"], nan=0.0) * 5], 1)
    return {"X": np.nan_to_num(X, nan=0.0), "S": S, "M": np.clip(np.nan_to_num(Q), -6, 6).astype(np.float32), "ok": ok[start:], "C": C, "O": O, "val": val, "names": names, "ret": ret, "mr": mr,
            "vol": F["vol20"], "vol60": F["vol60"], "raw": {k: F[k][start:] for k in SHOWN}, "start": start}


def _rich(pos, raw, T, least):
    """Ngày nào mã nào có giá trị giao dịch trung bình 20 phiên từ least đồng. Phiên không khớp lệnh tính là 0."""
    v = np.zeros((T + 1, len(raw)))
    for j, (p, x) in enumerate(zip(pos, raw)):
        v[p + 1, j] = x[3] * x[4]
    v = np.cumsum(v, 0)
    out = np.zeros((T, len(raw)), bool)
    out[19:] = (v[20:] - v[:-20]) / 20 * 1000 >= least
    return out


def hash_group(g):
    """Đổi tên ngành thành số ổn định giữa các lần chạy."""
    return 0 if not g else sum((i + 1) * ord(x) for i, x in enumerate(g)) % 1_000_003 + 1


def _peers(x, g):
    """Trung bình của các mã cùng ngành, không tính chính nó."""
    out = np.full(x.shape, np.nan)
    ok, y = np.isfinite(x), np.nan_to_num(x)
    for k in np.unique(g):
        m = g == k
        if k == 0 or m.sum() < 2:
            continue
        s, n = y[:, m].sum(1, keepdims=True), ok[:, m].sum(1, keepdims=True)
        n1 = n - ok[:, m]
        out[:, m] = np.where((n1 > 0) & ok[:, m], (s - y[:, m]) / np.maximum(n1, 1), np.nan)
    return out


def _spread(x):
    """Độ phân tán lãi/lỗ giữa các mã trong ngày."""
    ok = np.isfinite(x)
    n = np.maximum(ok.sum(1), 1)
    y = np.clip(np.nan_to_num(x), -0.5, 0.5)
    m = y.sum(1) / n
    return np.sqrt(np.maximum((y * y).sum(1) / n - m * m, 0))


def labels(O, C, h):
    """Lãi/lỗ nếu mua giá mở cửa phiên sau và bán giá đóng cửa sau h phiên."""
    T = len(C)
    out = np.full(C.shape, np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        out[:T - h] = C[h:] / O[1:T - h + 1] - 1
    return out
