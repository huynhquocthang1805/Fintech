"""Kiểm tra bộ đo mô hình trong research/ bằng dữ liệu giả, không cần internet và không cần giá đã tải.

Ba điều được canh: mô phỏng danh mục đúng với phép tính tay, đặc trưng giống hệt phần mềm, và không nơi nào nhìn trước tương lai.
Máy chưa cài numba thì các bài về mô phỏng tự bỏ qua.
"""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "server"), str(ROOT / "research")]

try:
    import sim
    import stats
except ImportError:
    sim = stats = None


def market(T=700, N=40, seed=1):
    """Thị trường giả: giá đi ngẫu nhiên, có mã nghỉ khớp vài phiên, có mã ngừng giao dịch giữa chừng."""
    g = np.random.default_rng(seed)
    r = 0.012 * g.standard_normal((T, 1)) + 0.02 * g.standard_normal((T, N))
    C = 20 * np.exp(np.cumsum(0.069 * np.tanh(r / 0.069), 0))           # chặn mềm: chặn cứng làm nhiều mã giảm bằng hệt nhau, hạng khi ấy chỉ do sai số làm tròn
    O = C * np.exp(0.006 * g.standard_normal((T, N)))
    H, L = np.maximum(O, C) * (1 + 0.004 * g.random((T, N))), np.minimum(O, C) * (1 - 0.004 * g.random((T, N)))
    V = np.exp(13 + 0.5 * g.standard_normal((T, N)))
    gone = g.random((T, N)) < 0.01
    gone[450:, 3] = True
    P = SimpleNamespace(T=T, N=N, dates=20200000 + np.arange(T), names=[f"M{i:02d}" for i in range(N)])
    for k, x in zip("OHLCV", (O, H, L, C, V)):
        x = x.astype(np.float32)
        x[gone] = np.nan
        setattr(P, k, x)
    P.RAWO, P.RAWC, P.VAL = P.O, P.C, P.C * P.V * 1000
    P.TOP, P.LOW, P.EX = np.full((T, N), 1e9, np.float32), np.zeros((T, N), np.float32), np.zeros((T, N), np.int8)
    return P


@unittest.skipIf(sim is None, "chưa cài numba")
class Simulator(unittest.TestCase):
    def flat(self, T=60, N=3):
        P = SimpleNamespace(T=T, N=N, dates=np.arange(20200101, 20200101 + T))
        P.C = np.full((T, N), 10, np.float32)
        P.O, P.RAWO, P.TOP, P.LOW, P.EX = P.C.copy(), P.C.copy(), P.C * 1.07, P.C * 0.93, np.zeros((T, N), np.int8)
        return P

    def test_costs_by_hand(self):
        """Giá đứng yên thì tài khoản chỉ mất đúng phí, thuế, trượt giá và phí ứng trước."""
        P = self.flat()
        ok, s = np.ones((60, 3), bool), np.tile([3.0, 2.0, 1.0], (60, 1))
        s[20:] = [1, 3, 2]
        nav, turn, _, trades = sim.simulate(sim.Market(P), sim.top(s, ok, k=1), 1, 40)
        slip = 0.5 * 0.05 / 10                                          # nửa bước giá của HOSE ở giá 10.000 đồng
        first = 1 / ((1 + slip) * 1.0015)
        sold = first * (1 - slip) * (1 - 0.0025)
        self.assertAlmostEqual(nav[0, 0], first, 7)
        self.assertAlmostEqual(nav[0, -1], sold / ((1 + slip) * 1.0015) - sold * 0.001, 7)
        self.assertEqual(trades[0], 3)

    def test_ceiling_floor_and_settlement(self):
        P = self.flat()
        ok, s = np.ones((60, 3), bool), np.tile([3.0, 2.0, 1.0], (60, 1))
        P.RAWO[1, 0] = 10.7                                             # mở cửa trần đúng hôm mua
        nav, _, inside, _ = sim.simulate(sim.Market(P), sim.top(s, ok, k=1), 1, 40)
        self.assertEqual(inside[0, 0], 0)
        P = self.flat()
        s[1:] = [1, 3, 2]                                               # đổi mã ngay phiên sau
        P.RAWO[4, 0] = 9.3                                              # tới hạn bán được thì lại mở cửa sàn
        _, turn, _, _ = sim.simulate(sim.Market(P), sim.top(s, ok, k=1), 1, 12, every=1)
        moved = turn[0] > 0.5
        self.assertTrue(moved[0])
        self.assertFalse(moved[1:4].any(), "bán trước khi cổ phiếu về, hoặc bán được ở giá sàn")
        self.assertTrue(moved[4])

    def test_dead_stock_loses_half(self):
        P = self.flat(T=80)
        P.C[30:, 0] = P.O[30:, 0] = np.nan
        P.RAWO = P.O.copy()
        ok, s = np.ones((80, 3), bool), np.tile([3.0, np.nan, np.nan], (80, 1))
        nav, *_ = sim.simulate(sim.Market(P), sim.top(s, ok, k=1), 1, 79)
        self.assertAlmostEqual(nav[0, -1] / nav[0, 20], 0.5, 6)

    def test_signal_never_sees_next_day(self):
        """Đổi giá từ phiên 400 trở đi thì tài khoản trước phiên 400 không được đổi."""
        A, B = market(), market()
        B.O[400:] *= 1.3
        B.C[400:] *= 0.7
        s = np.random.default_rng(5).standard_normal((A.T, A.N))
        a, b = (sim.simulate(sim.Market(P), sim.top(s, np.isfinite(P.C), k=5), 300, 420)[0] for P in (A, B))
        self.assertTrue(np.allclose(a[:, :100], b[:, :100]))
        self.assertFalse(np.allclose(a[:, 100:], b[:, 100:]))

    def test_luck_is_paid_for(self):
        """Hai mươi bản toàn nhiễu: bản tốt nhất trông có vẻ hơn, nhưng sau khi trừ phần may thì không."""
        D = np.random.default_rng(2).standard_normal((2000, 20)) * 0.01
        rows = stats.versus(D, [str(i) for i in range(20)], times=400)
        best = max(rows, key=lambda r: r["t"])
        self.assertLess(best["p_mot"], best["p_nhieu"])
        self.assertGreater(best["p_nhieu"], 0.1)


class Features(unittest.TestCase):
    def setUp(self):
        import feats
        from core.ml import features as F
        self.feats, self.F, self.P = feats, F, market()
        self.group = {s: ("A", "B", "C")[i % 3] for i, s in enumerate(self.P.names)}

    def app(self, P):
        bars = {}
        for j, s in enumerate(P.names):
            t = np.where(np.isfinite(P.C[:, j]))[0]
            bars[s] = {"d": [str(P.dates[i]) for i in t], **{k: getattr(P, k.upper())[t, j].astype(float).tolist() for k in "ohlcv"}}
        return self.F.build([str(d) for d in P.dates], bars, self.group, 0, self.feats.MIN)

    def test_same_as_app(self):
        """Bảng dài phải cho đúng những con số features.build của phần mềm cho ra."""
        P, D = self.P, self.feats.longs(self.P, self.P.V, self.group, say=None)
        A = self.app(P)
        t, j = D["rows"].T
        self.assertGreater(len(t), 5000)
        self.assertEqual(int((A["ok"] & self.liquid(P))[t, j].sum()), len(t))
        gap = np.abs(D["X"] - A["X"][t, j])
        self.assertLess((gap > 2e-3).mean(), 1e-5)                      # hai mã gần bằng nhau có thể đổi chỗ vì làm tròn float32
        self.assertLess(gap.max(), 0.02)
        self.assertTrue(np.allclose(D["M"][300:], A["M"][300:], atol=1e-3))
        self.assertTrue(np.allclose(D["S"][t, j], A["S"][t, j], atol=5e-3))

    def liquid(self, P):
        v = np.cumsum(np.vstack([np.zeros((1, P.N)), np.nan_to_num(P.C * P.V * 1000)]).astype(float), 0)
        out = np.zeros((P.T, P.N), bool)
        out[19:] = (v[20:] - v[:-20]) / 20 >= self.feats.MIN
        return out & np.isfinite(P.C)

    def test_past_only(self):
        """Cắt bỏ tương lai thì đặc trưng của quá khứ không đổi, kể cả khi sau đó có mã chia tách mà nguồn không điều chỉnh."""
        P, Q = market(), market()
        for X in (P, Q):
            for k, f in (("O", 0.4), ("H", 0.4), ("L", 0.4), ("C", 0.4), ("V", 2.5)):
                getattr(X, k)[350:, 4] *= f
                getattr(X, k)[510:, 5:9] *= f
        whole = self.feats.longs(P, P.V, self.group, say=None)
        for k in ("O", "H", "L", "C", "V", "RAWO", "RAWC", "VAL"):
            setattr(Q, k, getattr(Q, k)[:500])
        Q.T, Q.dates = 500, Q.dates[:500]
        part = self.feats.longs(Q, Q.V, self.group, say=None)
        n = len(part["rows"])
        self.assertTrue((whole["rows"][:n] == part["rows"]).all())
        self.assertTrue(np.allclose(whole["X"][:n], part["X"], atol=1e-6))
        self.assertTrue(np.allclose(whole["K"][:n], part["K"], atol=1e-6))
        self.assertTrue(np.allclose(whole["S"][:500], part["S"], atol=1e-3))           # chuỗi 60 phiên mà transformer đọc
        self.assertTrue(np.allclose(whole["M"][:500], part["M"], atol=1e-5))

    def test_label_starts_next_open(self):
        P = self.P
        y = self.feats.forward(P, 20)
        j = 7
        t = next(t for t in range(300, 600) if np.isfinite(P.O[t + 1, j]) and np.isfinite(P.C[t + 20, j]))
        self.assertAlmostEqual(float(y[t, j]), float(P.C[t + 20, j] / P.O[t + 1, j] - 1), 5)


@unittest.skipIf(sim is None, "chưa cài numba")
class Split(unittest.TestCase):
    def test_gap_before_test_year(self):
        """Tín hiệu học cuối cùng cách năm kiểm tra đúng hai lần tầm nhìn, nên nhãn của nó kết thúc trước năm đó ít nhất một tầm nhìn."""
        import rank
        dates = np.array([y * 10000 + m * 100 + d for y in range(2012, 2017) for m in range(1, 13) for d in range(1, 21)])
        q = rank.Task.__new__(rank.Task)
        q.P, q.h, q.day = SimpleNamespace(T=len(dates), row=lambda day: int(np.searchsorted(dates, day))), 20, np.arange(len(dates) + 1) * 3      # mỗi phiên ba mã
        for year in (2014, 2016):
            for h in (5, 20, 60):
                learn, test = q.split(year, h)
                first, last = test.start // 3, (learn.stop - 1) // 3
                self.assertEqual(first - last, 2 * h)
                self.assertEqual({int(d) // 10000 for d in dates[first:test.stop // 3]}, {year})


@unittest.skipIf(sim is None, "chưa cài numba")
class Holding(unittest.TestCase):
    def test_size_rules_past_only(self):
        """Mức giữ cổ phiếu quyết tới phiên t không đổi khi giá sau phiên t nhảy lên hay sập. Thử nhiều mốc t, vì một mốc dễ bỏ sót."""
        import expo
        g = np.random.default_rng(3)
        c = 100 * np.exp(np.cumsum(0.012 * g.standard_normal(700)))
        want, moved = expo.rules(c), set()
        for cut in range(260, 690, 10):
            for jump in (0.5, 2.0):
                b = c.copy()
                b[cut:] *= jump
                got = expo.rules(b)
                for name in want:
                    np.testing.assert_array_equal(want[name][:cut], got[name][:cut], err_msg=f"{name}, phiên {cut}")
                    if not np.array_equal(want[name][cut:], got[name][cut:]):
                        moved.add(name)
        self.assertEqual(moved, set(want))                              # quy tắc nào cũng phải có phản ứng với giá mới

    def test_ride_by_hand(self):
        """Mua ở giá mở cửa phiên sau khi quyết, trả phí một lần rồi giữ tới cuối."""
        import expo
        c, o = np.array([10.0, 11, 12, 9, 13]), np.array([10.0, 10.5, 11.5, 10, 12])
        nav = expo.ride(o, c, np.ones(5), 0.01, 0.02)
        self.assertAlmostEqual(nav[-1], 0.99 * 13 / 10.5, 12)
        self.assertTrue(np.array_equal(expo.ride(o, c, np.zeros(5), 0.01, 0.02), np.ones(5)))

    def test_sticky_keeps_good_names(self):
        """Mã đang giữ chỉ bị thay khi rớt khỏi 30% đầu bảng."""
        import rank
        ok, s = np.ones((3, 20), bool), np.tile(np.arange(20, 0, -1.0), (3, 1))     # mã 0 đứng đầu
        s[1, 0], s[2, 0] = 15.5, 1.5                                                # hạng 5 ở phiên sau, rồi gần cuối bảng
        pick = rank.sticky(s, ok, k=2, stay=0.3, every=1)
        self.assertEqual([sorted(pick(t)[0].tolist()) for t in range(3)], [[0, 1], [0, 1], [1, 2]])


class Transformer(unittest.TestCase):
    def test_export_runs_in_app(self):
        """Mạng PyTorch xuất ra phải cho đúng kết quả khi phần mềm chạy bằng numpy."""
        try:
            import torch
        except ImportError:
            self.skipTest("chưa cài torch")
        import net
        from core.ml.former import Former
        torch.manual_seed(3)
        g, N = np.random.default_rng(3), 30
        m = net.Net().eval()
        for p in m.parameters():
            p.data += 0.05 * torch.randn_like(p)                        # để cổng và lớp điều khiển khác 0
        seq, tab, state, mk = g.standard_normal((N, 60, 8)), g.random((N, 58)) - 0.5, g.standard_normal(8), g.standard_normal((60, 5))
        group = g.integers(0, 4, N)
        a = Former(net.export(m))(seq, tab, state, mk, group)
        T = lambda x: torch.tensor(np.asarray(x, np.float32))[None]
        wide = lambda x: torch.cat([x, torch.ones_like(x[:, :5])], 1)   # thêm năm ô trống: mã giả không được ảnh hưởng mã thật
        live = torch.arange(N + 5)[None] < N
        with torch.no_grad():
            b = m(wide(T(seq)), wide(T(tab)), T(state), T(mk), wide(torch.tensor(group)[None]), live)
        for x, y in zip(a, b):
            self.assertTrue(np.allclose(x, y[0, :N].numpy(), atol=2e-4))


class Holdout(unittest.TestCase):
    def test_locked(self):
        """Không ai lỡ tay đọc được giá của kỳ giữ kín."""
        import data
        with self.assertRaises(PermissionError):
            data.Panel(end=20270101)


if __name__ == "__main__":
    unittest.main()
