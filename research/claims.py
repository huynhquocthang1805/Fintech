"""Các con số phần mềm đang nói với người dùng có còn đúng không, khi mô hình được học lại từng năm và chấm trên đủ mã.

    python research/claims.py that

So từng ô với ho-so.json và nen.json. Lãi ở đây chưa trừ phí, giống cách phần mềm ghi “hơn trung bình thị trường”.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

import rank      # đặt đường dẫn tới phần mềm và số luồng
import fans
import feats
import stats
from core import signals
from core.ml import features as F

ML = Path(__file__).resolve().parents[1] / "server/core/ml"


def cells(q, value, masks, a):
    """Trung bình từng phiên rồi trung bình các phiên, cho từng nhóm dòng. Trả về (phần hơn, t, số phiên)."""
    T, out = q.P.T, {}
    for name, m in masks.items():
        m = m & np.isfinite(value)
        n, s = np.bincount(q.t[m], minlength=T)[a:].astype(float), np.bincount(q.t[m], value[m], T)[a:]
        d = np.where(n > 0, s / np.maximum(n, 1), np.nan)
        c = stats.mean_ci(d)
        out[name] = (c["tb"], c["tb"] / max(c["sai_so"], 1e-9), int((n > 0).sum()))
    return out


def main(kind):
    book, nen = (json.loads((ML / f).read_text(encoding="utf-8")) for f in ("ho-so.json", "nen.json"))
    q = rank.Task(kind)
    P, use = q.P, rank.lead(kind)
    a, a18 = P.row(20150101), P.row(20180101)
    score = feats.dayrank(rank.points(q, use), q.day)
    over = q.ret - (np.bincount(q.t, np.nan_to_num(q.ret), P.T) / np.maximum(np.bincount(q.t, np.isfinite(q.ret), P.T), 1))[q.t]
    k = np.clip(((0.5 - score) * 10).astype(int), 0, 9)                       # 0 là nhóm đứng đầu
    fine = np.isfinite(score) & np.isfinite(over)
    print(f"{use}: mười nhóm theo hạng, xác suất hơn trung bình và phần hơn sau 20 phiên")
    win = cells(q, (over > 0).astype(float), {i: fine & (k == i) for i in range(10)}, a)
    edge = cells(q, over, {i: fine & (k == i) for i in range(10)}, a)
    for i in range(10):
        c = book["calibration"][i]
        print(f"  nhóm {i + 1:2d}: đo lại {win[i][0] * 100:4.1f}% và {edge[i][0] * 100:+5.2f}% (t {edge[i][1]:+.1f}) | phần mềm ghi {c['prob'] * 100:4.1f}% và {c['edge'] * 100:+5.2f}%")
    # trên và dưới MA200
    d, c, *_ = fans.index_series()
    at = np.searchsorted(d, P.dates)
    up = (c > F.mean(c, 200))[at][q.t]
    rich = P.liquid(rank.TRADE)[q.t, q.j]
    S = np.where(rich & fine, score, -9)
    first = np.zeros(len(S), bool)
    for t in range(a, P.T):
        i = np.arange(q.day[t], q.day[t + 1])
        if len(i):
            o = i[np.argsort(-S[i], kind="stable")[:10]]
            first[o[S[o] > -9]] = True
    side = cells(q, over, {"trên MA200": first & up, "dưới MA200": first & ~up}, a)
    for name, key in (("trên MA200", "up"), ("dưới MA200", "down")):
        r = book["tested"]["side"][key]
        print(f"10 mã đứng đầu, VN-Index {name}: đo lại {side[name][0] * 100:+.2f}% (t {side[name][1]:.1f}, {side[name][2]} phiên) | phần mềm ghi {r['edge'] * 100:+.2f}% (t {r['t']}, {r['days']} phiên)")
    # ghép với quy tắc kỹ thuật
    tech = rank.have(kind, "điểm kỹ thuật")
    if tech is not None:
        g = np.searchsorted((0.1, 0.3, 0.7, 0.9), 0.5 - score)
        rule = {"buy": tech >= signals.BUY_AT, "flat": (tech > signals.SELL_AT) & (tech < signals.BUY_AT), "sell": tech <= signals.SELL_AT}
        got, rec, big = [], [], []
        for s, m in (("up", up), ("down", ~up)):
            for r, n in rule.items():
                x = cells(q, over, {i: fine & m & n & (g == i) for i in range(5)}, a18)
                for i in range(5):
                    w = book["cross"][s][r][i]
                    got.append(x[i][0]), rec.append(w["edge"])
                    if abs(w["t"]) >= 2 and w["days"] >= 200:
                        big.append((s, r, i + 1, w["edge"], w["t"], round(x[i][0], 4), round(x[i][1], 1)))
        print(f"30 ô ghép hạng, quy tắc kỹ thuật và MA200 từ 2018: tương quan với số đã ghi {np.corrcoef(got, rec)[0, 1]:.2f}")
        for x in big:
            print(f"   ô phần mềm cho là chắc: {x[0]} {x[1]} nhóm {x[2]}: ghi {x[3] * 100:+.1f}% (t {x[4]}) | đo lại {x[5] * 100:+.1f}% (t {x[6]})")
        ic = {n: round(float(np.nanmean(stats.daily_ic(feats.dayrank(tech, q.day), feats.dayrank(q.ret, q.day), q.day)[P.row(b):P.row(e) if e < 20260101 else P.T])), 3) for n, b, e in (("2015-2025", 20150101, 20260101), ("2015-2019", 20150101, 20200101), ("2020-2025", 20200101, 20260101))}
        print("điểm kỹ thuật: IC 20 phiên", ic)
        flat = cells(q, over, {n: m & np.isfinite(tech) for n, m in rule.items()}, a)
        print("   sau khi quy tắc báo mua, đứng ngoài, bán, 20 phiên sau hơn trung bình:", {n: f"{v[0] * 100:+.2f}% (t {v[1]:.1f})" for n, v in flat.items()})
    # ngành
    group, names = q.group[q.j], np.unique(q.group[q.group > 0])
    top, all_, ics = np.full(P.T, np.nan), np.full(P.T, np.nan), []
    for t in range(a, P.T):
        i = np.arange(q.day[t], q.day[t + 1])
        i = i[fine[i]]
        rows = [(score[i][group[i] == n].mean(), over[i][group[i] == n].mean()) for n in names if (group[i] == n).sum() >= 3]
        if len(rows) >= 8:
            x = np.array(rows)
            o = np.argsort(-x[:, 0])
            top[t] = x[o[:4], 1].mean()
            ics.append(np.corrcoef(np.argsort(np.argsort(x[:, 0])), np.argsort(np.argsort(x[:, 1])))[0, 1])
    m, r = stats.mean_ci(top[a:], scale=stats.YEAR / 20), book["tested"]["sector"]
    print(f"bốn ngành điểm cao nhất hơn thị trường {m['tb'] * 100:+.1f}% mỗi năm [{m['thap'] * 100:+.1f}, {m['cao'] * 100:+.1f}], IC ngành {np.mean(ics):.3f} | phần mềm ghi {r['year'] * 100:+.1f}%, IC {r['ic']}")
    # điểm nến
    ns = rank.have(kind, "điểm nến (bản hiện tại)")
    if ns is not None:
        r5 = feats.forward(P, 5)[q.t, q.j]
        o5 = r5 - (np.bincount(q.t, np.nan_to_num(r5), P.T) / np.maximum(np.bincount(q.t, np.isfinite(r5), P.T), 1))[q.t]
        N = feats.dayrank(ns, q.day)
        kn = np.clip(((N + 0.5) * 10).astype(int), 0, 9)
        x = cells(q, o5, {i: np.isfinite(N) & (kn == i) for i in range(10)}, a)
        print("điểm nến, mười nhóm từ thấp tới cao, phần hơn sau 5 phiên:")
        print("   đo lại     ", [f"{x[i][0] * 100:+.2f}" for i in range(10)])
        print("   phần mềm ghi", [f"{c['edge'] * 100:+.2f}" for c in nen["cal"]])
        part = {"nến 30% đầu": N > 0.2, "nến giữa": (N <= 0.2) & (N > -0.2), "nến 30% cuối": N <= -0.2}
        for h, rr in ((5, o5), (20, over)):
            for name, m2 in part.items():
                y = cells(q, rr, {i: fine & m2 & (np.searchsorted((0.1, 0.3, 0.7, 0.9), 0.5 - score) == i) for i in range(2)}, a)
                w = nen["cross"][str(h)][name]
                print(f"   mã đầu bảng xếp hạng, {name}, {h} phiên sau: đo lại {y[0][0] * 100:+.2f}% (t {y[0][1]:.1f}) và {y[1][0] * 100:+.2f}% | phần mềm ghi {w[0]['edge'] * 100:+.2f}% và {w[1]['edge'] * 100:+.2f}%")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1])
