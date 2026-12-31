"""Chạy transformer nến đã huấn luyện chỉ bằng numpy.

Chuỗi 60 phiên của mỗi mã cắt thành 12 mảnh, chú ý theo thời gian chỉ nhìn về trước. Một nhánh đọc thị trường chung rồi điều khiển cách đọc
từng mã và chọn đặc trưng nào đáng tin lúc này. Cuối cùng các mã trong cùng ngày chú ý lẫn nhau để so mạnh yếu.
Mạng học trước bằng nến của hơn năm nghìn cổ phiếu Trung Quốc, sau đó học tiếp bằng cổ phiếu Việt Nam.
"""
from __future__ import annotations

import numpy as np

PATCH = 5
HORIZONS = (1, 3, 5, 10, 20, 40, 60)                    # số phiên tới của phần dự báo phân vị
LEVELS = (0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95)        # các mức phân vị


def _soft(x):
    y = np.exp(x - x.max(-1, keepdims=True))
    return y / y.sum(-1, keepdims=True)


def _sig(x):
    return 1 / (1 + np.exp(-np.clip(x, -40, 40)))


def _plus(x):
    return np.logaddexp(0, x)


class Former:
    def __init__(self, w):
        self.w = {k: np.asarray(v, np.float32) for k, v in w.items()}
        self.d, self.h, self.nt = self.w["pos"].shape[1], self.w["same"].shape[0], self.w["pos"].shape[0]
        many = lambda p: sum(k.startswith(p) and k.endswith(".q.weight") for k in self.w)
        self.depth, self.cross, self.deep = many("tb."), many("cb."), many("mb.")
        self.past = np.triu(np.full((self.nt, self.nt), -1e9, np.float32), 1)     # không nhìn về sau

    def lin(self, name, x):
        return x @ self.w[name + ".weight"].T + self.w[name + ".bias"]

    def rms(self, name, x):
        return x / np.sqrt((x * x).mean(-1, keepdims=True) + 1e-6) * self.w[name + ".g"]

    def block(self, name, x, mask):
        B, T, d = x.shape
        q, k, v = (self.rms(name + ".n1", x) @ self.w[name + ".q.weight"].T).reshape(B, T, 3, self.h, d // self.h).transpose(2, 0, 3, 1, 4)
        y = _soft(q @ k.transpose(0, 1, 3, 2) / np.sqrt(d // self.h) + mask) @ v
        x = x + y.transpose(0, 2, 1, 3).reshape(B, T, d) @ self.w[name + ".o.weight"].T
        a, g = np.split(self.rms(name + ".n2", x) @ self.w[name + ".a.weight"].T, 2, -1)
        return x + (a * g * _sig(g)) @ self.w[name + ".b.weight"].T

    def __call__(self, seq, tab, state, mk, group):
        """seq (N, 60, 8), tab (N, đặc trưng xếp hạng), state (8,) trạng thái thị trường, mk (60, 5), group (N,).

        Trả về điểm (N, 4): 5, 20, 60 phiên và mức dao động, cùng phân vị (N, 7 khoảng thời gian, 7 mức) tính theo số lần độ lệch.
        """
        N, d, nt = len(seq), self.d, self.nt
        m = self.lin("mk", mk.astype(np.float32).reshape(1, nt, -1)) + self.w["mpos"]
        for i in range(self.deep):
            m = self.block(f"mb.{i}", m, self.past)
        sc, sh = np.split(self.lin("film", m), 2, -1)
        x = (self.lin("inp", seq.astype(np.float32).reshape(N, nt, -1)) + self.w["pos"]) * (1 + sc) + sh
        for i in range(self.depth):
            x = self.block(f"tb.{i}", x, self.past)
        gate = 2 * _sig(self.lin("gate", m[0, -1]))
        t = np.concatenate([tab.astype(np.float32) * gate, np.broadcast_to(state.astype(np.float32), (N, len(state)))], -1)
        u = self.lin("tab.0", t)
        z = self.lin("fuse", np.concatenate([x[:, -1], self.lin("tab.3", u * _sig(u))], -1))
        q = self.lin("qh", self.rms("nq", z)).reshape(N, len(HORIZONS), len(LEVELS))
        same = ((group[:, None] == group[None]) & (group[:, None] > 0)).astype(np.float32)
        z = z[None]
        for i in range(self.cross):
            z = self.block(f"cb.{i}", z, self.w["same"][None, :, None, None] * same)
        up, dn = np.cumsum(_plus(q[..., 4:]), -1), np.cumsum(_plus(q[..., 2::-1]), -1)[..., ::-1]
        return self.lin("rank", self.rms("no", z[0])), np.concatenate([q[..., 3:4] - dn, q[..., 3:4], q[..., 3:4] + up], -1)
