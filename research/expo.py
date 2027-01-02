"""Phần 5: nên giữ bao nhiêu cổ phiếu, chia tiền thế nào, dừng lỗ ra sao.

    python research/expo.py chi-so                    các quy tắc trên chính VN-Index 2001-2014 và 2015-2025, trên BTC và trên Nasdaq từ 1972
    python research/expo.py quy-mo that top10         quy tắc giảm quy mô, áp lên danh mục xếp hạng
    python research/expo.py chia-tien that top10      số mã, giới hạn ngành, chia theo dao động, dừng lỗ ATR
    python research/expo.py ghep that                 vài cách ghép quy tắc quy mô với cách chia tiền
    python research/expo.py tron-goi that             chỉ bán khi mã rớt khỏi 30% đầu bảng, cộng với từng quy tắc quy mô
    python research/expo.py truoc that                quy tắc quy mô và cách chia tiền trên 2009-2014, là đoạn không dùng để chọn quy tắc
    python research/expo.py dai that                  như trên, gộp cả 17 năm 2009-2025
    Thêm tên một bản ở cuối để thử trên bản đó thay vì bản gộp hiện tại.

Giữ ít hơn thì lúc nào cũng sụt ít hơn, nên mỗi quy tắc được so với việc giữ cố định đúng bằng lượng cổ phiếu trung bình của nó.
"""
from __future__ import annotations

import json
import sys
import time

import numpy as np

import rank      # đặt đường dẫn tới phần mềm và số luồng
import data
import fans
import sim
import stats
from core import signals
from core.ml import features as F

BOX = data.HOME / "ket-qua" / "5"
FALL_BLOCK, FALL_TIMES = 120, 400


# ---------- quy tắc quy mô, chỉ dùng chỉ số tới hết phiên t ----------

def hold(raw, step=0.2):
    """Chỉ đổi khi mức mới lệch mức đang giữ từ step trở lên, để không mua bán vụn mỗi ngày."""
    out, now = np.empty(len(raw)), 1.0
    for t, x in enumerate(raw):
        if np.isfinite(x) and abs(x - now) >= step - 1e-9:
            now = round(float(x), 2)
        out[t] = now
    return out


def band(c, ma, b):
    """Trên hay dưới đường trung bình, có vùng đệm b hai bên: đang ở bên nào thì ở lại tới khi vượt hẳn sang bên kia."""
    out, on = np.empty(len(c), bool), True
    for t in range(len(c)):
        if np.isfinite(ma[t]):
            if c[t] > ma[t] * (1 + b):
                on = True
            elif c[t] < ma[t] * (1 - b):
                on = False
        out[t] = on
    return out


def slow(on, n):
    """Chỉ đổi khi tín hiệu mới đã giữ nguyên n phiên liền."""
    out, now, run = np.empty(len(on), bool), True, 0
    for t, x in enumerate(on):
        run = run + 1 if x != now else 0
        if run >= n:
            now, run = bool(x), 0
        out[t] = now
    return out


def usual(vol, start=250):
    """Mức biến động thường gặp: trung vị của mọi phiên đã qua, tính lại từng phiên."""
    out = np.full(len(vol), np.nan)
    good = np.where(np.isfinite(vol))[0]
    for t in range(start, len(vol)):
        if t % 20 == 0 or not np.isfinite(out[t - 1]):
            out[t] = np.median(vol[good[good <= t]])
        else:
            out[t] = out[t - 1]
    return out


def rules(c, high=None):
    """Mọi quy tắc tính từ một chỉ số. c: giá đóng cửa."""
    r = np.concatenate([[0], np.diff(np.log(c))])
    m = {n: F.mean(c, n) for n in (50, 100, 200)}
    v20, v60 = F.std(r, 20), F.std(r, 60)
    up = np.where(np.isfinite(m[200]), c > m[200], True)
    peak = np.array([c[max(0, t - 249):t + 1].max() for t in range(len(c))])
    half = lambda on, low=0.5: np.where(on, 1.0, low)
    aim, aim60 = usual(v20), usual(v60)
    vt = np.clip(aim / v20, 0.25, 1)
    return {
        "dưới MA200 còn một nửa (bản hiện tại)": half(up), "dưới MA200 đứng ngoài": half(up, 0.0), "MA200, vùng đệm 3%, còn một nửa": half(band(c, m[200], 0.03)), "MA200, vùng đệm 3%, đứng ngoài": half(band(c, m[200], 0.03), 0.0),
        "MA200, đợi 5 phiên, còn một nửa": half(slow(up, 5)), "MA200, đợi 5 phiên, đứng ngoài": half(slow(up, 5), 0.0), "dưới MA100 còn một nửa": half(np.where(np.isfinite(m[100]), c > m[100], True)),
        "MA50 dưới MA200 còn một nửa": half(np.where(np.isfinite(m[200]), m[50] > m[200], True)), "mục tiêu biến động 20 phiên": hold(vt), "mục tiêu biến động 60 phiên": hold(np.clip(aim60 / v60, 0.25, 1)),
        "mục tiêu biến động và MA200 còn một nửa": hold(vt * half(up)), "biến động cao hoặc dưới MA200 còn một nửa": half(up & ~(v20 > 1.5 * aim)), "biến động cao và dưới MA200 đứng ngoài, một trong hai còn một nửa": 0.5 * up + 0.5 * ~(v20 > 1.3 * aim),
        "cách đỉnh 250 phiên quá 10% còn một nửa": half(c > 0.9 * peak), "cách đỉnh 250 phiên quá 15% còn một nửa": half(c > 0.85 * peak)}


# ---------- trên chính chỉ số ----------

def ride(o, c, e, buy, sell):
    """Cầm chỉ số với tỷ lệ e[t] quyết ở cuối phiên t, đổi ở giá mở cửa phiên sau. Tiền mặt không lãi."""
    nav, w, out = 1.0, 0.0, np.ones(len(c))
    for t in range(1, len(c)):
        g = o[t] / c[t - 1]
        nav, w = nav * (1 + w * (g - 1)), w * g / (1 + w * (g - 1))
        if abs(e[t - 1] - w) > 0.02 and (t == 1 or e[t - 1] != e[t - 2] or abs(e[t - 1] - w) > 0.1):
            d = e[t - 1] - w
            nav *= 1 - (d * buy if d > 0 else -d * sell)
            w = e[t - 1]
        g = c[t] / o[t]
        nav, w = nav * (1 + w * (g - 1)), w * g / (1 + w * (g - 1))
        out[t] = nav
    return out


def on_index():
    d, c, h, l, o = fans.index_series()
    o = np.where((o > 0) & (np.abs(o / np.concatenate([[c[0]], c[:-1]]) - 1) < 0.08), o, np.concatenate([[c[0]], c[:-1]]))
    with np.load(data.HOME / "gia" / "chung" / "coin-BTC.npz") as z:
        k = z["d"] < data.HOLDOUT
        btc = z["d"][k], z["c"][k].astype(float), z["o"][k].astype(float)
    with np.load(data.HOME / "gia" / "chung" / "fred-NASDAQCOM-dai.npz") as z:
        k = z["d"] < data.HOLDOUT
        us = z["d"][k], z["v"][k].astype(float), z["v"][k].astype(float)      # không có giá mở cửa nên khớp ở giá đóng cửa phiên sau
    R = rules(c)
    parts = (("VN-Index 2001-2014", d, c, o, R, 20010801, 20150101, 0.0025, 0.0035, 250), ("VN-Index 2015-2025", d, c, o, R, 20150101, 20260101, 0.0025, 0.0035, 250), ("BTC 2018-2025", *btc, rules(btc[1]), 20180601, 20260101, 0.002, 0.003, 365),
             ("Nasdaq 1972-2025", *us, rules(us[1]), 19720101, 20260101, 0.0025, 0.0035, 252), ("Nasdaq 1972-1999", *us, rules(us[1]), 19720101, 20000101, 0.0025, 0.0035, 252), ("Nasdaq 2000-2025", *us, rules(us[1]), 20000101, 20260101, 0.0025, 0.0035, 252))
    BOX.mkdir(parents=True, exist_ok=True)
    keep = {}
    for part, d, c, o, R, a, b, buy, sell, yr in parts:
        i, j = np.searchsorted(d, (a, b))
        years = (j - i) / yr
        run = lambda e: ride(o[i - 1:j], c[i - 1:j], e[i - 1:j], buy, sell)
        line = lambda nav: (nav[-1] ** (1 / years) - 1, np.diff(np.log(nav)).mean() / np.diff(np.log(nav)).std() * np.sqrt(yr), stats._fall(nav))
        full = line(run(np.ones(len(c))))
        print(f"\n{part}: mua giữ {full[0] * 100:.1f}% mỗi năm, Sharpe {full[1]:.2f}, sụt {full[2] * 100:.0f}%")
        for name, e in R.items():
            nav = run(e)
            mean = float(e[i - 1:j - 1].mean())
            x, y = line(nav), line(run(np.full(len(c), mean)))
            keep[f"{part}|{name}"] = [round(float(v), 4) for v in (*x, mean, *y)]
            stats.note("5 " + part, name, lai=x[0], sharpe=x[1], sut=x[2], co_phieu=mean, sut_giu_co_dinh=y[2], lai_giu_co_dinh=y[0])
            print(f"{name[:72]:72s} {x[0] * 100:5.1f}% Sharpe {x[1]:5.2f} sụt {x[2] * 100:4.0f}% giữ {mean * 100:3.0f}% | giữ cố định như vậy: {y[0] * 100:5.1f}% sụt {y[2] * 100:4.0f}%")
    (BOX / "chi-so.json").write_text(json.dumps(keep, ensure_ascii=False, indent=0), encoding="utf-8")


# ---------- trên danh mục xếp hạng ----------

class Book:
    """Danh mục gốc để thử: Top 10 hoặc nhóm 10% của bảng xếp hạng đã học lại từng năm."""

    def __init__(self, kind, book, name=None, start=20150101, end=None):
        self.q = rank.Task(kind)
        self.J = rank.Judge(self.q, start, end)
        self.name = name or rank.lead(kind)
        self.S = None if book == "moi-ma" else self.J.table(rank.points(self.q, self.name))
        self.pick = sim.everything(self.J.ok) if book == "moi-ma" else sim.top(self.S, self.J.ok, **({"k": 10} if book == "top10" else {"share": 0.1}))
        self.part = f"5 {book}" + ("" if name is None else f" theo {name}") + ("" if kind == "that" else f" {kind}") + ("" if end is None else f" {start // 10000}-{end // 10000 - 1}")
        P = self.q.P
        d, c, *_ = fans.index_series()
        self.at = np.searchsorted(d, P.dates)
        self.R = {k: v[self.at] for k, v in rules(c).items()}
        # hai quy tắc đọc cả thị trường thay vì đọc riêng VN-Index
        raw = np.load(data.HOME / "dac-trung" / kind / "raw.npy", mmap_mode="r")
        ma50, mr = np.asarray(raw[:, F.STOCK.index("ma50")]), np.load(data.HOME / "dac-trung" / kind / "mr.npy").astype(float)
        wide = np.array([np.mean(ma50[a:b] > 0) if b - a >= 20 else 0.5 for a, b in zip(self.q.day[:-1], self.q.day[1:])])
        ew = np.cumprod(1 + mr)
        half = lambda on, low=0.5: np.where(on, 1.0, low)
        self.R["dưới 40% số mã trên MA50 còn một nửa"] = half(slow(wide > 0.4, 3))
        self.R["rổ chia đều dưới MA200 còn một nửa"] = half(np.nan_to_num(ew / F.mean(ew, 200), nan=2.0) > 1)
        self.R["rổ chia đều dưới MA200 đứng ngoài"] = half(np.nan_to_num(ew / F.mean(ew, 200), nan=2.0) > 1, 0.0)
        self.full = self.run()

    def run(self, expo=None, pick=None, **more):
        return self.J.run(pick or self.pick, expo=expo, **more)

    def line(self, name, r, log=True):
        m = stats.measure(*r[:3], years=self.J.years)
        if log:
            stats.note(self.part, name, lai=m["lai"], sharpe=m["sharpe"], sut=m["sut"], co_phieu=m["co_phieu"], vong_quay=m["vong_quay"])
        return m


def fall_gap(a, b):
    """Mức sụt sâu nhất của a nhẹ hơn b bao nhiêu, trên cùng các đường giá bốc lại."""
    x, y = (stats.fall_draws(n, FALL_BLOCK, FALL_TIMES) for n in (a, b))
    d = x - y
    return float(np.median(d)), float(np.quantile(d, 0.05)), float(np.quantile(d, 0.95)), float(np.mean(d <= 0))


def compare(B, runs):
    """Bảng kết quả: mỗi quy tắc so với mua đủ và so với giữ cố định cùng lượng cổ phiếu."""
    full = stats.measure(*B.full[:3], years=B.J.years)
    print(f"{B.part}, {B.name}: mua đủ {full}")
    g0, out, D, names = stats.growth(B.full[0]), {}, [], []
    for name, r in runs.items():
        m = B.line(name, r)
        same = B.run(np.full(B.q.P.T, min(1.0, m["co_phieu"] / full["co_phieu"])))
        s, gap = stats.measure(*same[:3], years=B.J.years), fall_gap(r[0], same[0])
        g = stats.growth(r[0]) - stats.growth(same[0])
        D.append(g)
        names.append(name)
        keeps = np.log1p(m["lai"]) / np.log1p(full["lai"])
        out[name] = {**m, "giu_lai": keeps, "co_dinh": s, "sut_nhe_hon": gap, "hon_mua_du": float((stats.growth(r[0]) - g0).mean() * stats.YEAR)}
        print(f"{name[:66]:66s} {m['lai'] * 100:5.1f}% Sharpe {m['sharpe']:.2f} sụt {m['sut'] * 100:4.0f}% giữ {m['co_phieu'] * 100:3.0f}% quay {m['vong_quay']:4.1f} | còn {keeps * 100:3.0f}% lãi | giữ cố định: {s['lai'] * 100:5.1f}% sụt {s['sut'] * 100:4.0f}% | sụt nhẹ hơn {gap[0] * 100:+5.1f} [{gap[1] * 100:+5.1f}, {gap[2] * 100:+5.1f}] điểm, sai {gap[3] * 100:3.0f}% số lần", flush=True)
    print("lãi hơn giữ cố định cùng lượng cổ phiếu, mỗi năm:")
    for r in stats.versus(np.stack(D, 1), names, block=120, scale=stats.YEAR):
        print(f"  {r['ten'][:66]:66s} {r['hon'] * 100:+5.1f}% [{r['thap'] * 100:+5.1f}, {r['cao'] * 100:+5.1f}] p một {r['p_mot']:.3f} p cả bộ {r['p_nhieu']:.3f}")
    print("so thẳng với mua đủ, chia đều, không dừng lỗ:")
    for r in stats.versus(np.stack([stats.growth(r[0]) - g0 for r in runs.values()], 1), list(runs), block=120, scale=stats.YEAR):
        gap = fall_gap(runs[r["ten"]][0], B.full[0])
        out[r["ten"]]["so_mua_du"] = [r["hon"], r["thap"], r["cao"], *gap]
        print(f"  {r['ten'][:66]:66s} lãi {r['hon'] * 100:+5.1f}% [{r['thap'] * 100:+5.1f}, {r['cao'] * 100:+5.1f}] | sụt nhẹ hơn {gap[0] * 100:+5.1f} [{gap[1] * 100:+5.1f}, {gap[2] * 100:+5.1f}] điểm")
    for now in [k for k in runs if k.endswith(("(bản hiện tại)", "(mặc định của phần mềm)"))]:
        rest = [k for k in runs if k != now and not k.startswith("giữ cố định")]
        g = stats.growth(runs[now][0])
        print(f"so thẳng với “{now}”:")
        for r in stats.versus(np.stack([stats.growth(runs[k][0]) - g for k in rest], 1), rest, block=120, scale=stats.YEAR):
            gap = fall_gap(runs[r["ten"]][0], runs[now][0])
            out[r["ten"]]["so " + now] = [r["hon"], r["thap"], r["cao"], r["p_nhieu"], *gap]
            print(f"  {r['ten'][:66]:66s} lãi {r['hon'] * 100:+5.1f}% [{r['thap'] * 100:+5.1f}, {r['cao'] * 100:+5.1f}] p cả bộ {r['p_nhieu']:.3f} | sụt nhẹ hơn {gap[0] * 100:+5.1f} [{gap[1] * 100:+5.1f}, {gap[2] * 100:+5.1f}] điểm, sai {gap[3] * 100:3.0f}% số lần")
    return out


def capped(S, ok, group, k=10, most=2):
    """Top k nhưng mỗi ngành nhiều nhất most mã."""
    def picks(t):
        j = np.where(ok[t] & np.isfinite(S[t]))[0]
        got, n = [], {}
        for x in j[np.argsort(-S[t, j], kind="stable")]:
            g = int(group[x])
            if g and n.get(g, 0) >= most:
                continue
            n[g] = n.get(g, 0) + 1
            got.append(x)
            if len(got) == k:
                break
        return np.array(got, np.int64), np.full(len(got), 1.0 / k)
    return picks


def weighted(pick, W, limit=0.25):
    """Đổi tỷ trọng chia đều thành tỷ trọng theo W[t, mã], tổng không quá 1, mỗi mã không quá limit."""
    def picks(t):
        j, _ = pick(t)
        w = np.minimum(np.nan_to_num(W[t, j]), limit)
        return j, w / max(1.0, w.sum())
    return picks


def both(a, b):
    """Nửa tiền theo danh sách a, nửa tiền theo danh sách b."""
    def picks(t):
        w = {}
        for p in (a, b):
            for j, x in zip(*p(t)):
                w[int(j)] = w.get(int(j), 0.0) + x / 2
        return np.fromiter(w, np.int64, len(w)), np.fromiter(w.values(), float, len(w))
    return picks


def atr(P):
    """ATR 14 phiên như signals.py, tính trên các phiên có giao dịch của từng mã, nghìn đồng."""
    out = np.full((P.T, P.N), np.nan, np.float32)
    for j in range(P.N):
        p = np.where(np.isfinite(P.C[:, j]))[0]
        if len(p) > 20:
            h, l, c = (x[p, j].astype(float) for x in (P.H, P.L, P.C))
            q = np.concatenate([[c[0]], c[:-1]])
            tr, a = np.maximum(h, q) - np.minimum(l, q), np.empty(len(p))
            a[:14] = tr[:14].mean()
            for i in range(14, len(p)):
                a[i] = (a[i - 1] * 13 + tr[i]) / 14
            out[p, j] = a
    last = np.maximum.accumulate(np.where(np.isfinite(out), np.arange(P.T)[:, None], 0), 0)
    return np.nan_to_num(np.take_along_axis(out, last, 0))


def spread(kind, book, name=None, **when):
    """Số mã, giới hạn ngành, cách chia tiền và dừng lỗ, đều trên cùng một bảng xếp hạng."""
    B = Book(kind, book, name, **when)
    S, ok, P, group = B.S, B.J.ok, B.q.P, B.q.group
    A = atr(P)
    X = A / np.where(np.isfinite(P.C), P.C, np.inf)      # ATR theo phần trăm giá
    runs = {"5 mã": B.run(pick=sim.top(S, ok, k=5)), "20 mã": B.run(pick=sim.top(S, ok, k=20)), "30 mã": B.run(pick=sim.top(S, ok, k=30)), "10 mã, mỗi ngành tối đa 2": B.run(pick=capped(S, ok, group)), "20 mã, mỗi ngành tối đa 3": B.run(pick=capped(S, ok, group, 20, 3)),
            "10 mã, chia ngược với ATR": B.run(pick=weighted(B.pick, np.where(X > 0, 0.1 * 0.03 / np.maximum(X, 0.005), 0))),
            "mỗi lệnh rủi ro 1%, dừng lỗ 2,5 ATR (mặc định của phần mềm)": B.run(pick=weighted(B.pick, np.where(X > 0, 0.01 / (signals.STOP_ATR * np.maximum(X, 0.005) + 0.004), 0)), atr=A, stop0=signals.STOP_ATR, trail=signals.TRAIL_ATR),
            "mỗi lệnh rủi ro 1%, không dừng lỗ": B.run(pick=weighted(B.pick, np.where(X > 0, 0.01 / (signals.STOP_ATR * np.maximum(X, 0.005) + 0.004), 0))),
            "tổng rủi ro 6% chia cho 10 mã, có dừng lỗ": B.run(pick=weighted(B.pick, np.where(X > 0, 0.006 / (signals.STOP_ATR * np.maximum(X, 0.005) + 0.004), 0)), atr=A, stop0=signals.STOP_ATR, trail=signals.TRAIL_ATR),
            "dừng lỗ 2,5 ATR và kéo theo 4 ATR (bản hiện tại)": B.run(atr=A, stop0=signals.STOP_ATR, trail=signals.TRAIL_ATR), "chỉ dừng lỗ 2,5 ATR": B.run(atr=A, stop0=2.5), "chỉ kéo theo 4 ATR": B.run(atr=A, trail=4.0), "dừng lỗ 4 ATR và kéo theo 6 ATR": B.run(atr=A, stop0=4.0, trail=6.0)}
    if name is None:
        easy = B.J.table(rank.points(B.q, EASY))
        runs["nửa tiền theo bảng xếp hạng, nửa tiền theo gần đỉnh và dao động thấp, 10 mã mỗi bên"] = B.run(pick=both(sim.top(S, ok, k=10), sim.top(easy, ok, k=10)))
        runs["5 mã theo bảng xếp hạng, 5 mã gần đỉnh và dao động thấp"] = B.run(pick=both(sim.top(S, ok, k=5), sim.top(easy, ok, k=5)))
    return compare(B, runs)


def size(kind, book, name=None, **when):
    B = Book(kind, book, name, **when)
    runs = {"giữ cố định 75%": B.run(np.full(B.q.P.T, 0.75)), "giữ cố định 50%": B.run(np.full(B.q.P.T, 0.5)), **{k: B.run(v) for k, v in B.R.items()}}
    return compare(B, runs)


EASY = "gần đỉnh và dao động thấp"


def before(kind):
    """2009-2014: mốc đơn giản không cần huấn luyện nên chấm được. Trước 2013 nguồn không có giá trần sàn nên bỏ qua trần sàn."""
    when = {"start": 20090101, "end": 20150101}
    return {"quy mô": size(kind, "top10", EASY, **when), "chia tiền": spread(kind, "top10", EASY, **when), "quy mô, mọi mã": size(kind, "moi-ma", **when)}


def whole(kind):
    """Cả 17 năm trên mốc đơn giản, để có nhiều đợt sụt hơn."""
    when = {"start": 20090101, "end": data.HOLDOUT}
    return {"quy mô": size(kind, "top10", EASY, **when), "chia tiền": spread(kind, "top10", EASY, **when)}


def blend(kind, name=None):
    """Danh sách ghép chốt trước khi xem kết quả: hai cách chia tiền tốt nhất, nhân với hai cách giảm quy mô."""
    B = Book(kind, "top10", name)
    A = atr(B.q.P)
    X = A / np.where(np.isfinite(B.q.P.C), B.q.P.C, np.inf)
    W = np.where(X > 0, 0.1 * 0.03 / np.maximum(X, 0.005), 0)
    easy = sim.top(B.J.table(rank.points(B.q, EASY)), B.J.ok, k=10)
    books = {"Top 10": B.pick, "chia ngược với ATR": weighted(B.pick, W), "nửa bảng xếp hạng nửa đơn giản": both(B.pick, easy), "nửa nửa, chia ngược với ATR": both(weighted(B.pick, W), weighted(easy, W))}
    sizes = {"mua đủ": None, "VN-Index dưới MA200 còn một nửa": B.R["dưới MA200 còn một nửa (bản hiện tại)"], "rổ chia đều dưới MA200 còn một nửa": B.R["rổ chia đều dưới MA200 còn một nửa"]}
    return compare(B, {f"{a} + {b}": B.run(e, pick=p) for a, p in books.items() for b, e in sizes.items() if (a, b) != ("Top 10", "mua đủ")})


def recipe(kind, name=None):
    """Trọn gói cho người dùng, danh sách chốt trước khi xem kết quả: mã còn trong 30% đầu bảng thì giữ, rồi thêm từng cách giảm quy mô."""
    B = Book(kind, "top10", name)
    sizes = {"mua đủ": None, **{k: B.R[k] for k in ("dưới MA200 còn một nửa (bản hiện tại)", "MA200, đợi 5 phiên, còn một nửa", "rổ chia đều dưới MA200 còn một nửa")}}
    return compare(B, {f"chỉ bán khi rớt khỏi 30% đầu, {k}": B.run(e, pick=rank.sticky(B.S, B.J.ok, k=10)) for k, e in sizes.items()})


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    began = time.time()
    if sys.argv[1] == "chi-so":
        on_index()
    else:
        BOX.mkdir(parents=True, exist_ok=True)
        got = {"quy-mo": size, "chia-tien": spread, "ghep": blend, "tron-goi": recipe, "truoc": before, "dai": whole}[sys.argv[1]](*sys.argv[2:5])
        (BOX / f"{'-'.join(sys.argv[1:5])}.json").write_text(json.dumps(got, ensure_ascii=False, indent=0, default=float), encoding="utf-8")
    print(f"{time.time() - began:.0f} giây")
