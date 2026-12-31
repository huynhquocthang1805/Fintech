"""Khoảng dự báo giá: ước độ rộng từ biến động 5, 20, 60 và 250 phiên (hồi quy HAR), rồi nhân với các mức phân vị đo trên quá khứ.

Đã cho thi với transformer và cách tính cố định trên các năm chưa từng thấy (2015 đến 2026): cách này sát nhất, khoảng 8 trên 10 chứa đúng 80% số lần
ở mọi khoảng thời gian từ 1 tới 60 phiên. Vì vậy phần khoảng giá dùng cách này, còn transformer lo phần mã nào khỏe hơn mã nào.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

SPANS = (5, 20, 60, 250)
LOW, MID, HIGH = 1, 3, 5      # vị trí phân vị 10%, 50%, 90%


@lru_cache(1)
def conf():
    """Hệ số đã học: stock cho cổ phiếu và mã khác, index cho VN-Index. Thiếu file mô hình thì trả về rỗng."""
    try:
        return json.loads((Path(__file__).resolve().parent / "ho-so.json").read_text(encoding="utf-8")).get("fan") or {}
    except (OSError, ValueError):
        return {}


def _logs(c, floor):
    """Log biến động của từng phiên theo bốn độ dài. c: giá đóng cửa, cũ trước."""
    r = np.concatenate([[0.0], np.clip(np.diff(np.log(c)), -0.4, 0.4)])
    s = np.concatenate([[0.0], np.cumsum(r * r)])
    out = [np.ones(len(c))]
    for n in SPANS:
        x = np.full(len(c), np.nan)
        x[n:] = np.sqrt((s[n + 1:] - s[1:-n]) / n)      # bỏ phiên đầu tiên vì chưa có lãi lỗ
        out.append(np.log(np.maximum(x, floor)))
    return np.stack(out, 1)


def _wide(X, k, i):
    return np.exp((X - np.array(k["m"][i])) @ np.array(k["w"][i])) * np.sqrt(k["h"][i])


def ahead(c, k, floor=0.004):
    """Quạt dự báo từ phiên cuối: {"h": số phiên tới, "q": giá ở bảy mức phân vị}. Chưa đủ 251 phiên thì trả về None."""
    c = np.asarray(c, float)
    if len(c) < 251 or not (c > 0).all():
        return None
    X = _logs(c[-300:], floor)[-1:]
    return {"h": list(k["h"]), "q": [[round(float(c[-1] * np.exp(_wide(X, k, i)[0] * q)), 6) for q in k["q"][i]] for i in range(len(k["h"]))]}


def check(c, k, floor=0.004, h=20, last=500):
    """Thử lại trên chính chuỗi giá này: bao nhiêu phần trăm số lần giá sau h phiên nằm trong khoảng 8 trên 10."""
    c, i = np.asarray(c, float), k["h"].index(h)
    n = min(last, len(c) - 251 - h)
    if n < 120:
        return None
    s = _wide(_logs(c, floor), k, i)
    t = np.arange(len(c) - h - n, len(c) - h)
    y, q = np.log(c[t + h] / c[t]), k["q"][i]
    return {"n": int(n), "in": round(float(np.mean((y >= s[t] * q[LOW]) & (y <= s[t] * q[HIGH]))), 3)}


def own(c, k, floor=0.004, last=900, trust=40):
    """Mã ngoài nhóm đã học, như crypto: kéo các mức phân vị về phía điều đã xảy ra với chính nó."""
    c = np.asarray(c, float)
    if len(c) < 400:
        return k
    X, q = _logs(c, floor), []
    for i, h in enumerate(k["h"]):
        t = np.arange(max(250, len(c) - h - last), len(c) - h)
        u = np.log(c[t + h] / c[t]) / _wide(X[t], k, i)
        n = len(u) / h
        w = n / (n + trust)
        mine = np.quantile(u, (0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95)) if len(u) >= 60 else np.array(k["q"][i])
        mine[MID] = 0.0 if len(u) < 60 else mine[MID] * 0.5      # chiều đi thì không tin quá khứ gần nhiều như độ rộng
        q.append([float(x) for x in np.sort(w * mine + (1 - w) * np.array(k["q"][i]))])
    return {**k, "q": q}
