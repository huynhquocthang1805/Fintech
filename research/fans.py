"""Phần 3: khoảng giá. Học lại hệ số từng năm rồi chấm bằng sai số phân vị (pinball) trên bảy mức và bảy khoảng thời gian.

    python research/fans.py co-phieu | chi-so | crypto

Công thức của phần mềm: độ rộng = exp(hồi quy trên log biến động 5, 20, 60, 250 phiên), khoảng giá = độ rộng nhân phân vị quá khứ.
Mốc đơn giản: thay độ rộng bằng biến động 60 phiên, phân vị cũng học từ quá khứ.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "server"), str(Path(__file__).resolve().parent)]
import numpy as np  # noqa: E402

import data  # noqa: E402
import stats  # noqa: E402
from core.ml import fan  # noqa: E402

H, LEVELS = (1, 3, 5, 10, 20, 40, 60), np.array((0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95))
YEARS = range(2015, 2026)


# ---------- một chuỗi giá ----------

def signals(c, h, l, floor):
    """Các thước đo biến động tại từng phiên, chỉ dùng giá tới phiên đó. Cột 0 đến 3 đúng là của phần mềm."""
    X = fan._logs(c, floor)[:, 1:]
    r = np.concatenate([[0.0], np.clip(np.diff(np.log(c)), -0.4, 0.4)])
    e, v = np.empty(len(c)), np.var(r[1:61]) if len(c) > 60 else 1e-4
    for i, x in enumerate(r):
        v = 0.94 * v + 0.06 * x * x
        e[i] = v
    p = np.log(np.maximum(h, c) / np.maximum(np.minimum(l, c), 1e-9)) ** 2 / (4 * np.log(2))      # Parkinson: biến động đọc từ giá cao và giá thấp
    k = np.concatenate([[0.0], np.cumsum(p)])
    q = np.full(len(c), np.nan)
    q[19:] = (k[20:] - k[:-20]) / 20
    return np.column_stack([X, 0.5 * np.log(np.maximum(e, floor ** 2)), 0.5 * np.log(np.maximum(q, floor ** 2))])


def ahead(c):
    """Lãi lỗ log sau h phiên của chính mã đó."""
    x, out = np.log(c), np.full((len(c), len(H)), np.nan)
    for k, h in enumerate(H):
        if len(c) > h:
            out[:-h, k] = x[h:] - x[:-h]
    return out


# ---------- học và chấm ----------

def ols(X, y):
    return np.linalg.solve(X.T @ X + 1e-6 * np.eye(X.shape[1]), X.T @ y)


def pinball(y, q):
    """Sai số phân vị trung bình của bảy mức. y: (n,), q: (n, 7)."""
    d = y[:, None] - q
    return np.maximum(LEVELS * d, (LEVELS - 1) * d).mean(1)


MODELS = {      # tên: (các cột đưa vào hồi quy, hoặc một cột dùng thẳng làm độ rộng)
    "biến động 60 phiên": 2, "biến động 20 phiên": 1, "trung bình lũy thừa 0,94": 4,
    "bản hiện tại (HAR)": (0, 1, 2, 3), "HAR và dao động cao thấp": (0, 1, 2, 3, 5), "HAR và biến động VN-Index": (0, 1, 2, 3, 6, 7),
    "HAR, cao thấp, VN-Index": (0, 1, 2, 3, 5, 6, 7), "HAR, phân vị theo mức biến động": ("q", 0, 1, 2, 3), "đủ cả, phân vị theo mức biến động": ("q", 0, 1, 2, 3, 5, 6, 7)}


def width(kind, X, y, h, floor):
    """Hàm độ rộng học từ đoạn quá khứ: hồi quy log|lãi lỗ| chia căn h, đúng như hệ số đi kèm phần mềm."""
    if isinstance(kind, int):
        return lambda Z: np.exp(Z[:, kind]) * np.sqrt(h)
    cols = [c for c in kind if c != "q"]
    A = np.column_stack([np.ones(len(X)), X[:, cols]]).astype(np.float64)
    w = ols(A, np.log(np.maximum(np.abs(y) / np.sqrt(h), floor / 4)))      # chặn dưới 0,001 cho ra hằng số gần nhất với hệ số đi kèm phần mềm
    return lambda Z: np.exp(np.column_stack([np.ones(len(Z)), Z[:, cols]]) @ w) * np.sqrt(h)


def bands(kind, X, y, Z, h, floor):
    """Bảy phân vị cho từng dòng của Z, học từ (X, y)."""
    s = width(kind, X, y, h, floor)
    a, b = s(X), s(Z)
    if isinstance(kind, tuple) and "q" in kind:      # ba mức biến động, mỗi mức một bộ phân vị, nối trơn giữa các mức
        cut = np.quantile(np.log(a), np.linspace(0, 1, 6)[1:-1])
        g = np.searchsorted(cut, np.log(a))
        mid = np.array([np.log(a[g == k]).mean() for k in range(5)])
        Q = np.stack([np.quantile(y[g == k] / a[g == k], LEVELS) for k in range(5)])
        q = np.stack([np.interp(np.log(b), mid, Q[:, i]) for i in range(7)], 1)
    else:
        q = np.quantile(y / a, LEVELS)[None]
    return b[:, None] * q


def used(kind):
    return [kind, 2] if isinstance(kind, int) else [c for c in kind if c != "q"] + [2]


def race(X, Y, t, start_of, T, floor, part, say, models=MODELS, log=True, ready=None):
    """X, Y, t: từng dòng (phiên, mã), t tăng dần. start_of[năm] = phiên đầu năm. Trả về sai số và tỷ lệ trúng của từng phiên."""
    ready = ready or {}                    # bản có sẵn phân vị cho từng dòng: {tên: (dòng, khoảng thời gian, 7)}
    names = list(models) + list(ready)
    L, C = np.full((len(names), T, len(H)), np.nan), np.full((len(names), T, len(H)), np.nan)
    by = {k: np.zeros((3, 2)) for k in names}                                  # tỷ lệ trúng 8 trên 10 theo ba mức biến động
    for year in YEARS:
        s0, s1 = start_of[year], start_of[year + 1]
        for k, h in enumerate(H):
            a = slice(0, np.searchsorted(t, s0 - 2 * h, "right"))
            b = slice(np.searchsorted(t, s0), np.searchsorted(t, s1))
            v = np.isfinite(Y[b, k]) & np.isfinite(X[b]).all(1)
            Xb, yb, tb = X[b][v], Y[b, k][v].astype(float), t[b][v]
            if len(yb) == 0:
                continue
            u = np.isfinite(Y[a, k]) & np.isfinite(X[a][:, :6]).any(1)
            Xa, ya, ta = X[a][u], Y[a, k][u].astype(float), t[a][u]
            level = np.searchsorted(np.nanquantile(Xa[:, 2], (1 / 3, 2 / 3)), Xb[:, 2])
            cnt = np.bincount(tb, minlength=T)
            for i, name in enumerate(names):
                if name in ready:
                    q = ready[name][b][v][:, k]
                else:
                    kind, since = models[name] if isinstance(models[name], list) else (models[name], 0)      # [cách tính, phiên bắt đầu học]
                    w = np.isfinite(Xa[:, used(kind)]).all(1) & (ta >= since)
                    q = bands(kind, Xa[w], ya[w], Xb, h, floor)
                loss, hit = pinball(yb, q), (yb >= q[:, 1]) & (yb <= q[:, 5])
                with np.errstate(invalid="ignore"):
                    m, c = np.bincount(tb, loss, T) / cnt, np.bincount(tb, hit, T) / cnt
                at = cnt > 0
                L[i, at, k], C[i, at, k] = m[at], c[at]
                if h == 20:
                    by[name] += np.stack([np.bincount(level, hit, 3), np.bincount(level, minlength=3)], 1)
        if say:
            print(f"{part} {year}: học {len(ya)} dòng, chấm {len(yb)}", flush=True)
    base = L[0]
    use = np.isfinite(base).all(1)
    ref = base[use].mean()
    out = []
    for i, name in enumerate(names):
        ratio = L[i][use].mean() / ref
        near = [round(float(L[i][use, k].mean() / base[use, k].mean()), 4) for k in range(len(H))]
        cover = [round(float(np.nanmean(C[i][:, k])), 3) for k in range(len(H))]
        out.append({"ten": name, "ti_le": float(ratio), "theo_h": near, "trung": cover, "trung_theo_muc": [round(float(x), 3) for x in by[name][:, 0] / np.maximum(by[name][:, 1], 1)]})
        if log:
            stats.note("3 " + part, name, sai_so_so_voi_moc=ratio, trung_20=cover[4])
    D = np.stack([(base[use] - L[i][use]).mean(1) / ref for i in range(1, len(names))], 1)
    v = {r["ten"]: r for r in stats.versus(D, names[1:])}
    print(f"\n{part}: {int(use.sum())} phiên. Sai số so với mốc biến động 60 phiên, nhỏ hơn 1 là tốt hơn")
    for r in out:
        w = v.get(r["ten"])
        print(f"{r['ten']:36s} {r['ti_le']:.4f} " + (f"[{1 - w['cao']:.4f}, {1 - w['thap']:.4f}] p {w['p_nhieu']:.3f}" if w else " " * 27) + f" | h {r['theo_h']} | trúng 80%: {r['trung']} | theo mức biến động {r['trung_theo_muc']}")
    print("so với bản hiện tại:")
    j = next(i for i, x in enumerate(names) if x.endswith("(bản hiện tại)") or x == ("bản hiện tại (HAR)" if not ready else ""))
    D2 = np.stack([(L[j][use] - L[i][use]).mean(1) / ref for i in range(len(names)) if i != j], 1)
    for r in stats.versus(D2, [x for x in names if x != names[j]]):
        print(f"  {r['ten']:36s} giảm sai số {r['hon'] * 100:+.2f}% [{r['thap'] * 100:+.2f}, {r['cao'] * 100:+.2f}] p {r['p_nhieu']:.3f}")
    return out, L, C


# ---------- ba nhóm dữ liệu ----------

def index_series():
    with np.load(data.HOME / "gia" / "chung" / "vnindex-vps.npz") as z:
        k = z["d"] < data.HOLDOUT
        return z["d"][k], z["c"][k].astype(float), z["h"][k].astype(float), z["l"][k].astype(float), z["o"][k].astype(float)


def stocks():
    P = data.Panel()
    rows, day = (np.load(data.HOME / "dac-trung" / "that" / f"{k}.npy") for k in ("rows", "day"))
    d, c, h, l, _ = index_series()
    ix = signals(c, h, l, 0.002)
    at = np.searchsorted(d, P.dates)
    ix = ix[at][:, [1, 2]]
    X, Y = np.full((len(rows), 8), np.nan, np.float32), np.full((len(rows), len(H)), np.nan, np.float32)
    order = np.lexsort((rows[:, 0], rows[:, 1]))
    r = rows[order]
    edge = np.searchsorted(r[:, 1], np.arange(P.N + 1))
    for j in range(P.N):
        a, b = edge[j], edge[j + 1]
        if a == b:
            continue
        p = np.where(np.isfinite(P.C[:, j]))[0]
        c, h, l = (x[p, j].astype(float) for x in (P.C, P.H, P.L))
        k = np.searchsorted(p, r[a:b, 0])
        X[order[a:b], :6], Y[order[a:b]] = signals(c, h, l, 0.004)[k], ahead(c)[k]
    X[:, 6:] = ix[rows[:, 0]]
    X[rows[:, 0] < P.row(20090201), 5] = np.nan      # giá cao, giá thấp của 2007 và 2008 nhiều phiên chỉ là giá đóng cửa
    return X, Y, rows[:, 0], {y: P.row(y * 10000 + 101) for y in range(2008, 2027)}, P.T


def coins():
    """Crypto: ngày theo giờ UTC, mỗi năm chỉ học từ các đồng tiền đã có trước đó."""
    got = []
    for p in sorted((data.HOME / "gia" / "chung").glob("coin-*.npz")):
        with np.load(p) as z:
            k = z["d"] < data.HOLDOUT
            if k.sum() > 400:
                got.append((z["d"][k], z["c"][k].astype(float), z["h"][k].astype(float), z["l"][k].astype(float)))
    days = np.unique(np.concatenate([g[0] for g in got]))
    X, Y, t = [], [], []
    for d, c, h, l in got:
        x = signals(c, h, l, 0.004)
        X.append(np.column_stack([x, np.zeros((len(x), 2))]))
        Y.append(ahead(c))
        t.append(np.searchsorted(days, d))
    X, Y, t = np.concatenate(X), np.concatenate(Y), np.concatenate(t)
    o = np.argsort(t, kind="stable")
    o = o[np.isfinite(X[o]).all(1)]
    return X[o], Y[o], t[o], {y: int(np.searchsorted(days, y * 10000 + 101)) for y in range(2017, 2027)}, len(days), got, days, o


def lessons(X, Y, t, start_of):
    """Hệ số cổ phiếu học lại từng năm, đúng khuôn của ho-so.json, để dùng cho crypto như phần mềm."""
    out = {}
    for year in YEARS:
        k = {"h": list(H), "m": [], "w": [], "q": []}
        for i, h in enumerate(H):
            a = slice(0, np.searchsorted(t, start_of[year] - 2 * h, "right"))
            ok = np.isfinite(Y[a, i]) & np.isfinite(X[a][:, :4]).all(1)
            x, y = X[a][ok, :4].astype(float), Y[a, i][ok].astype(float)
            m = x.mean(0)
            A = np.column_stack([np.ones(len(x)), x - m])
            w = ols(A, np.log(np.maximum(np.abs(y) / np.sqrt(h), 0.001)))
            k["m"].append([0.0, *m.tolist()])
            k["w"].append(w.tolist())
            k["q"].append(np.quantile(y / (np.exp(A @ w) * np.sqrt(h)), LEVELS).tolist())
        out[year] = k
    return out


def owned(got, days, book, every=20):
    """Cách phần mềm làm với crypto: hệ số học từ cổ phiếu, phân vị kéo về phía của chính đồng tiền ấy. Tính lại mỗi 20 phiên."""
    out = []
    for d, c, h, l in got:
        Q, k = np.full((len(c), len(H), 7), np.nan), None
        X = fan._logs(c, 0.004)
        for t in range(400, len(c), every):
            k = book[min(max(int(d[t]) // 10000, min(book)), max(book))]
            mine = fan.own(c[:t + 1], k)
            e = slice(t, min(t + every, len(c)))
            for i in range(len(H)):
                Q[e, i] = fan._wide(X[e], k, i)[:, None] * np.array(mine["q"][i])
        out.append(Q)
    return np.concatenate(out)


def main(what):
    global YEARS
    began = time.time()
    if what == "co-phieu":
        X, Y, t, s, T = stocks()
        if "--he-so" in sys.argv:      # học trên toàn bộ dữ liệu để so với hệ số đi kèm phần mềm
            k = json.loads((Path(__file__).resolve().parents[1] / "server/core/ml/ho-so.json").read_text(encoding="utf-8"))["fan"]["stock"]
            for i, h in enumerate(H):
                ok = np.isfinite(Y[:, i]) & np.isfinite(X[:, :4]).all(1)
                x, y = X[ok, :4].astype(float), Y[ok, i].astype(float)
                m = x.mean(0)
                w = ols(np.column_stack([np.ones(len(x)), x - m]), np.log(np.maximum(np.abs(y) / np.sqrt(h), 0.001)))
                q = np.quantile(y / (np.exp(np.column_stack([np.ones(len(x)), x - m]) @ w) * np.sqrt(h)), LEVELS)
                print(h, "làm lại", np.round(w, 3), np.round(q, 2), "| đi kèm", np.round(k["w"][i], 3), np.round(k["q"][i], 2))
            return
        (data.HOME / "ket-qua" / "3").mkdir(parents=True, exist_ok=True)
        (data.HOME / "ket-qua" / "3" / "he-so-co-phieu.json").write_text(json.dumps(lessons(X, Y, t, s)), encoding="utf-8")
        out, L, C = race(X, Y, t, s, T, 0.004, "cổ phiếu", True)
    elif what == "chi-so":
        d, c, h, l, _ = index_series()
        X, Y = signals(c, h, l, 0.002), ahead(c)
        s = {y: int(np.searchsorted(d, y * 10000 + 101)) for y in range(2001, 2027)}
        X = np.column_stack([X, np.zeros((len(X), 2))])
        real = s[2009]                    # trước 2009 nhiều năm nguồn ghi giá cao và giá thấp bằng giá đóng cửa
        X[:real + 20, 5] = np.nan
        some = {k: v for k, v in MODELS.items() if "VN-Index" not in k and "đủ cả" not in k}
        some["bản hiện tại, chỉ học từ 2009"] = [MODELS["bản hiện tại (HAR)"], real + 20]
        some["biến động 60 phiên, chỉ học từ 2009"] = [2, real + 20]
        out, L, C = race(X, Y, np.arange(len(c)), s, len(c), 0.002, "VN-Index", False, some)
    else:
        X, Y, t, s, T, got, days, o = coins()
        book = {int(k): v for k, v in json.loads((data.HOME / "ket-qua" / "3" / "he-so-co-phieu.json").read_text(encoding="utf-8")).items()}
        mine = owned(got, days, book)[o]
        X[~np.isfinite(mine).all((1, 2))] = np.nan      # chỉ chấm những ngày mọi cách đều dự báo được
        YEARS = range(2020, 2026)
        some = {("HAR học từ crypto" if k == "bản hiện tại (HAR)" else k): v for k, v in MODELS.items() if "VN-Index" not in k and "đủ cả" not in k}
        out, L, C = race(X, Y, t, s, T, 0.004, "crypto", False, some, ready={"hệ số cổ phiếu, phân vị của chính nó (bản hiện tại)": mine})
    box = data.HOME / "ket-qua" / "3"
    box.mkdir(parents=True, exist_ok=True)
    np.savez(box / f"{what}.npz", L=L, C=C, so=json.dumps(out, ensure_ascii=False))
    print(f"{time.time() - began:.0f} giây")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1])
