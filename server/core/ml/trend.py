"""Các thuật toán đọc xu hướng và rủi ro chung của thị trường, viết bằng numpy.

Gồm: mô hình Markov ẩn (trạng thái thị trường), bộ lọc Kalman (độ dốc xu hướng), dò điểm đổi chế độ Bayes, tỷ lệ hấp thụ PCA (các mã
cùng chạy một hướng tới đâu), hồi quy HAR (dự báo biến động), tỷ số phương sai (đang có xu hướng hay đảo chiều), độ lan tỏa và độ phân tán.
"""
from __future__ import annotations

from math import lgamma

import numpy as np

from . import features as F


def hmm_emit(X, mu, S):
    out = []
    for m, s in zip(mu, S):
        L = np.linalg.cholesky(s)
        q = np.linalg.solve(L, (X - m).T)
        out.append(np.exp(-0.5 * (q * q).sum(0) - np.log(np.diag(L)).sum()))
    return np.maximum(np.stack(out, 1), 1e-300)


def hmm_filter(X, mu, S, A):
    """Xác suất từng trạng thái, chỉ dùng dữ liệu tới phiên đó."""
    B, out, p = hmm_emit(X, mu, S), np.zeros((len(X), len(mu))), np.full(len(mu), 1 / len(mu))
    for t in range(len(X)):
        p = (p @ A) * B[t]
        p /= p.sum()
        out[t] = p
    return out


def hmm_fit(X, K=3, rounds=60):
    """Baum-Welch, chỉ dùng lúc chuẩn bị mô hình."""
    n, d = X.shape
    o = np.argsort(X[:, 0])
    mu = np.stack([X[o[i * n // K:(i + 1) * n // K]].mean(0) for i in range(K)])
    S, A, pi = np.stack([np.cov(X.T) + 1e-6 * np.eye(d)] * K), np.full((K, K), 0.02 / (K - 1)), np.full(K, 1 / K)
    np.fill_diagonal(A, 0.98)
    for _ in range(rounds):
        B, a, c = hmm_emit(X, mu, S), np.zeros((n, K)), np.zeros(n)
        a[0] = pi * B[0]
        c[0] = a[0].sum()
        a[0] /= c[0]
        for t in range(1, n):
            a[t] = (a[t - 1] @ A) * B[t]
            c[t] = a[t].sum()
            a[t] /= c[t]
        b, xi = np.ones((n, K)), np.zeros((K, K))
        for t in range(n - 2, -1, -1):
            b[t] = (A @ (B[t + 1] * b[t + 1])) / c[t + 1]
            xi += A * np.outer(a[t], B[t + 1] * b[t + 1]) / c[t + 1]
        g = a * b
        g /= g.sum(1, keepdims=True)
        A = xi + np.eye(K) * 20 + 0.2
        A /= A.sum(1, keepdims=True)
        w = g.sum(0)
        mu, pi = (g.T @ X) / w[:, None], g[0]
        for k in range(K):
            z = X - mu[k]
            S[k] = (g[:, k, None] * z).T @ z / w[k] + 1e-6 * np.eye(d)
    return mu, S, A


def kalman(y, q=0.0002):
    """Xu hướng tuyến tính cục bộ trên log giá. Trả về độ dốc chia cho sai số của nó."""
    s = np.std(np.diff(y))
    m, P, Q, R = np.array([y[0], 0.0]), np.eye(2) * s * s, np.diag([s * s * 0.5, s * s * q]), s * s
    f, out = np.array([[1, 1], [0, 1.0]]), []
    for v in y:
        m, P = f @ m, f @ P @ f.T + Q
        k = P[:, 0] / (P[0, 0] + R)
        m, P = m + k * (v - m[0]), P - np.outer(k, P[0])
        out.append(m[1] / np.sqrt(P[1, 1]))
    return np.array(out)


def absorption(R):
    """Phần biến động của cả thị trường mà vài yếu tố chung giải thích được. Cao là các mã đang cùng chạy một hướng."""
    ok = np.isfinite(R).mean(0) > 0.95
    if ok.sum() < 30:
        return np.nan
    Z = np.nan_to_num(R[:, ok])
    Z = (Z - Z.mean(0)) / np.maximum(Z.std(0), 1e-9)
    e = np.linalg.svd(Z, compute_uv=False) ** 2
    return float(e[:max(1, int(ok.sum()) // 20)].sum() / e.sum())


def change_point(x, hazard=1 / 120, cap=400):
    """Dò điểm đổi chế độ Bayes trực tuyến (Adams và MacKay). Trả về số phiên có khả năng cao nhất kể từ lần đổi gần nhất."""
    v0 = 2 * np.var(x[:250])
    P, mu, ka, al, be = np.array([1.0]), np.array([0.0]), np.array([0.1]), np.array([2.0]), np.array([v0])
    lg, out = np.vectorize(lgamma), np.zeros(len(x))
    for t, v in enumerate(x):
        s, nu = be * (ka + 1) / (al * ka), 2 * al
        p = np.exp(lg((nu + 1) / 2) - lg(nu / 2) - 0.5 * np.log(np.pi * nu * s) - (nu + 1) / 2 * np.log1p((v - mu) ** 2 / (nu * s)))
        P = np.append((P * p * hazard).sum(), P * p * (1 - hazard))
        P /= P.sum()
        be, mu = np.append(v0, be + ka * (v - mu) ** 2 / (2 * (ka + 1))), np.append(0.0, (ka * mu + v) / (ka + 1))
        ka, al = np.append(0.1, ka + 1), np.append(2.0, al + 0.5)
        if len(P) > cap:
            P, mu, ka, al, be = (q[:cap] for q in (P, mu, ka, al, be))
            P /= P.sum()
        out[t] = np.argmax(P)
    return out


def variance_ratio(r, k=10):
    """Trên 1: giá có đà. Dưới 1: giá hay đảo chiều."""
    r = r - r.mean()
    return float(np.var(np.convolve(r, np.ones(k), "valid")) / (k * np.var(r)))


def series(D):
    """Các chuỗi trạng thái chung theo ngày, từ kết quả features.build."""
    mr, ret, T = D["mr"], D["ret"], len(D["mr"])
    ew, lr = np.cumprod(1 + mr), np.log1p(mr)
    C = D["C"]
    ma = np.full(C.shape, np.nan)
    for j in range(C.shape[1]):
        k = np.where(np.isfinite(C[:, j]))[0]
        if len(k) >= 50:
            ma[k, j] = F.mean(C[k, j], 50)
    n = np.isfinite(ma).sum(1)
    with np.errstate(invalid="ignore"):
        breadth = np.where(n > 0, np.nansum(np.where(np.isfinite(ma), C > ma, 0), 1) / np.maximum(n, 1), 0.5)
    c5 = np.full(C.shape, np.nan)
    c5[5:] = C[5:] / C[:-5] - 1
    return {"ew": ew, "lr": lr, "breadth": breadth, "disp": F.mean(F._spread(c5), 10), "vol5": F.std(lr, 5), "vol20": F.std(lr, 20), "vol60": F.std(lr, 60),
            "mom20": ew / F.lag(ew, 20) - 1, "mom60": ew / F.lag(ew, 60) - 1, "mom120": ew / F.lag(ew, 120) - 1, "ma200": ew / F.mean(ew, 200) - 1, "dbreadth": breadth - F.lag(breadth, 10), "kalman": kalman(np.log(ew)), "T": T, "ret": ret}


def hmm_input(s):
    return np.stack([F.mean(s["lr"], 5) * 5, np.log(np.maximum(F.std(s["lr"], 10), 1e-4)), s["breadth"] - 0.5], 1)


INNER = ("mom120", "ma200", "dbreadth", "kalman")


def inner(s, k):
    """Điểm nội tại: đà, vị trí so với MA200, độ lan tỏa đổi, độ dốc Kalman. Đã quy về cùng thang."""
    return np.mean([np.clip((s[n] - k["mean"][n]) / k["std"][n], -3, 3) for n in INNER], 0)


def volatility(s, k):
    f = lambda x: np.log(np.maximum(x, 1e-4))
    X = np.stack([np.ones(s["T"]), f(s["vol5"]), f(s["vol20"]), f(s["vol60"]), (s["disp"] - k["disp"][0]) / k["disp"][1]], 1)
    return np.exp(X @ np.array(k["har"]))


def read(D, k):
    """Số đọc của phiên cuối cùng, để hiện ra và đưa cho bot ngôn ngữ."""
    s = series(D)
    start = 60
    X = (hmm_input(s)[start:] - np.array(k["hmm"]["m"])) / np.array(k["hmm"]["s"])
    p = hmm_filter(X, np.array(k["hmm"]["mu"]), np.array(k["hmm"]["S"]), np.array(k["hmm"]["A"]))
    v, runs = volatility(s, k), change_point(s["lr"][start:] * 100)
    pct = lambda x, q: float(np.searchsorted(q, x) / len(q))
    keep = slice(-120, None)
    num = lambda x, d=4: [round(float(a), d) for a in x[keep]]
    now = {k: round(float(np.nan_to_num(s[k][-1])), 4) for k in ("mom20", "mom60", "mom120", "ma200", "kalman", "breadth", "dbreadth")}
    now.update(state=round(float(p[-1][2] - p[-1][0]), 3), vol=round(float(np.log(max(s["vol20"][-1], 0.002))), 4))      # đúng các số đo mà phòng họp thị trường cần
    return {"now": now, "states": [round(float(x), 3) for x in p[-1]], "path": [[round(float(a), 2) for a in x] for x in p[keep]], "inner": round(float(inner(s, k)[-1]), 3), "breadth": round(float(s["breadth"][-1]), 3), "breadth_path": num(s["breadth"], 3),
            "dbreadth": round(float(s["dbreadth"][-1]), 3), "vol": round(float(v[-1]), 5), "vol_pct": pct(v[-1], k["vol_q"]), "absorb": round(absorption(s["ret"][-120:]), 3), "absorb_pct": pct(absorption(s["ret"][-120:]), k["absorb_q"]),
            "run": int(runs[-1]), "kalman": round(float(s["kalman"][-1]), 2), "vr": round(variance_ratio(s["lr"][-250:]), 2), "disp": round(float(s["disp"][-1]), 4), "mom20": round(float(s["ew"][-1] / s["ew"][-21] - 1), 4),
            "mom120": round(float(s["mom120"][-1]), 4), "ma200": round(float(s["ma200"][-1]), 4)}
