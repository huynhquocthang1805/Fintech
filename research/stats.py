"""Tính lãi, mức sụt, sai số bằng cách bốc lại theo khối, trừ phần may do thử nhiều, và ghi nhật ký mọi bản đã thử."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import numpy as np
from numba import njit, prange

LOG = Path(__file__).with_name("nhat-ky-thu.jsonl")
YEAR = 250
TIMES, BLOCK = 2000, 60


def growth(nav):
    """Lãi kép từng phiên (log), trung bình trên các lịch đổi danh mục. nav: (lịch, phiên) hoặc (phiên,)."""
    nav = np.atleast_2d(nav)
    g = np.diff(np.log(np.maximum(nav, 1e-9)), axis=1, prepend=0.0)
    return g.mean(0)


@njit(cache=True)
def _fall(x):
    top, low = 1.0, 0.0
    for v in x:
        if v > top:
            top = v
        if v / top - 1 < low:
            low = v / top - 1
    return low


def measure(nav, turn=None, inside=None, years=None):
    """Các số chính, trung bình trên các lịch, kèm khoảng giữa các lịch."""
    nav = np.atleast_2d(nav)
    r = np.diff(nav, axis=1, prepend=1.0) / np.concatenate([np.ones((len(nav), 1)), nav[:, :-1]], 1)
    n = years or nav.shape[1] / YEAR
    cagr, sharpe, fall = nav[:, -1] ** (1 / n) - 1, r.mean(1) / np.maximum(r.std(1), 1e-12) * np.sqrt(YEAR), np.array([_fall(x) for x in nav])
    out = {"lai": cagr.mean(), "lai_thap": cagr.min(), "lai_cao": cagr.max(), "sharpe": sharpe.mean(), "sut": fall.mean(), "sut_te": fall.min(), "dao_dong": (r.std(1) * np.sqrt(YEAR)).mean()}
    if turn is not None:
        out["vong_quay"] = np.atleast_2d(turn).sum(1).mean() / n / 2      # số lần thay cả danh mục mỗi năm
    if inside is not None:
        out["co_phieu"] = np.atleast_2d(inside).mean()
    return {k: round(float(v), 4) for k, v in out.items()}


def by_year(nav, dates):
    """Lãi từng năm, trung bình trên các lịch."""
    nav = np.atleast_2d(nav)
    y, out = dates // 10000, {}
    for k in np.unique(y):
        i = np.where(y == k)[0]
        start = nav[:, i[0] - 1] if i[0] else np.ones(len(nav))
        out[int(k)] = round(float((nav[:, i[-1]] / start - 1).mean()), 4)
    return out


@njit(cache=True)
def _draw(n, block, times, seed):
    np.random.seed(seed)
    out = np.empty((times, n), np.int32)
    for b in range(times):
        i = np.random.randint(n)
        for t in range(n):
            out[b, t] = i
            i = np.random.randint(n) if np.random.random() < 1.0 / block else (i + 1) % n
    return out


_MEMO = {}


def draws(n, block=BLOCK, times=TIMES, seed=11):
    """Chỉ số bốc lại theo khối (stationary bootstrap). Cùng cỡ thì mọi bản dùng chung một bộ, nên so được từng cặp."""
    k = (n, block, times, seed)
    if k not in _MEMO:
        _MEMO[k] = _draw(n, block, times, seed)
    return _MEMO[k]


def _counts(n, block, times):
    d = draws(n, block, times)
    W = np.zeros((times, n), np.float32)
    for b in range(times):
        W[b] = np.bincount(d[b], minlength=n)
    return W


def mean_ci(x, block=BLOCK, times=TIMES, scale=1.0, level=0.9):
    """Trung bình, khoảng tin cậy và sai số chuẩn của một chuỗi theo phiên."""
    x = np.asarray(x, float)
    ok = np.isfinite(x)
    W = _counts(len(x), block, times)
    m = (W @ np.where(ok, x, 0)) / np.maximum(W @ ok.astype(np.float32), 1) * scale
    a = (1 - level) / 2
    return {"tb": float(np.nanmean(x) * scale), "thap": float(np.quantile(m, a)), "cao": float(np.quantile(m, 1 - a)), "sai_so": float(m.std())}


def versus(D, names, block=BLOCK, times=TIMES, scale=1.0):
    """So nhiều bản với cùng một mốc. D: (phiên, bản) là phần hơn mốc của từng phiên.

    p_mot: xác suất do may nếu chỉ thử một bản. p_nhieu: đã tính việc thử cả bộ (bốc lại cùng lúc, lấy bản tốt nhất).
    con_lai: phần hơn sau khi trừ mức may trung bình của bản tốt nhất trong cả bộ.
    """
    D = np.asarray(D, float)
    W, ok = _counts(len(D), block, times), np.isfinite(D)
    m = (W @ np.where(ok, D, 0)) / np.maximum(W @ ok.astype(np.float32), 1)
    mean = np.nanmean(D, 0)
    sd = np.maximum(m.std(0), 1e-12)
    z = (m - mean) / sd
    best = z.max(1)
    out = []
    for k, n in enumerate(names):
        t = mean[k] / sd[k]
        out.append({"ten": n, "hon": float(mean[k] * scale), "thap": float(np.quantile(m[:, k], 0.05) * scale), "cao": float(np.quantile(m[:, k], 0.95) * scale), "t": float(t),
                    "p_mot": float((z[:, k] >= t).mean()), "p_nhieu": float((best >= t).mean()), "con_lai": float((mean[k] - best.mean() * sd[k]) * scale)})
    return out


@njit(cache=True, parallel=True)
def _refall(R, idx):
    B, K = len(idx), len(R)
    out = np.empty((B, K))
    for b in prange(B):
        for k in range(K):
            v, top, low = 0.0, 0.0, 0.0
            for i in idx[b]:
                v += R[k, i]
                if v > top:
                    top = v
                if v - top < low:
                    low = v - top
            out[b, k] = np.exp(low) - 1
    return out


def fall_draws(nav, block=120, times=500):
    """Mức sụt sâu nhất trên các đường giá bốc lại, trung bình trên các lịch."""
    nav = np.atleast_2d(nav)
    g = np.diff(np.log(np.maximum(nav, 1e-9)), axis=1, prepend=0.0)
    return _refall(g, draws(nav.shape[1], block, times)).mean(1)


def daily_ic(score, target, day, least=20):
    """Tương quan hạng từng phiên. score, target: theo dòng của bảng dài, đã xếp hạng trong phiên."""
    out = np.full(len(day) - 1, np.nan)
    for t, (a, b) in enumerate(zip(day[:-1], day[1:])):
        if b - a >= least:
            x, y = score[a:b], target[a:b]
            ok = np.isfinite(x) & np.isfinite(y)
            if ok.sum() >= least:
                x, y = x[ok] - x[ok].mean(), y[ok] - y[ok].mean()
                s = np.sqrt((x * x).sum() * (y * y).sum())
                if s > 0:
                    out[t] = (x * y).sum() / s
    return out


def note(part, name, **numbers):
    """Ghi một bản đã thử. Gọi ở mọi chỗ có chấm điểm, kể cả bản hỏng."""
    clean = {k: (round(float(v), 5) if isinstance(v, (float, np.floating)) else v) for k, v in numbers.items()}
    with open(LOG, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"luc": f"{datetime.now():%Y-%m-%d %H:%M}", "phan": part, "ban": name, **clean}, ensure_ascii=False) + "\n")


def tried(part=None):
    """Số bản khác nhau đã thử, tính theo tên."""
    if not LOG.exists():
        return 0
    rows = [json.loads(x) for x in LOG.read_text(encoding="utf-8").splitlines() if x]
    return len({(r["phan"], r["ban"]) for r in rows if part is None or r["phan"] == part})
