"""Phần 4: trạng thái thị trường và xác suất VN-Index tăng sau 20 phiên.

    python research/odds.py

Dựng lại đúng công thức của trend.py, outlook.py và forum.py, nhưng mọi trung bình, độ lệch, ngưỡng, hệ số và mô hình Markov ẩn đều học lại từng năm
từ quá khứ. Ghế tin tức và dòng tiền không có lịch sử đủ dài nên không chấm được. Ghế mô hình học sâu được phần mềm cho trọng số 0.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "server"), str(Path(__file__).resolve().parent)]
import numpy as np  # noqa: E402

import data  # noqa: E402
import fans  # noqa: E402
import stats  # noqa: E402
from core.ml import features as F  # noqa: E402
from core.ml import trend  # noqa: E402

H, YEARS = 20, range(2015, 2026)
BOX = data.HOME / "ket-qua" / "4"
# mã: (file, số quan sát, chiều, là mức hay tỷ lệ, số ngày lịch từ lúc đo tới lúc người dùng ở Việt Nam đọc được)
MACRO = {"SPX": ("NASDAQCOM", 20, 1, 0, 1), "VIX": ("VIXCLS", 20, -1, 1, 2), "US10Y": ("DGS10", 60, -1, 1, 2), "DXY": ("DTWEXBGS", 60, -1, 0, 7)}


def known(name, dates, lag, change=None, level=False):
    """Giá trị (hoặc thay đổi sau change quan sát) của một chuỗi Mỹ mà cuối phiên Việt Nam ngày ấy đã đọc được."""
    with np.load(data.HOME / "gia" / "chung" / f"fred-{name}.npz") as z:
        d, v = z["d"], z["v"].astype(float)
    ok = np.isfinite(v)
    d, v = d[ok], v[ok]
    x = v if change is None else np.concatenate([np.full(change, np.nan), v[change:] - v[:-change] if level else v[change:] / v[:-change] - 1])
    num = lambda a: (np.array([f"{int(k)//10000:04d}-{int(k)//100%100:02d}-{int(k)%100:02d}" for k in a], dtype="datetime64[D]"))
    at = np.searchsorted(num(d), num(dates) - np.timedelta64(lag, "D"), "right") - 1
    return np.where(at >= 0, x[np.maximum(at, 0)], np.nan)


def slope(y, s, q=0.0002):
    """Kalman của trend.py, nhưng thang nhiễu s được cho sẵn từ quá khứ thay vì lấy trên cả chuỗi."""
    m, P, Q, R = np.array([y[0], 0.0]), np.eye(2) * s * s, np.diag([s * s * 0.5, s * s * q]), s * s
    f, out = np.array([[1, 1], [0, 1.0]]), np.zeros(len(y))
    for i, v in enumerate(y):
        m, P = f @ m, f @ P @ f.T + Q
        k = P[:, 0] / (P[0, 0] + R)
        m, P = m + k * (v - m[0]), P - np.outer(k, P[0])
        out[i] = m[1] / np.sqrt(P[1, 1])
    return out


class Board:
    """Các chuỗi theo phiên trên lịch của bảng giá, từ 2007, và VN-Index từ 2000."""

    def __init__(self):
        self.P = P = data.Panel()
        box = data.HOME / "dac-trung" / "that"
        day, raw, mr = np.load(box / "day.npy"), np.load(box / "raw.npy", mmap_mode="r"), np.load(box / "mr.npy").astype(float)
        a, r5 = np.asarray(raw[:, F.STOCK.index("ma50")]), np.asarray(raw[:, F.STOCK.index("r5")])
        breadth, spread = np.full(P.T, 0.5), np.zeros(P.T)
        for t in range(P.T):
            i = slice(day[t], day[t + 1])
            x, y = a[i], np.clip(r5[i].astype(float), -0.5, 0.5)
            if np.isfinite(x).sum() >= 20:
                breadth[t] = np.mean(x[np.isfinite(x)] > 0)
                spread[t] = np.nanstd(y)
        ew, lr = np.cumprod(1 + mr), np.log1p(mr)
        self.s = {"ew": ew, "lr": lr, "breadth": breadth, "disp": F.mean(spread, 10), "vol5": F.std(lr, 5), "vol20": F.std(lr, 20), "vol60": F.std(lr, 60), "mom20": ew / F.lag(ew, 20) - 1, "mom60": ew / F.lag(ew, 60) - 1,
                  "mom120": ew / F.lag(ew, 120) - 1, "ma200": ew / F.mean(ew, 200) - 1, "dbreadth": breadth - F.lag(breadth, 10)}
        d, c, *_ = fans.index_series()
        self.c, self.d, self.off = c, d, int(np.searchsorted(d, P.dates[0]))      # phiên t của bảng là phiên off + t của chỉ số
        up = np.full(len(c), np.nan)
        up[:-H] = c[H:] / c[:-H] - 1
        self.up = up
        self.gap200, self.gap60 = c / F.mean(c, 200) - 1, c / F.lag(c, 60) - 1
        r = np.concatenate([[0], np.diff(np.log(c))])
        self.ivol = F.std(r, 20)
        self.vix = known("VIXCLS", P.dates, 2)
        self.macro = {k: known(n, P.dates, lag, span, bool(level)) for k, (n, span, _, level, lag) in MACRO.items()}


def logistic(X, y, base, k=0.0, rounds=30):
    """Hồi quy logistic có điểm xuất phát là tỷ lệ nền, kéo về 0 theo k. Trả về hệ số."""
    X, w, off = np.asarray(X, float).reshape(len(y), -1), None, np.log(base / (1 - base))
    w = np.zeros(X.shape[1])
    for _ in range(rounds):
        p = 1 / (1 + np.exp(-(off + X @ w)))
        g, A = X.T @ (y - p) - k * w, (X * (p * (1 - p))[:, None]).T @ X + (k + 1e-6) * np.eye(len(w))
        step = np.linalg.solve(A, g)
        w += step
        if np.abs(step).max() < 1e-7:
            break
    return w


SIG = lambda x: 1 / (1 + np.exp(-x))
SEATS = ("xu-huong", "nganh", "vi-mo", "tien-le")


def yearly(B, year, first):
    """Mọi dự báo cho một năm, học từ first tới phiên cách đầu năm 2H phiên."""
    P, s = B.P, B.s
    s0, s1 = P.row(year * 10000 + 101), min(P.row(year * 10000 + 10101), P.T)
    learn, test, up = np.arange(first, s0 - 2 * H + 1), np.arange(s0, s1), B.up[B.off:]
    y = (up > 0).astype(float)
    base = y[learn].mean()
    z = lambda x: np.clip((x - np.nanmean(x[learn])) / np.nanstd(x[learn]), -3, 3)
    # trạng thái: Markov ẩn ba trạng thái và Kalman
    X = trend.hmm_input(s)
    m, sd = np.nanmean(X[learn], 0), np.nanstd(X[learn], 0)
    Z = np.nan_to_num((X - m) / sd)
    path = BOX / f"hmm-{year}.npz"
    if path.exists():
        with np.load(path) as f:
            hmm = f["mu"], f["S"], f["A"]
    else:
        hmm = trend.hmm_fit(Z[learn])
        np.savez(path, mu=hmm[0], S=hmm[1], A=hmm[2])
    prob = trend.hmm_filter(Z[first:s1], *hmm)
    state = np.full(P.T, np.nan)
    state[first:s1] = prob[:, 2] - prob[:, 0]
    kal = slope(np.log(s["ew"]), np.std(np.diff(np.log(s["ew"][:learn[-1]]))))
    wind = np.nanmean([np.clip(MACRO[k][2] * z(x), -3, 3) for k, x in B.macro.items()], 0)
    lean = {"xu-huong": np.tanh((z(s["mom20"]) + z(s["mom120"]) + z(s["ma200"]) + z(kal) + z(state)) / 5 * 0.8), "nganh": np.tanh((z(s["breadth"]) + z(s["dbreadth"])) / 2 * 0.8), "vi-mo": np.tanh(wind * 1.2)}
    # tiền lệ: 20 phiên quá khứ giống nhất theo tám số đo, cách nhau hơn 20 phiên, kết quả phải đã biết
    table = np.stack([z(v) for v in (s["mom20"], s["mom60"], s["mom120"], s["ma200"], np.log(np.maximum(s["vol20"], 0.002)), s["breadth"], s["dbreadth"], B.vix)], 1)
    twin = np.full(P.T, np.nan)
    for t in np.concatenate([learn[learn > first + 750], test]):
        past = np.arange(first, t - H + 1)
        gap = ((table[past] - table[t]) ** 2).sum(1)
        got = []
        for i in np.argsort(gap)[:400]:
            if all(abs(i - j) > H for j in got):
                got.append(int(i))
                if len(got) == 20:
                    break
        twin[t] = np.clip((y[past[got]].mean() - y[past].mean()) / 0.2, -1, 1)
    lean["tien-le"] = twin
    k, off = {}, np.log(base / (1 - base))
    for name in SEATS:
        ok = learn[np.isfinite(lean[name][learn])]
        k[name] = float(logistic(lean[name][ok], y[ok], base)[0])
    out = {"tỷ lệ tăng trung bình từ 2008": np.full(len(test), base)}      # mốc công bằng cho các bản bên dưới: cùng đoạn học, không nhìn gì thêm
    out["phòng họp thị trường (bản hiện tại)"] = SIG(off + 2 / len(SEATS) * sum(max(k[n], 0) * lean[n][test] for n in SEATS))
    for n in SEATS:
        out[f"riêng ghế {n}"] = SIG(off + k[n] * lean[n][test])
    # điểm xu hướng tổng hợp: nội tại cộng vĩ mô, chia năm bậc
    inner = np.mean([z(s["mom120"]), z(s["ma200"]), z(s["dbreadth"]), z(kal)], 0)
    total = inner + wind
    edge = np.nanquantile(total[learn], (0.2, 0.4, 0.6, 0.8))
    rate = np.array([y[learn][np.searchsorted(edge, total[learn]) == i].mean() for i in range(5)])
    out["điểm xu hướng năm bậc (bản hiện tại)"] = rate[np.searchsorted(edge, total[test])]
    # hồi quy logistic ít biến, trên cùng đoạn học
    few = np.stack([z(s["breadth"]), wind, z(np.log(np.maximum(s["vol20"], 0.002)))], 1)
    ok = learn[np.isfinite(few[learn]).all(1)]
    w = logistic(few[ok], y[ok], base, k=len(ok) / 40)
    out["logistic: độ rộng, vĩ mô, biến động"] = SIG(off + few[test] @ w)
    # biến động 20 phiên tới của rổ chia đều
    f = lambda x: np.log(np.maximum(x, 1e-4))
    v = np.full(P.T, np.nan)
    v[:-H] = f(s["vol20"][H:])
    e = np.sqrt(ewma(s["lr"]))
    st = np.zeros((P.T, 2))
    st[first:s1] = prob[:, [0, 2]]
    sets = {"biến động 60 phiên": None, "bản hiện tại (HAR và độ phân tán)": (f(s["vol5"]), f(s["vol20"]), f(s["vol60"]), z(s["disp"])), "HAR không có độ phân tán": (f(s["vol5"]), f(s["vol20"]), f(s["vol60"])),
            "trung bình lũy thừa": (f(e),), "chỉ trạng thái Markov": (st[:, 0], st[:, 1]), "HAR, phân tán và trạng thái Markov": (f(s["vol5"]), f(s["vol20"]), f(s["vol60"]), z(s["disp"]), st[:, 0], st[:, 1])}
    vol, bias = {}, None
    for name, xs in sets.items():
        if xs is None:
            bias = np.nanmean(v[learn] - f(s["vol60"])[learn])
            vol[name] = f(s["vol60"])[test] + bias
        else:
            A = np.column_stack([np.ones(P.T), *xs])
            w = np.linalg.lstsq(A[learn], v[learn], rcond=None)[0]
            vol[name] = A[test] @ w
    low = np.array([np.nan if not np.isfinite(up[t]) else B.c[B.off + t:B.off + t + H + 1].min() / B.c[B.off + t] - 1 for t in test])
    cut = np.quantile((np.column_stack([np.ones(P.T), *sets["bản hiện tại (HAR và độ phân tán)"]])[learn] @ np.linalg.lstsq(np.column_stack([np.ones(P.T), *sets["bản hiện tại (HAR và độ phân tán)"]])[learn], v[learn], rcond=None)[0]), (1 / 3, 2 / 3))
    risk = np.searchsorted(cut, vol["bản hiện tại (HAR và độ phân tán)"])
    return test, out, vol, v[test], y[test], up[test], risk, low, k


def ewma(r, k=0.06):
    out, v = np.empty(len(r)), np.var(r[1:61])
    for i, x in enumerate(r):
        v += k * (x * x - v)
        out[i] = v
    return out


def simple(B, year, first=20010801):
    """Các mốc chỉ cần VN-Index, học từ năm 2001."""
    d, up = B.d, B.up
    y = (up > 0).astype(float)
    i0, s0, s1 = np.searchsorted(d, (first, year * 10000 + 101, year * 10000 + 10101))
    i0 = max(i0, 260)                 # hai năm đầu mỗi tuần chỉ có ba phiên, chưa đủ 200 phiên để tính MA200
    learn, test = np.arange(i0, s0 - 2 * H + 1), np.arange(s0, min(s1, len(d)))
    base = y[learn].mean()
    out = {"tỷ lệ tăng trung bình": np.full(len(test), base)}
    ten = learn[learn >= np.searchsorted(d, (year - 6) * 10000 + 101)]
    out["tỷ lệ tăng sáu năm gần nhất"] = np.full(len(test), y[ten].mean())
    for name, x in (("trên hay dưới MA200", B.gap200 > 0), ("đà 60 phiên dương hay âm", B.gap60 > 0)):
        a, b = y[learn][x[learn]].mean(), y[learn][~x[learn]].mean()
        out[name] = np.where(x[test], a, b)
    Z = np.stack([B.gap200, B.gap60, np.log(np.maximum(B.ivol, 0.002))], 1)
    Z = np.clip((Z - Z[learn].mean(0)) / Z[learn].std(0), -3, 3)
    w = logistic(Z[learn], y[learn], base, k=len(learn) / 40)
    out["logistic: MA200, đà 60, biến động"] = SIG(np.log(base / (1 - base)) + Z[test] @ w)
    return out


def main():
    began = time.time()
    BOX.mkdir(parents=True, exist_ok=True)
    B = Board()
    first = B.P.row(20080601)
    odds, vols, real, y, up, risk, low, days, ks = {}, {}, [], [], [], [], [], [], {}
    for year in YEARS:
        test, out, vol, v, yy, u, rk, lw, k = yearly(B, year, first)
        out = {**simple(B, year), **out}
        for a, b in ((odds, out), (vols, vol)):
            for n, x in b.items():
                a.setdefault(n, []).append(x)
        for a, x in ((real, v), (y, yy), (up, u), (risk, rk), (low, lw), (days, test)):
            a.append(x)
        ks[year] = {n: round(x, 2) for n, x in k.items()}
        print(year, "hệ số các ghế", ks[year], f"{time.time() - began:.0f} giây", flush=True)
    cat = np.concatenate
    odds, vols = {n: cat(x) for n, x in odds.items()}, {n: cat(x) for n, x in vols.items()}
    real, y, up, risk, low, days = map(cat, (real, y, up, risk, low, days))
    ok = np.isfinite(up)
    print(f"\n{int(ok.sum())} phiên có kết quả, VN-Index tăng sau {H} phiên {y[ok].mean():.3f} số lần")
    fair = "tỷ lệ tăng trung bình từ 2008"
    names = [fair] + [n for n in odds if n != fair]
    B2 = np.stack([(odds[n][ok] - y[ok]) ** 2 for n in names], 1)
    ref = B2[:, 0].mean()
    got = {r["ten"]: r for r in stats.versus(B2[:, :1] - B2[:, 1:], names[1:], scale=1 / ref)}
    print(f"Điểm Brier. Mốc là người chỉ nói tỷ lệ tăng trung bình từ 2008 tới lúc đó: {ref:.4f}")
    for i, n in enumerate(names):
        r = got.get(n)
        stats.note("4 xác suất tăng", n, brier=B2[:, i].mean(), hon_moc=1 - B2[:, i].mean() / ref)
        print(f"{n:40s} Brier {B2[:, i].mean():.4f} " + (f"hơn mốc {r['hon'] * 100:+.1f}% [{r['thap'] * 100:+.1f}, {r['cao'] * 100:+.1f}] p một {r['p_mot']:.3f} p cả bộ {r['p_nhieu']:.3f}" if r else "") + f" | nói trung bình {odds[n][ok].mean():.2f}, từ {odds[n][ok].min():.2f} đến {odds[n][ok].max():.2f}")
    fine = np.isfinite(real)
    E = np.stack([(vols[n][fine] - real[fine]) ** 2 for n in vols], 1)
    ref = E[:, 0].mean()
    got = {r["ten"]: r for r in stats.versus(E[:, :1] - E[:, 1:], list(vols)[1:], scale=1 / ref)}
    x = lambda n: round(float(np.corrcoef(odds[n][ok] - np.array([odds[fair][ok]]).ravel(), up[ok])[0, 1]), 3)
    print("Tương quan giữa phần lệch khỏi mốc và lãi thật 20 phiên sau:", {n: x(n) for n in names[1:] if odds[n].std() > 0})
    print(f"\nDự báo biến động 20 phiên tới, sai số bình phương trên thang log. Mốc biến động 60 phiên: {ref:.4f}")
    for i, n in enumerate(vols):
        r = got.get(n)
        stats.note("4 biến động", n, sai_so=E[:, i].mean(), hon_moc=1 - E[:, i].mean() / ref)
        print(f"{n:40s} {E[:, i].mean():.4f} " + (f"giảm sai số {r['hon'] * 100:+.1f}% [{r['thap'] * 100:+.1f}, {r['cao'] * 100:+.1f}] p cả bộ {r['p_nhieu']:.3f}" if r else ""))
    print("\nMức rủi ro theo biến động dự báo (thấp, vừa, cao): đáy sâu nhất trung bình trong 20 phiên tới, lãi trung bình, số phiên")
    for k in range(3):
        m = ok & (risk == k)
        print(k, f"{low[m].mean() * 100:.2f}%  {up[m].mean() * 100:+.2f}%  {int(m.sum())}")
    j = list(vols).index("bản hiện tại (HAR và độ phân tán)")
    print("Giảm sai số so với bản hiện tại:")
    for r in stats.versus(E[:, j:j + 1] - np.delete(E, j, 1), [n for n in vols if n != list(vols)[j]], scale=1 / E[:, j].mean()):
        print(f"  {r['ten']:38s} {r['hon'] * 100:+.1f}% [{r['thap'] * 100:+.1f}, {r['cao'] * 100:+.1f}] p cả bộ {r['p_nhieu']:.3f}")
    np.savez(BOX / "ket-qua.npz", days=days, y=y, up=up, real=real, risk=risk, low=low, names=np.array(names), odds=np.stack([odds[n] for n in names]), vols=np.stack(list(vols.values())), vnames=np.array(list(vols)), ks=json.dumps(ks, ensure_ascii=False))
    print(f"{time.time() - began:.0f} giây")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
