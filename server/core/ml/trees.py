"""Chạy cây tăng cường (LightGBM) bằng numpy."""
from __future__ import annotations

import numpy as np


class Trees:
    """Mỗi cây là các mảng đặc trưng, ngưỡng, nhánh trái, nhánh phải, giá trị lá. Số âm ở nhánh là chỉ số lá."""

    def __init__(self, a):
        self.f, self.t, self.l, self.r, self.v = (a[k] for k in ("f", "t", "l", "r", "v"))   # (số cây, số nút)

    def __call__(self, X):
        X, n = np.asarray(X, np.float32), len(X)
        out, rows = np.zeros(n), np.arange(n)
        for f, t, l, r, v in zip(self.f, self.t, self.l, self.r, self.v):
            at = np.zeros(n, np.int64)
            while True:
                go = np.where(at >= 0)[0]
                if not len(go):
                    break
                k = at[go]
                at[go] = np.where(X[rows[go], f[k]] <= t[k], l[k], r[k])
            out += v[-at - 1]
        return out


class Even:
    """Cây đều của CatBoost: mọi nút cùng tầng hỏi chung một câu, nên lá được đánh số bằng các câu trả lời đúng sai."""

    def __init__(self, a):
        self.f, self.t, self.v = a["f"].astype(int), a["t"], a["v"]      # (số cây, độ sâu), (số cây, độ sâu), (số cây, số lá)
        self.bit = 1 << np.arange(self.f.shape[1])

    def __call__(self, X):
        X, out = np.asarray(X, np.float32), np.zeros(len(X))
        for f, t, v in zip(self.f, self.t, self.v):
            out += v[(X[:, f] > t) @ self.bit]
        return out


def pack_even(model):
    """Đổi mô hình CatBoost (lưu dạng json) sang mảng."""
    trees = model["oblivious_trees"]
    deep = max(len(t["splits"]) for t in trees)
    f, x, v = np.zeros((len(trees), deep), np.int16), np.full((len(trees), deep), 1e30, np.float32), np.zeros((len(trees), 1 << deep), np.float32)
    for i, t in enumerate(trees):
        for j, s in enumerate(t["splits"]):
            f[i, j], x[i, j] = s["float_feature_index"], s["border"]
        v[i, :len(t["leaf_values"])] = t["leaf_values"]
    return {"f": f, "t": x, "v": v}


def pack(model):
    """Đổi mô hình LightGBM (dump_model) sang mảng để lưu."""
    trees, width = [], 1
    for info in model["tree_info"]:
        f, t, l, r, v = [], [], [], [], {}

        def walk(n):
            if "leaf_value" in n and "split_feature" not in n:
                k = n.get("leaf_index", 0)
                v[k] = n["leaf_value"]
                return -k - 1
            i = len(f)
            for a, x in ((f, n["split_feature"]), (t, n["threshold"]), (l, 0), (r, 0)):
                a.append(x)
            l[i] = walk(n["left_child"])
            r[i] = walk(n["right_child"])
            return i
        if walk(info["tree_structure"]) < 0:   # cây chỉ có một lá
            f, t, l, r = [0], [1e30], [-1], [-1]
        trees.append((f, t, l, r, [v[k] for k in range(len(v))]))
        width = max(width, len(f) + 1)
    out = {k: np.zeros((len(trees), width), d) for k, d in (("f", np.int16), ("t", np.float32), ("l", np.int16), ("r", np.int16), ("v", np.float32))}
    for i, x in enumerate(trees):
        for k, a in zip("ftlrv", x):
            out[k][i, :len(a)] = a
    return out
