"""Phần 1: vì sao số đo lại khác hay giống số phần mềm tự ghi. Đổi từng điều kiện một, giữ nguyên mô hình.

    python research/replay.py [bản]        bản: tên trong rank.py, bỏ trống thì lấy bản gộp đủ nhất đang có
    python research/replay.py dau-van      tìm xem phần mềm đã chấm trên tập mã nào

Cách cũ của phần mềm: thanh khoản tính bằng giá điều chỉnh nhân khối lượng gốc, danh sách mã thiếu hết các mã hủy niêm yết trước 2022, mỗi vòng 20 phiên
trừ gộp 0,6% dù có đổi mã hay không, không xét trần sàn.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

import rank
import feats
import sim
import stats

ROOT = Path(__file__).resolve().parents[1]


def sleeves(q, J, score, ok, cost=0.006, k=10):
    """Đúng cách cũ: mỗi 20 phiên mua đều k mã đứng đầu, bán hết ở phiên thứ 20, trừ cost mỗi vòng. Trả về lãi mỗi năm và mức sụt của từng lịch, và của đường gộp 20 lịch."""
    P, S = q.P, J.table(score)
    R = feats.forward(P, 20)
    top, base = [], []
    for t in range(J.a - 1, P.T - 20):
        j = np.where(ok[t] & np.isfinite(S[t]) & np.isfinite(R[t]))[0]
        o = j[np.argsort(-S[t, j], kind="stable")[:k]]
        top.append(np.mean(R[t, o]) - cost)
        base.append(np.mean(R[t, j]) - cost)
    out = {}
    for name, x in (("top", np.array(top)), ("all", np.array(base))):
        nav = np.array([np.cumprod(1 + x[i::20])[: len(x) // 20] for i in range(20)])
        years = nav.shape[1] * 20 / stats.YEAR
        whole = nav.mean(0)
        out[name] = {"lai": float((nav[:, -1] ** (1 / years) - 1).mean()), "sut": float(np.mean([stats._fall(n) for n in nav])), "sut_duong_gop": float(stats._fall(whole))}
    return out


def fingerprint():
    """Phần mềm đã chấm trên những mã nào? Lãi từng năm của rổ mọi mã không phụ thuộc mô hình, nên so được với số đã ghi."""
    import data
    book = json.loads((ROOT / "server/core/ml/ho-so.json").read_text(encoding="utf-8"))
    P, said = data.Panel(), book["tested"]
    f = np.where(np.isfinite(P.RAWC / P.C), P.RAWC / P.C, 1)
    live = np.isfinite(P.C)
    old = live & (np.cumsum(live, 0) > 250)
    v = np.cumsum(np.vstack([np.zeros((1, P.N)), np.nan_to_num(P.C * P.V / f * 1000)]).astype(float), 0)
    w = np.cumsum(np.vstack([np.zeros((1, P.N)), np.nan_to_num(P.VAL)]).astype(float), 0)
    app, real = np.zeros((P.T, P.N)), np.zeros((P.T, P.N))
    app[19:], real[19:] = (v[20:] - v[:-20]) / 20, (w[20:] - w[:-20]) / 20
    core, listed = (np.array([s in set(book[k]) for s in P.names])[None] for k in ("core", "groups"))
    R = feats.forward(P, 20)
    a = P.row(20150101)
    sets = {"từ 1 tỷ, công thức phần mềm": app >= 1e9, "từ 5 tỷ, công thức phần mềm": app >= 5e9, "từ 1 tỷ hoặc nhóm 204 mã gốc": (app >= 1e9) | core, "từ 5 tỷ hoặc nhóm 204 mã gốc": (app >= 5e9) | core, "chỉ nhóm 204 mã gốc": np.repeat(core, P.T, 0),
            "từ 1 tỷ, có trong danh sách ngành": (app >= 1e9) & listed, "từ 1 tỷ, giá trị thật": real >= 1e9, "từ 1 tỷ, còn niêm yết": (app >= 1e9) & P.alive[None], "nhóm gốc và từ 1 tỷ": (app >= 1e9) & core}
    rec = {y["year"]: y["all"] for y in said["years"]}
    print(f"số đã ghi: {said['width']} mã mỗi phiên, từng năm", {y: round(x, 2) for y, x in rec.items()})
    years = P.dates // 10000
    for name, ok in sets.items():
        ok = ok & old
        r = np.array([np.nanmean(np.where(ok[t], R[t], np.nan)) if t < P.T - 20 else np.nan for t in range(a, P.T)])
        for cost in (0.006, 0.0):
            day = np.log1p(r - cost) / 20                      # rải lãi của từng vòng đều cho 20 phiên, rồi lấy trung bình các lịch
            path = np.array([np.nanmean(day[max(0, i - 19):i + 1]) for i in range(len(day))])
            by = {int(y): float(np.exp(np.nansum(path[years[a:] == y])) - 1) for y in np.unique(years[a:])}
            gap = np.mean([abs(by[y] - rec[y]) for y in by])
            print(f"{name:36s} trừ {cost * 100:.1f}% mỗi vòng: {ok[a:].sum(1).mean():.0f} mã, lệch trung bình {gap * 100:4.1f} điểm |", {y: round(x, 2) for y, x in by.items()})


def main(name=None):
    if name == "dau-van":
        return fingerprint()
    book = json.loads((ROOT / "server/core/ml/ho-so.json").read_text(encoding="utf-8"))
    years = book["tested"]["years"]
    get = lambda k: np.prod([1 + v[k] for v in years if v["year"] <= 2025]) ** (1 / 11) - 1
    print("số phần mềm ghi, cắt còn 2015-2025:", {k: round(float(get(k)), 4) for k in ("top", "all", "index")})
    rows = []
    for kind in ("that", "nhu-cu"):
        use = name or rank.lead(kind)
        try:
            q = rank.Task(kind)
            score = rank.points(q, use)
        except SystemExit as e:
            print(e)
            continue
        J = rank.Judge(q)
        P = q.P
        rich = np.zeros((P.T, P.N), bool)
        rich[q.t, q.j] = True                                             # đủ 1 tỷ theo công thức của chính bảng đặc trưng
        if kind == "nhu-cu":                                              # 5 tỷ theo công thức của phần mềm
            f = np.where(np.isfinite(P.RAWC / P.C), P.RAWC / P.C, 1)
            v = np.cumsum(np.vstack([np.zeros((1, P.N)), np.nan_to_num(P.C * P.V / f * 1000)]).astype(float), 0)
            five = np.zeros((P.T, P.N), bool)
            five[19:] = (v[20:] - v[:-20]) / 20 >= 5e9
            J.ok = rich & five
        listed, core = (np.array([s in set(book[k]) for s in P.names])[None] for k in ("groups", "core"))
        flat = sim.Market(P, flat_cost=0.006)
        ic = float(np.nanmean(J.ic(score)))

        def line(label, ok, M=None, k=10, **more):
            M = M or J.M
            S = J.table(score)
            a, b = sim.simulate(M, sim.top(S, ok, k=k), J.a, J.b, **more), sim.simulate(M, sim.everything(ok), J.a, J.b, **more)
            x, y = stats.measure(*a[:3], years=J.years), stats.measure(*b[:3], years=J.years)
            rows.append((kind, label, x, y))
            stats.note("1 đối chiếu", f"{use}, {kind}: {label}", lai_top10=x["lai"], sut_top10=x["sut"], lai_moi_ma=y["lai"], sut_moi_ma=y["sut"])
            print(f"{kind:7s} {label:66s} Top 10 {x['lai'] * 100:5.1f}% Sharpe {x['sharpe']:.2f} sụt {x['sut'] * 100:4.0f}% | mọi mã {y['lai'] * 100:5.1f}% sụt {y['sut'] * 100:4.0f}% | số mã mỗi phiên {ok[J.a:J.b].sum(1).mean():.0f}", flush=True)
        print(f"\n{use}, bảng {kind}: IC {ic:.4f}, trung bình {np.diff(q.day)[J.a:J.b].mean():.0f} mã được xếp hạng mỗi phiên")
        line("theo luật đo: mua từ 5 tỷ, phí thật, trần sàn, đủ mã đã hủy", J.ok)
        line("chỉ các mã có trong danh sách ngành của phần mềm", J.ok & listed)
        line("chỉ các mã còn niêm yết tới nay", J.ok & P.alive[None])
        line("chỉ nhóm 204 mã gốc", J.ok & core)
        line("mã ngừng giao dịch mất trắng thay vì còn một nửa", J.ok, left=0.0)
        line("mua cả mã từ 1 tỷ", rich)
        line("phí gộp 0,6% mỗi vòng, không xét trần sàn", J.ok, flat)
        line("mua từ 1 tỷ, danh sách của phần mềm, phí gộp, không trần sàn", rich & listed, flat)
        s = J.M.slip.copy()
        J.M.slip = s + 0.002
        line("trượt giá thêm 0,2% mỗi chiều", J.ok)
        J.M.slip = s
        for label, ok in (("đúng cách cũ, mua từ 1 tỷ", rich & listed), ("đúng cách cũ, mua từ 5 tỷ", J.ok & listed), ("cách cũ nhưng đủ mã đã hủy, mua từ 1 tỷ", rich)):
            r = sleeves(q, J, score, ok)
            print(f"{kind:7s} {label:66s} Top 10 {r['top']['lai'] * 100:5.1f}% sụt {r['top']['sut'] * 100:4.0f}% (đường gộp {r['top']['sut_duong_gop'] * 100:.0f}%) | mọi mã {r['all']['lai'] * 100:5.1f}% sụt {r['all']['sut'] * 100:4.0f}% (đường gộp {r['all']['sut_duong_gop'] * 100:.0f}%)", flush=True)
            stats.note("1 đối chiếu", f"{use}, {kind}: {label}", lai_top10=r["top"]["lai"], sut_top10=r["top"]["sut"], lai_moi_ma=r["all"]["lai"], sut_moi_ma=r["all"]["sut"])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(*sys.argv[1:2])
