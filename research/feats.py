"""Đặc trưng cho phần 1 và phần 2, dùng đúng các hàm của phần mềm nhưng gọn bộ nhớ.

    python research/feats.py that        khối lượng điều chỉnh cùng giá, thanh khoản tính bằng giá trị khớp thật
    python research/feats.py nhu-cu      như dữ liệu phần mềm thật sự nạp: giá điều chỉnh nhân khối lượng gốc

features.build của phần mềm dựng bảng (phiên, mã, đặc trưng) cho mọi mã, cần hơn 4 GB với cả thị trường. Ở đây chỉ giữ các ô (phiên, mã)
được xếp hạng. tests/test_nghien_cuu.py kiểm tra hai cách cho cùng một kết quả.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "server"), str(Path(__file__).resolve().parent)]
from core import candles  # noqa: E402
from core.ml import features as F  # noqa: E402

import data  # noqa: E402

MIN = data.RICH


def groups():
    return json.loads((data.HOME / "gia" / "nganh.json").read_text(encoding="utf-8"))


def longs(P, V, group, least=MIN, value=None, seq=True, candle=True, say=print):
    """Bảng dài: mỗi dòng là một ô (phiên, mã) đủ thanh khoản và đủ lịch sử, sắp theo phiên rồi theo mã.

    V: khối lượng đưa vào đặc trưng. value: giá trị khớp dùng để lọc thanh khoản, bỏ trống thì lấy C * V như phần mềm.
    """
    T, N = P.T, P.N
    O, H, L, C = P.O, P.H, P.L, P.C
    val = np.nan_to_num(C * V * 1000 if value is None else value).astype(np.float64)
    cum = np.cumsum(np.vstack([np.zeros((1, N)), val]), 0)
    keep = np.zeros((T, N), bool)
    keep[19:] = (cum[20:] - cum[:-20]) / 20 >= least
    del cum, val
    pos = [np.where(np.isfinite(C[:, j]) & (V[:, j] > 0))[0] for j in range(N)]
    ret, healed = np.full((T, N), np.nan, np.float32), []
    for j, p in enumerate(pos):
        x = F.heal(*(A[p, j].astype(float) for A in (O, H, L, C, V))) if len(p) > 1 else None
        healed.append(x)
        if x is not None:
            ret[p[1:], j] = x[3][1:] / x[3][:-1] - 1
    ret = np.where(keep, ret, np.nan)
    cnt = np.isfinite(ret).sum(1)
    mr = np.where(cnt >= 5, np.nansum(np.clip(ret.astype(float), -0.16, 0.16), 1) / np.maximum(cnt, 1), 0.0)
    rows, raw, cand, ok = [], [], [], []
    S = np.zeros((T, N, F.CHANNELS), np.float16) if seq else None
    began = time.time()
    for j, p in enumerate(pos):
        if len(p) < 30 or not keep[p, j].any():
            continue
        f, sq, _, _ = F.one(*healed[j], mr[p])
        k = keep[p, j]
        rows.append(np.stack([p[k], np.full(int(k.sum()), j)], 1).astype(np.int32))
        raw.append(np.stack([f[n][k] if n in f else np.full(int(k.sum()), np.nan) for n in F.STOCK], 1).astype(np.float32))
        ok.append(np.isfinite(f["r250"][k]) & np.isfinite(f["vol60"][k]))
        if seq:
            S[p, j] = sq
        if candle:
            cand.append(candles.features(*healed[j])[k])
        if say and j % 300 == 299:
            say(f"đặc trưng: {j + 1}/{N} mã, {time.time() - began:.0f} giây", flush=True)
    rows, raw, ok = np.concatenate(rows), np.concatenate(raw), np.concatenate(ok)
    order = np.lexsort((rows[:, 1], rows[:, 0]))
    rows, raw, ok = rows[order], raw[order], ok[order]
    cand = np.concatenate(cand)[order] if candle else None
    at = {n: i for i, n in enumerate(F.STOCK)}
    g = np.array([F.hash_group(group.get(s)) for s in P.names])
    day = np.searchsorted(rows[:, 0], np.arange(T + 1))
    breadth, disp = np.zeros(T), np.zeros(T)
    for t in range(T):
        a, b = day[t], day[t + 1]
        if a == b:
            continue
        gj = g[rows[a:b, 1]]
        for new, src in (("ind_r5", "r5"), ("ind_r20", "r20")):
            raw[a:b, at[new]] = _peers(raw[a:b, at[src]], gj)
        x = raw[a:b, at["ma50"]]
        fin = np.isfinite(x)
        breadth[t] = (x[fin] > 0).sum() / max(fin.sum(), 1)
        y = raw[a:b, at["r5"]]
        y = y[np.isfinite(y)]
        if len(y):
            y = np.clip(y.astype(float), -0.5, 0.5)
            disp[t] = np.sqrt(max((y * y).sum() / len(y) - (y.sum() / len(y)) ** 2, 0))
    raw[:, at["ind_gap"]] = raw[:, at["r20"]] - raw[:, at["ind_r20"]]
    with np.errstate(invalid="ignore", divide="ignore"):
        idx = np.cumprod(1 + mr)
        ceil = np.nansum(ret > 0.062, 1) / np.maximum(cnt, 1) - np.nansum(ret < -0.062, 1) / np.maximum(cnt, 1)
        M = {"m_r5": idx / F.lag(idx, 5) - 1, "m_r20": idx / F.lag(idx, 20) - 1, "m_r60": idx / F.lag(idx, 60) - 1, "m_vol20": F.std(mr, 20), "m_breadth": breadth,
             "m_disp": F.mean(disp, 10), "m_draw": idx / F._edge(np.max, idx, 250) - 1, "m_ceil": F.mean(ceil, 10)}
        ms = np.maximum(np.nan_to_num(F.std(mr, 60), nan=0.01), 0.003)
        Q = np.stack([mr / ms, (breadth - 0.5) * 3, np.nan_to_num(disp, nan=0.03) * 20 - 1, ceil * 5, np.nan_to_num(M["m_draw"], nan=0.0) * 5], 1)
    rows, raw = rows[ok], raw[ok]
    cand = cand[ok] if candle else None
    day = np.searchsorted(rows[:, 0], np.arange(T + 1))
    X = np.zeros((len(rows), len(F.STOCK) + len(F.MARKET)), np.float32)
    for t in range(T):
        a, b = day[t], day[t + 1]
        if a < b:
            X[a:b, :len(F.STOCK)] = np.nan_to_num(F.rank(raw[a:b].T).T)
    for i, k in enumerate(F.MARKET):
        X[:, len(F.STOCK) + i] = np.nan_to_num(M[k])[rows[:, 0]]
    return {"rows": rows, "day": day, "X": X, "K": cand, "S": S, "M": np.clip(np.nan_to_num(Q), -6, 6).astype(np.float32), "mr": mr.astype(np.float32), "group": g, "raw": raw}


def _peers(x, g):
    out, ok, y = np.full(len(x), np.nan, np.float32), np.isfinite(x), np.nan_to_num(x).astype(float)
    u, inv = np.unique(g, return_inverse=True)
    s, n = np.bincount(inv, y)[inv], np.bincount(inv, ok)[inv]
    use = ok & (g > 0) & (n > 1)
    out[use] = ((s - y) / np.maximum(n - 1, 1))[use]
    return out


def forward(P, h, enter=1):
    """Lãi lỗ nếu mua giá mở cửa phiên sau và bán giá đóng cửa sau h phiên, đúng nhãn của phần mềm. Mã nghỉ khớp thì lấy giá gần nhất."""
    C = P.C
    live = np.isfinite(C)
    last = np.maximum.accumulate(np.where(live, np.arange(P.T)[:, None], -1), 0)
    full = np.where(last >= 0, np.take_along_axis(C, np.maximum(last, 0), 0), np.nan)
    out = np.full((P.T, P.N), np.nan, np.float32)
    with np.errstate(invalid="ignore", divide="ignore"):
        out[:P.T - h] = full[h:] / P.O[enter:P.T - h + enter] - 1
    return out


def dayrank(v, day):
    """Xếp hạng trong từng phiên về khoảng −0,5 đến 0,5. v: giá trị của từng dòng."""
    out = np.full(len(v), np.nan, np.float32)
    for a, b in zip(day[:-1], day[1:]):
        if b - a >= 5:
            out[a:b] = F.rank(v[None, a:b])[0]
    return out


def save(kind):
    P = data.Panel()
    f = P.RAWC / P.C
    V = P.V if kind == "that" else np.where(np.isfinite(f), P.V / np.where(np.isfinite(f), f, 1), P.V)
    D = longs(P, V.astype(np.float32), groups(), value=P.VAL if kind == "that" else None)
    box = data.HOME / "dac-trung" / kind
    box.mkdir(parents=True, exist_ok=True)
    for k, v in D.items():
        np.save(box / f"{k}.npy", v)
    n = np.diff(D["day"])
    print(kind, "dòng", len(D["rows"]), "| mã mỗi phiên theo năm", {int(y): int(n[(P.dates // 10000) == y].mean()) for y in range(2008, 2026)})


def load(kind="that", names=("rows", "day", "X", "mr", "group")):
    box = data.HOME / "dac-trung" / kind
    return {k: np.load(box / f"{k}.npy", mmap_mode="r" if k in ("X", "K", "S", "raw") else None) for k in names}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for kind in sys.argv[1:]:
        save(kind)
