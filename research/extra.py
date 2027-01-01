"""Thêm bản cho phần 1 từ những nguồn ngoài bảng đặc trưng: điểm kỹ thuật của phần mềm, khối ngoại, cây đi kèm phần mềm.

    python research/extra.py ky-thuat that      chấm điểm kỹ thuật (signals.py) cho mọi mã, mọi phiên
    python research/extra.py ngoai that         khối ngoại mua ròng 5 và 20 phiên, có từ 30/8/2018
    python research/extra.py trao that          học với nhãn bị tráo: phép đo không rò rỉ thì điểm phải vô dụng
    python research/extra.py trao-mang that     như trên cho transformer, huấn luyện trên Colab bằng net_train.py hoc 2015 2025 0 mang-trao
    python research/extra.py bua that           xếp hạng bừa hoàn toàn: khi không có thông tin gì thì riêng phí mua bán lấy đi bao nhiêu
    python research/extra.py cham-tre that      mua chậm thêm 1, 2, 5 phiên: kết quả thật thì không được sụp
    python research/extra.py hat-giong that     lấy trung bình 1, 2, 3 mạng khác hạt giống: học thêm nhiều mạng nữa có đáng không
    python research/extra.py co-mang that       mạng nhỏ hơn, mạng không thấy biến chung của thị trường: so với mạng thường cùng hạt giống
    python research/extra.py it-doi that        chỉ bán khi mã rớt khỏi 30% đầu bảng, chấm ở ba mức trượt giá
    python research/extra.py asia that          cây asia20 đi kèm phần mềm, chỉ học bằng cổ phiếu Trung Quốc tới 2026: không hoàn toàn sạch
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np

import rank      # đặt đường dẫn tới phần mềm và số luồng
import data
import fans
import feats
import sim
import stats
from core import signals


def technical(kind):
    """Điểm −100 đến 100 của signals.py. Mã nào chưa đủ 210 phiên thì trống."""
    q = rank.Task(kind)
    P = q.P
    d, c, *_ = fans.index_series()
    reg = signals.regime({"d": d.tolist(), "c": c.tolist()})
    S, began = np.full((P.T, P.N), np.nan, np.float32), time.time()
    for j in range(P.N):
        p = np.where(np.isfinite(P.C[:, j]))[0]
        if len(p) < signals.WARMUP + 5:
            continue
        bars = {"d": P.dates[p].tolist(), **{k: x[p, j].astype(float).tolist() for k, x in (("o", P.O), ("h", P.H), ("l", P.L), ("c", P.C), ("v", P.V))}}
        got = signals.scores(bars, signals.indicators(bars), reg)
        S[p, j] = [np.nan if v is None else v for v in got]
    rank.keep(kind, "điểm kỹ thuật", S[q.t, q.j])
    print(f"điểm kỹ thuật: {np.isfinite(S[q.t, q.j]).mean():.3f} số dòng có điểm, {time.time() - began:.0f} giây")


def foreign(kind):
    """Mua ròng của khối ngoại chia cho giá trị khớp. Trước 9/2018 nguồn không có."""
    q = rank.Task(kind)
    P = q.P
    N = np.full((P.T, P.N), np.nan)
    for j, s in enumerate(P.names):
        f = data.HOME / "gia" / "ngoai" / f"{s}.npz"
        if f.exists():
            with np.load(f) as z:
                at = np.searchsorted(P.dates, z["d"])
                ok = (at < P.T) & (P.dates[np.minimum(at, P.T - 1)] == z["d"])
                N[at[ok], j] = z["buyVal"][ok] - z["sellVal"][ok]
    first = P.row(20180901)
    print("số mã có dữ liệu mỗi phiên:", int(np.isfinite(N[first:]).sum(1).mean()))
    n, v = (np.cumsum(np.vstack([np.zeros((1, P.N)), np.nan_to_num(x).astype(float)]), 0) for x in (N, P.VAL))
    for days in (5, 20):
        X = np.full((P.T, P.N), np.nan, np.float32)
        X[days - 1:] = (n[days:] - n[:-days]) / np.maximum(v[days:] - v[:-days], 1e6)
        X[:first + days] = np.nan
        x = X[q.t, q.j]
        day = feats.dayrank(q.ret, q.day)
        for a, b in ((20190101, 20260101), (20190101, 20220101), (20220101, 20260101)):
            i, j = P.row(a), P.row(b) if b < 20260101 else P.T
            ic = stats.daily_ic(feats.dayrank(x, q.day), day, q.day)[i:j]
            m = stats.mean_ci(ic)
            print(f"khối ngoại {days} phiên, {a // 10000}-{(b - 1) // 10000}: IC {m['tb']:.4f} [{m['thap']:.4f}, {m['cao']:.4f}]")
        J = rank.Judge(q, start=20190101)
        J.base = stats.growth(J.all[0])
        for name, sc in ((f"khối ngoại mua ròng {days} phiên", x), (f"khối ngoại bán ròng {days} phiên", -x), (f"ba loại cây cộng khối ngoại {days} phiên", feats.dayrank(rank.points(q, "ba loại cây"), q.day) + 0.25 * np.nan_to_num(feats.dayrank(x, q.day))), ("ba loại cây, cùng kỳ", rank.points(q, "ba loại cây"))):
            r = J.judge(name, sc, part="1 từ 2019")
            v2 = stats.versus((r["tang"] - J.base)[:, None], [name], scale=stats.YEAR)[0]
            print(f"  {name}: IC {r['ic']:.4f}, nhóm 10% hơn mọi mã {v2['hon'] * 100:+.1f}% [{v2['thap'] * 100:+.1f}, {v2['cao'] * 100:+.1f}], Top 10 {r['top10']['lai'] * 100:.1f}%")


def shuffled(kind, seeds=2):
    """Học đúng như viet20 nhưng nhãn bị tráo giữa các mã trong cùng phiên. Mọi thứ khác giữ nguyên, nên IC khác 0 rõ rệt nghĩa là có rò rỉ."""
    q = rank.Task(kind)
    J, out = rank.Judge(q), []
    for s in range(seeds):
        rng, y = np.random.default_rng(100 + s), q.y.copy()
        for a, b in zip(q.day[:-1], q.day[1:]):
            y[a:b] = y[a + rng.permutation(b - a)]
        score = rank.walk(q, rank.fit_viet(), label=y)
        out.append(J.judge(f"nhãn bị tráo, lần {s + 1}", score, part="kiểm tra rò rỉ"))
        ic = stats.mean_ci(out[-1]["ic_ngay"])
        print(f"nhãn bị tráo, lần {s + 1}: IC {ic['tb']:+.4f} [{ic['thap']:+.4f}, {ic['cao']:+.4f}], nhóm 10% hơn mọi mã {out[-1]['hon'] * 100:+.1f}% mỗi năm", flush=True)


def net_rank(S, day):
    """Ba tầm nhìn của transformer gộp thành một điểm, như cách phần mềm gộp các thành phần."""
    return np.sum([feats.dayrank(S[:, k], day) for k in range(3)], 0)


def shuffled_net(kind):
    """Transformer học đúng như bản chính nhưng nhãn bị tráo trong cùng phiên."""
    import net_train
    q = rank.Task(kind)
    r = rank.Judge(q).judge("transformer, nhãn bị tráo", net_rank(net_train.scores(kind, "mang-trao", (0,)), q.day), part="kiểm tra rò rỉ")
    ic = stats.mean_ci(r["ic_ngay"])
    print(f"transformer, nhãn bị tráo: IC {ic['tb']:+.4f} [{ic['thap']:+.4f}, {ic['cao']:+.4f}], nhóm 10% hơn mọi mã {r['hon'] * 100:+.1f}% mỗi năm", flush=True)


def blind(kind, times=3):
    """Điểm là số ngẫu nhiên. Mô hình học nhãn bị tráo mà thua rổ mọi mã thì so với số này để biết phần nào là phí."""
    q = rank.Task(kind)
    J = rank.Judge(q)
    for s in range(times):
        r = J.judge(f"xếp hạng bừa, lần {s + 1}", np.random.default_rng(s).random(len(q.t)).astype(np.float32), part="kiểm tra rò rỉ")
        print(f"xếp hạng bừa, lần {s + 1}: IC {r['ic']:+.4f}, nhóm 10% hơn mọi mã {r['hon'] * 100:+.1f}% mỗi năm, {r['nhom']['vong_quay']:.1f} vòng mua bán mỗi năm", flush=True)


def seeds(kind):
    """Mỗi hạt giống một mình, từng cặp, và cả ba. Mức tăng từ 1 lên 3 cho biết tăng tiếp có còn được gì không."""
    import net_train
    q = rank.Task(kind)
    J, got = rank.Judge(q), {}
    for pick in ((0,), (1,), (2,), (0, 1), (0, 2), (1, 2), (0, 1, 2)):
        r = J.judge(f"transformer, hạt giống {' và '.join(map(str, pick))}", net_rank(net_train.scores(kind, "mang", pick), q.day), part="1 hạt giống")
        got.setdefault(len(pick), []).append((r["ic"], r["hon"], r["top10"]["lai"]))
        print(f"{r['ten']}: IC {r['ic']:.4f}, nhóm 10% hơn mọi mã {r['hon'] * 100:+.1f}%, Top 10 {r['top10']['lai'] * 100:.1f}%", flush=True)
    for n, v in got.items():
        print(f"trung bình khi gộp {n} mạng: IC {np.mean(v, 0)[0]:.4f}, nhóm 10% hơn mọi mã {np.mean(v, 0)[1] * 100:+.1f}%, Top 10 {np.mean(v, 0)[2] * 100:.1f}%")


def sizes(kind):
    """Hai bản thử của transformer so với bản thường học cùng các hạt giống, nên phần hơn kém chỉ do kiến trúc. Chấm riêng, rồi chấm khi gộp với ba cây."""
    import net_train
    q = rank.Task(kind)
    J, trees = rank.Judge(q), rank.points(q, "ba loại cây")
    for tag, name in (("mang-nho", "transformer nhỏ"), ("mang-khong-tt", "transformer bỏ biến thị trường")):
        pick = net_train.full(kind, tag)
        if not pick:
            print(f"{name}: chưa học xong hạt giống nào")
            continue
        new, old = (net_rank(net_train.scores(kind, t, pick), q.day) for t in (tag, "mang"))
        for way, more in (("riêng", 0), ("gộp với ba cây", trees)):
            a, b = (J.judge(name, x + more, log=False) for x in (new, old))
            v = stats.mean_ci(a["ic_ngay"] - b["ic_ngay"])
            print(f"{name}, {len(pick)} hạt giống, {way}: IC {a['ic']:.4f} so với {b['ic']:.4f}, hơn {v['tb']:+.4f} [{v['thap']:+.4f}, {v['cao']:+.4f}]", flush=True)
            for label, nav, k in (("nhóm 10%", "navd", "nhom"), ("Top 10", "nav10", "top10")):
                v = stats.versus((stats.growth(a[nav]) - stats.growth(b[nav]))[:, None], [label], scale=stats.YEAR)[0]
                print(f"   {label}: lãi {a[k]['lai'] * 100:.1f}% so với {b[k]['lai'] * 100:.1f}%, hơn {v['hon'] * 100:+.1f}% [{v['thap'] * 100:+.1f}, {v['cao'] * 100:+.1f}], Sharpe {a[k]['sharpe']:.2f} so với {b[k]['sharpe']:.2f}, sụt {a[k]['sut'] * 100:.0f}% so với {b[k]['sut'] * 100:.0f}%", flush=True)


def late(kind, name=None):
    """Cùng danh sách nhưng mua bán chậm thêm vài phiên. Lợi thế chỉ có ở đúng một phiên là dấu hiệu của rò rỉ hoặc của giá không mua được."""
    q = rank.Task(kind)
    J, name = rank.Judge(q), name or rank.lead(kind)
    S = J.table(rank.points(q, name))
    for wait in (0, 1, 2, 5):
        L = np.full_like(S, np.nan)
        L[wait:] = S[:len(S) - wait]
        r = {k: J.run(sim.top(L, J.ok, **n)) for k, n in (("Top 10", {"k": 10}), ("nhóm 10%", {"share": 0.1}))}
        m = {k: stats.measure(*v[:3], years=J.years) for k, v in r.items()}
        over = float((stats.growth(r["nhóm 10%"][0]) - J.base).mean() * stats.YEAR)
        stats.note("kiểm tra rò rỉ", f"{name}, chậm {wait} phiên", hon_moi_ma=over, lai_top10=m["Top 10"]["lai"], sut_top10=m["Top 10"]["sut"])
        print(f"{name}, chậm {wait} phiên: nhóm 10% hơn mọi mã {over * 100:+.1f}% mỗi năm, Top 10 {m['Top 10']['lai'] * 100:.1f}% sụt {m['Top 10']['sut'] * 100:.0f}%", flush=True)


def fewer(kind, name=None):
    """Mua bán ít hơn có được gì không: mã nào còn trong 30% đầu bảng thì giữ. Trượt giá càng cao thì việc này càng có lợi."""
    q = rank.Task(kind)
    J, which, name = rank.Judge(q), "" if name is None else f"{name}: ", name or rank.lead(kind)
    S, slip = J.table(rank.points(q, name)), J.M.slip.copy()
    for more in (0.0, 0.002, 0.004):
        J.M.slip = slip + more
        for label, n in (("Top 10", {"k": 10}), ("nhóm 10%", {"share": 0.1})):
            a, b = J.run(rank.sticky(S, J.ok, stay=0.3, every=20, **n)), J.run(sim.top(S, J.ok, **n))
            x, y = (stats.measure(*r[:3], years=J.years) for r in (a, b))
            v = stats.versus((stats.growth(a[0]) - stats.growth(b[0]))[:, None], [label], scale=stats.YEAR)[0]
            stats.note("1 mua bán ít hơn", f"{which}{label}, trượt giá thêm {more * 100:.1f}%", lai=x["lai"], sut=x["sut"], vong_quay=x["vong_quay"], lai_doi_het=y["lai"])
            print(f"{label}, trượt giá thêm {more * 100:.1f}% mỗi chiều: chỉ bán khi rớt khỏi 30% đầu lãi {x['lai'] * 100:.1f}%, sụt {x['sut'] * 100:.0f}%, quay {x['vong_quay']:.1f} vòng | đổi đúng theo bảng lãi {y['lai'] * 100:.1f}%, sụt {y['sut'] * 100:.0f}%, quay {y['vong_quay']:.1f} | hơn {v['hon'] * 100:+.1f}% [{v['thap'] * 100:+.1f}, {v['cao'] * 100:+.1f}]", flush=True)


def asia(kind):
    from core.ml.trees import Trees
    root = Path(__file__).resolve().parents[1] / "server/core/ml"
    q = rank.Task(kind)
    with np.load(root / "mo-hinh.npz") as z:
        trees = [Trees({k: z[f"asia20.{i}|{k}"] for k in "ftlrv"}) for i in range(2)]
    a = q.day[q.P.row(20150101)]
    out = np.full(len(q.t), np.nan, np.float32)
    X = np.asarray(q.X[a:])
    for k in range(0, len(X), 100_000):
        out[a + k:a + k + 100_000] = np.mean([t(X[k:k + 100_000]) for t in trees], 0)
    rank.keep(kind, "asia20 đi kèm (không hoàn toàn sạch)", out)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    {"ky-thuat": technical, "ngoai": foreign, "asia": asia, "trao": shuffled, "trao-mang": shuffled_net, "bua": blind, "cham-tre": late, "hat-giong": seeds, "co-mang": sizes, "it-doi": fewer}[sys.argv[1]](sys.argv[2])
