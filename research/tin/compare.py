"""Đánh giá theo thời gian, mặc định chỉ đọc nhãn phần phát triển."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
import types

os.environ["OPENBLAS_NUM_THREADS"] = os.environ["OMP_NUM_THREADS"] = "1"
import numpy as np

from fetch import ROOT, digest, manifest
from server.core import news
import tag_trial
from server.core.info import TWIN

BASE = "513af2c6e2dae1ddc74c3e1ce01436097807c2b8"
LABELS = "-0+"
SPLIT = 360
EXAMPLES = [
    ("giảm lỗ", "+"), ("thoát lỗ", "+"), ("lỗ giảm mạnh", "+"), ("không còn lỗ", "+"),
    ("lãi giảm", "-"), ("chưa thoát lỗ", "-"), ("lợi nhuận không tăng", "-"),
    ("không bị phạt", "+"), ("liệu cổ phiếu có tăng?", "0"), ("vì sao cổ phiếu giảm mạnh?", "-"),
]


def baseline(name):
    module = types.ModuleType(f"server.core.{name}")
    module.__package__ = "server.core"
    path = f"server/core/{name}.py"
    code = subprocess.check_output(["git", "show", f"{BASE}:{path}"], cwd=ROOT)
    exec(compile(code, path, "exec"), module.__dict__)
    return module


def feature_bag(title):
    tokens = re.findall(r"[^\W\d_]+|\d+", news.flat(title))
    tokens = ["#" if w.isdigit() else w for w in tokens]
    return set(tokens + [a + " " + b for a, b in zip(tokens, tokens[1:])])


def learned(train, y, test):
    """TF-IDF nhị phân, đơn và đôi, hồi quy logistic đa lớp có phạt L2."""
    bags = [feature_bag(t) for t in train + test]
    n = len(train)
    df = Counter(w for bag in bags[:n] for w in bag)
    words = sorted(w for w, k in df.items() if k >= 2)
    col = {w: i for i, w in enumerate(words)}
    x = np.zeros((len(bags), len(words) + 1))
    for row, bag in zip(x, bags):
        for w in bag:
            if w in col:
                row[col[w]] = 1 + np.log((1+n) / (1+df[w]))
    x /= np.maximum(1, np.linalg.norm(x, axis=1, keepdims=True))
    x[:, -1] = 1
    weights = np.zeros((x.shape[1], 3))
    target = np.eye(3)[y]
    for _ in range(240):
        prob = softmax(x[:n] @ weights)
        grad = x[:n].T @ (prob - target) / n
        grad[:-1] += 0.0008 * weights[:-1]
        weights -= 3 * grad
    return softmax(x[n:] @ weights)


def softmax(z):
    exp = np.exp(z - z.max(axis=1, keepdims=True))
    return exp / exp.sum(axis=1, keepdims=True)


def metrics(cm):
    tp = np.diagonal(cm, axis1=-2, axis2=-1)
    f1 = 2 * tp / np.maximum(1, cm.sum(axis=-1) + cm.sum(axis=-2))
    return np.stack((tp.sum(axis=-1) / cm.sum(axis=(-1, -2)), f1.mean(axis=-1)), axis=-1)


def evaluate(rows, truth, predictions):
    days, group = np.unique([r["day"] for r in rows], return_inverse=True)
    # Lấy cùng các ngày cho mọi phương pháp.
    rng = np.random.default_rng(724)
    draws = rng.multinomial(len(days), np.full(len(days), 1/len(days)), size=10000)
    print(len(rows), "titles,", len(days), "days. Order: negative, neutral, positive")
    sims = {}
    for name, pred in predictions.items():
        cm = np.zeros((len(days), 3, 3), dtype=int)
        np.add.at(cm, (group, truth, pred), 1)
        counts = (draws @ cm.reshape(len(days), -1)).reshape(-1, 3, 3)
        sims[name] = metrics(counts)
        print(name, "accuracy, macro-F1", metrics(cm.sum(axis=0)).round(4), "CI95",
              interval(sims[name]), "confusion", cm.sum(axis=0).tolist())
    for name in ("rules", "tfidf", "mix"):
        for ref in (["old"] if name == "rules" else ["old", "rules"]):
            print(name, "-", ref, "CI95", interval(sims[name] - sims[ref]))


def interval(rows):
    return np.quantile(rows, [.025, .975], axis=0).round(4).T.tolist()


def tags(mod, rows, titles, codes):
    room = types.SimpleNamespace(core=lambda m: codes)
    found, gold = set(), set()
    for i, (row, title) in enumerate(zip(rows, titles)):
        gold.update((i, k) for k in row["symbols"].split(",") if k)
        found.update((i, k) for k in mod.Newsroom.tag(room, "vn", title, codes))
    hits = len(gold & found)
    print("tags TP FP FN", hits, len(found-gold), len(gold-found), "P R F1",
          np.round([hits/max(len(found), 1), hits/max(len(gold), 1), 2*hits/max(1, len(found)+len(gold))], 4))


    days, group = np.unique([r["day"] for r in rows], return_inverse=True)
    counts = np.zeros((len(days), 3), dtype=int)
    for col, pairs in enumerate((gold & found, found-gold, gold-found)):
        for i, _ in pairs:
            counts[group[i], col] += 1
    draws = np.random.default_rng(724).multinomial(len(days), np.full(len(days), 1/len(days)), size=10000)
    tp, fp, fn = (draws @ counts).T
    return 2*tp / np.maximum(1, 2*tp + fp + fn)


def agreement(rows):
    cm = np.zeros((3, 3))
    for r in rows:
        if r["second"] != ".":
            cm[LABELS.index(r["tone"]), LABELS.index(r["second"])] += 1
    p = cm.trace() / cm.sum()
    pe = cm.sum(axis=0) @ cm.sum(axis=1) / cm.sum()**2
    print("repeat", int(cm.trace()), "/", int(cm.sum()), "kappa", round((p-pe)/(1-pe), 4))


def run(cache, final):
    rows = manifest()
    if not final:
        rows = rows[:SPLIT]
    titles = [cache[r["digest"]] for r in rows]
    assert all(digest(t) == r["digest"] for t, r in zip(titles, rows))
    assert [r["day"] for r in rows] == sorted(r["day"] for r in rows)
    n = SPLIT if final else 240
    assert rows[n-1]["day"] < rows[n]["day"]
    old = baseline("news")
    y = np.array([LABELS.index(r["tone"]) for r in rows])
    x = titles[n:]
    proba = learned(titles[:n], y[:n], x)
    scores = np.array([news.score(t) for t in x])

    def classes(mod):
        return np.array([["bad", "flat", "good"].index(mod.label(mod.score(t))) for t in x])

    rules = classes(news)
    # Điểm giữa có thể vì từ điển không tìm thấy từ nào.
    alpha = np.where(abs(scores) >= .30, .65, .25)[:, None]
    mix = alpha * np.eye(3)[rules] + (1-alpha) * proba
    pred = {"old": classes(old), "rules": rules, "tfidf": proba.argmax(1), "mix": mix.argmax(1)}
    evaluate(rows[n:], y[n:], pred)
    for mod in (old, news):
        print("cases", [mod.label(mod.score(t)) for t, _ in EXAMPLES])
    if final:
        agreement(rows)
    # Danh sách theo dõi giả định chung, có cả mã dễ trùng từ thường.
    codes = TWIN | {k for r in rows for k in r["symbols"].split(",") if k}
    before, after = (tags(mod, rows[n:], x, codes) for mod in (baseline("newsroom"), tag_trial))
    print("tags F1 change CI95", interval(after-before))
    for group, pattern in [("questions", r"\?"), ("negation", r"\b(không|chưa|chẳng)\b"),
                           ("profit", r"\b(giảm lỗ|thoát lỗ|lãi giảm)\b")]:
        ids = [i for i, t in enumerate(x) if re.search(pattern, news.flat(t))]
        print(group, len(ids), "correct old / rules",
              *(int((pred[method][ids] == y[n:][ids]).sum()) for method in ("old", "rules")))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("--final", action="store_true")
    args = p.parse_args()
    run(json.loads(args.cache.read_text(encoding="utf8")), args.final)
