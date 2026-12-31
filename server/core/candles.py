"""Nhận dạng mẫu nến và hành vi giá theo khối lượng, tính bằng numpy.

Cùng một đoạn mã này dùng để dò mẫu trên màn hình và để kiểm chứng trên lịch sử (xem nen.json), nên tỷ lệ hiện ra
đúng là của mẫu đang thấy. Mỗi giá trị tại phiên t chỉ dùng dữ liệu tới hết phiên t.
"""
from __future__ import annotations

import numpy as np

# mã: (tên, phe được lợi theo sách, số nến tạo thành)
PATTERNS = {
    "hammer": ("Búa", 1, 1), "inv_hammer": ("Búa ngược", 1, 1), "hanging": ("Người treo cổ", -1, 1), "shooting": ("Sao băng", -1, 1),
    "doji_low": ("Doji sau nhịp giảm", 1, 1), "doji_high": ("Doji sau nhịp tăng", -1, 1),
    "maru_up": ("Nến tăng thân đặc", 1, 1), "maru_down": ("Nến giảm thân đặc", -1, 1),
    "engulf_up": ("Nhấn chìm tăng", 1, 2), "engulf_down": ("Nhấn chìm giảm", -1, 2),
    "harami_up": ("Mẹ bồng con sau nhịp giảm", 1, 2), "harami_down": ("Mẹ bồng con sau nhịp tăng", -1, 2),
    "pierce": ("Đường xuyên", 1, 2), "cloud": ("Mây đen che phủ", -1, 2),
    "tweezer_low": ("Đáy nhíp", 1, 2), "tweezer_high": ("Đỉnh nhíp", -1, 2),
    "morning": ("Sao mai", 1, 3), "evening": ("Sao hôm", -1, 3),
    "soldiers": ("Ba chàng lính trắng", 1, 3), "crows": ("Ba con quạ đen", -1, 3),
    "three_up": ("Nghỉ rồi tăng tiếp", 1, 5), "three_down": ("Nghỉ rồi giảm tiếp", -1, 5),
    "gap_up": ("Khoảng trống tăng", 1, 2), "gap_down": ("Khoảng trống giảm", -1, 2),
    "spring": ("Thủng đáy rồi kéo lại", 1, 1), "upthrust": ("Vượt đỉnh không thành", -1, 1),
    "break_up": ("Vượt đỉnh 20 phiên với khối lượng lớn", 1, 1), "break_down": ("Thủng đáy 20 phiên với khối lượng lớn", -1, 1),
    "climax_low": ("Bán tháo rồi có người đỡ", 1, 1), "climax_high": ("Mua đuổi rồi bị xả", -1, 1),
    "dry_up": ("Cạn cung trong xu hướng tăng", 1, 3), "squeeze": ("Biên độ co hẹp", 0, 1),
    "absorb": ("Khối lượng lớn mà giá không đi", 0, 1),
}

# mã: (trông thế nào, sách nói gì)
WORDS = {
    "hammer": ("Thân nhỏ ở trên, bóng dưới dài: trong phiên bị bán mạnh rồi được mua kéo lên.", "Sắp đảo chiều tăng."),
    "inv_hammer": ("Thân nhỏ ở dưới, bóng trên dài sau nhịp giảm: có người thử đẩy giá lên.", "Sắp đảo chiều tăng."),
    "hanging": ("Hình giống Búa nhưng nằm sau nhịp tăng: trong phiên đã có lúc bị bán mạnh.", "Sắp đảo chiều giảm."),
    "shooting": ("Bóng trên dài sau nhịp tăng: đẩy lên cao rồi bị bán ngược xuống.", "Sắp đảo chiều giảm."),
    "doji_low": ("Giá mở cửa và đóng cửa gần bằng nhau sau nhịp giảm: hai bên giằng co.", "Bên bán yếu dần."),
    "doji_high": ("Giá mở cửa và đóng cửa gần bằng nhau sau nhịp tăng: hai bên giằng co.", "Bên mua yếu dần."),
    "maru_up": ("Mở gần đáy, đóng gần đỉnh: bên mua làm chủ cả phiên.", "Còn tăng tiếp."),
    "maru_down": ("Mở gần đỉnh, đóng gần đáy: bên bán làm chủ cả phiên.", "Còn giảm tiếp."),
    "engulf_up": ("Thân nến tăng trùm hết thân nến giảm phiên trước.", "Bên mua giành lại quyền kiểm soát, đảo chiều tăng."),
    "engulf_down": ("Thân nến giảm trùm hết thân nến tăng phiên trước.", "Bên bán giành lại quyền kiểm soát, đảo chiều giảm."),
    "harami_up": ("Thân nhỏ nằm gọn trong thân nến giảm dài phiên trước.", "Đà giảm chững lại."),
    "harami_down": ("Thân nhỏ nằm gọn trong thân nến tăng dài phiên trước.", "Đà tăng chững lại."),
    "pierce": ("Mở thấp hơn rồi đóng cửa quá nửa thân nến giảm phiên trước.", "Đảo chiều tăng."),
    "cloud": ("Mở cao hơn rồi đóng cửa sâu quá nửa thân nến tăng phiên trước.", "Đảo chiều giảm."),
    "tweezer_low": ("Hai phiên liền chạm cùng một đáy rồi bật lên.", "Có vùng đỡ ngắn hạn."),
    "tweezer_high": ("Hai phiên liền chạm cùng một đỉnh rồi quay xuống.", "Có vùng cản ngắn hạn."),
    "morning": ("Nến giảm dài, rồi nến nhỏ, rồi nến tăng lấy lại quá nửa.", "Đảo chiều tăng."),
    "evening": ("Nến tăng dài, rồi nến nhỏ, rồi nến giảm lấy đi quá nửa.", "Đảo chiều giảm."),
    "soldiers": ("Ba nến tăng liền, đều đóng cửa gần đỉnh phiên.", "Còn tăng tiếp."),
    "crows": ("Ba nến giảm liền, đều đóng cửa gần đáy phiên.", "Còn giảm tiếp."),
    "three_up": ("Một nến tăng dài, ba phiên nghỉ nằm trong lòng nó, rồi tăng vượt lên.", "Còn tăng tiếp."),
    "three_down": ("Một nến giảm dài, ba phiên nghỉ nằm trong lòng nó, rồi giảm thủng xuống.", "Còn giảm tiếp."),
    "gap_up": ("Cả phiên nằm trên giá cao nhất phiên trước.", "Bên mua chấp nhận giá cao, còn tăng tiếp."),
    "gap_down": ("Cả phiên nằm dưới giá thấp nhất phiên trước.", "Bên bán chấp nhận giá thấp, còn giảm tiếp."),
    "spring": ("Thủng đáy 20 phiên rồi đóng cửa lại phía trên.", "Rũ xong người yếu tay, sắp tăng."),
    "upthrust": ("Vượt đỉnh 20 phiên rồi đóng cửa lại phía dưới.", "Bẫy tăng giá, sắp giảm."),
    "break_up": ("Đóng cửa trên đỉnh 20 phiên, khối lượng từ gấp rưỡi bình thường.", "Mở đầu một nhịp tăng mới."),
    "break_down": ("Đóng cửa dưới đáy 20 phiên, khối lượng từ gấp rưỡi bình thường.", "Mở đầu một nhịp giảm mới."),
    "climax_low": ("Biên độ và khối lượng rất lớn sau nhịp giảm, đóng cửa gần đỉnh phiên.", "Người muốn bán đã bán hết."),
    "climax_high": ("Biên độ và khối lượng rất lớn sau nhịp tăng, đóng cửa gần đáy phiên.", "Người muốn mua đã mua hết."),
    "dry_up": ("Giá lùi trong xu hướng tăng mà khối lượng cạn dần.", "Bên bán không còn nhiều hàng, dễ tăng lại."),
    "squeeze": ("Biên độ hẹp nhất trong 7 phiên.", "Sắp có biến động, chưa biết theo chiều nào."),
    "absorb": ("Khối lượng gấp đôi bình thường mà giá gần như đứng yên.", "Có một bên lớn đang lặng lẽ gom hoặc xả."),
}


def lag(x, n=1):
    out = np.full(len(x), np.nan)
    if n < len(x):
        out[n:] = x[:-n] if n else x
    return out


def mean(x, n):
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        c = np.concatenate([[0.0], np.cumsum(x)])
        out[n - 1:] = (c[n:] - c[:-n]) / n
    return out


def _edge(f, x, n):
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = f(np.lib.stride_tricks.sliding_window_view(x, n), axis=1)
    return out


def smooth(x, n):
    """Trung bình kiểu Wilder."""
    out, p = np.empty(len(x)), x[0] if len(x) else 0.0
    for i, v in enumerate(x.tolist()):
        p += (v - p) / n
        out[i] = p
    return out


# ---------- đặc trưng cho bot nến ----------

SHAPE = tuple(f"{k}{i}" for k in ("body", "top", "bot", "gap", "vol") for i in range(5))      # hình và khối lượng của 5 cây nến gần nhất
FEATURES = SHAPE + ("clv", "body5s", "gap5s", "v5_60", "v_20", "cmf5", "cmf20", "mfi14", "ud5", "ud20", "acc25", "pos20", "pos60", "r5", "r20", "r60", "atrp", "ma20", "ma50", "vw20", "vw60")
GROUPS = (("Hình 5 cây nến gần nhất", tuple(k for k in SHAPE if k[:-1] != "vol") + ("clv", "body5s", "gap5s")),
          ("Khối lượng so với bình thường", tuple(k for k in SHAPE if k[:-1] == "vol") + ("v5_60", "v_20")),
          ("Dòng tiền vào và ra", ("cmf5", "cmf20", "mfi14", "ud5", "ud20", "acc25")),
          ("Vị trí giá", ("pos20", "pos60", "r5", "r20", "r60", "atrp", "ma20", "ma50", "vw20", "vw60")))


def total(x, n):
    return mean(x, n) * n


def gauges(o, h, l, c, v):
    """Các thước đo sức mua bán suy ra từ nến ngày, mảng theo từng phiên."""
    o, h, l, c, v = (np.asarray(x, float) for x in (o, h, l, c, v))
    p = np.concatenate([[c[0]], c[:-1]])
    rng, r, tp = h - l, c / p - 1, (h + l + c) / 3
    with np.errstate(invalid="ignore", divide="ignore"):
        clv = np.where(rng > 0, (2 * c - h - l) / np.where(rng > 0, rng, 1), 0.0)       # 1: đóng cửa ở giá cao nhất, −1: ở giá thấp nhất
        t5, t20, prev = np.maximum(total(v, 5), 1e-9), np.maximum(total(v, 20), 1e-9), np.concatenate([[tp[0]], tp[:-1]])
        up, dn = total(np.where(tp > prev, tp * v, 0.0), 14), total(np.where(tp < prev, tp * v, 0.0), 14)
        more = v > np.concatenate([[np.inf], v[:-1]])
        acc = (more & (r >= 0.002)).astype(float) - (more & (r <= -0.002)).astype(float)
        vw = {n: total(tp * v, n) / np.maximum(total(v, n), 1e-9) for n in (20, 60)}
        return {"clv": clv, "cmf5": total(clv * v, 5) / t5, "cmf20": total(clv * v, 20) / t20, "mfi14": up / np.maximum(up + dn, 1e-9), "ud5": total(np.sign(r) * v, 5) / t5, "ud20": total(np.sign(r) * v, 20) / t20,
                "acc25": total(acc, 25), "gom": total((more & (r >= 0.002)).astype(float), 25), "xa": total((more & (r <= -0.002)).astype(float), 25), "vwap20": vw[20], "vwap60": vw[60], "vw20": c / np.maximum(vw[20], 1e-9) - 1, "vw60": c / np.maximum(vw[60], 1e-9) - 1,
                "v5_60": mean(v, 5) / np.maximum(mean(v, 60), 1e-9), "v_20": v / np.maximum(lag(mean(v, 20)), 1e-9), "body5s": total((c - o) / p, 5), "gap5s": total(o / p - 1, 5)}


def features(o, h, l, c, v):
    """Bảng (phiên, đặc trưng) cho bot nến. Mọi độ dài đều chia theo mức dao động của chính mã đó."""
    k, g = parts(o, h, l, c, v), gauges(o, h, l, c, v)
    o, h, l, c, v, a = (k[x] for x in ("o", "h", "l", "c", "v", "atr"))
    with np.errstate(invalid="ignore", divide="ignore"):
        one = {"body": (c - o) / a, "top": k["top"] / a, "bot": k["bot"] / a, "gap": (o - k["p"]) / a, "vol": np.log(np.maximum(v, 1) / np.maximum(k["v20"], 1))}
        f = {f"{n}{i}": lag(x, i) if i else x for n, x in one.items() for i in range(5)}
        for n in (20, 60):
            hi, lo = _edge(np.max, h, n), _edge(np.min, l, n)
            f[f"pos{n}"] = (c - lo) / np.maximum(hi - lo, 1e-9)
        for n in (5, 20, 60):
            f[f"r{n}"] = (c / lag(c, n) - 1) / (a / c) / np.sqrt(n)
        f["atrp"], f["ma20"], f["ma50"] = a / c, (c - mean(c, 20)) / a, (c - k["ma50"]) / a
    f.update({x: g[x] for x in FEATURES if x in g and x not in f})
    return np.nan_to_num(np.clip(np.stack([f[x] for x in FEATURES], 1), -50, 50), nan=0.0).astype(np.float32)


# ---------- mẫu nến ----------

def parts(o, h, l, c, v):
    """Các đại lượng dùng chung cho mọi mẫu."""
    o, h, l, c, v = (np.asarray(x, float) for x in (o, h, l, c, v))
    p = np.concatenate([[c[0]], c[:-1]])
    tr = np.maximum(h, p) - np.minimum(l, p)
    atr = lag(smooth(tr, 14))                      # không tính cây nến đang xét
    return {"o": o, "h": h, "l": l, "c": c, "v": v, "p": p, "atr": np.maximum(np.where(np.isfinite(atr), atr, tr), c * 1e-4), "rng": h - l, "body": np.abs(c - o),
            "top": h - np.maximum(o, c), "bot": np.minimum(o, c) - l, "ma10": mean(c, 10), "ma50": mean(c, 50), "v20": lag(mean(v, 20)),
            "hi20": lag(_edge(np.max, h, 20)), "lo20": lag(_edge(np.min, l, 20))}


def detect(o, h, l, c, v):
    """{mã mẫu: mảng đúng/sai theo từng phiên}."""
    with np.errstate(invalid="ignore", divide="ignore"):
        return _detect(parts(o, h, l, c, v))


def _detect(k):
    o, h, l, c, v, atr, rng, body, top, bot = (k[x] for x in ("o", "h", "l", "c", "v", "atr", "rng", "body", "top", "bot"))
    n, L = len(c), lambda x, i=1: lag(x, i)
    if n < 30:
        return {x: np.zeros(n, bool) for x in PATTERNS}
    move = (c - L(c, 5)) / atr
    slide, climb = (c < k["ma10"]) & (move <= -1), (c > k["ma10"]) & (move >= 1)      # nhịp giảm, nhịp tăng gần đây
    B = lambda x, i=1: np.concatenate([np.zeros(i, bool), x[:-i]])                     # giá trị đúng/sai của i phiên trước
    fall1, fall2, fall3, rise1, rise2, rise3 = B(slide, 1), B(slide, 2), B(slide, 3), B(climb, 1), B(climb, 2), B(climb, 3)
    green, red, real = c > o, c < o, (rng >= 0.7 * atr) & (rng > 0)
    long_ = (body >= 0.55 * rng) & (body >= 0.7 * atr)
    small = body <= 0.45 * atr
    mid = (o + c) / 2
    foot = real & (bot >= 2 * body) & (bot >= 0.55 * rng) & (top <= 0.2 * rng)
    head = real & (top >= 2 * body) & (top >= 0.55 * rng) & (bot <= 0.2 * rng)
    cross = real & (body <= 0.1 * rng) & ~foot & ~head
    solid = (body >= 0.85 * rng) & (body >= 1.2 * atr)
    big_v = v >= 1.5 * k["v20"]
    near = np.maximum(0.12 * atr, 0)
    inside3 = (np.maximum.reduce([L(h, 1), L(h, 2), L(h, 3)]) <= L(h, 4)) & (np.minimum.reduce([L(l, 1), L(l, 2), L(l, 3)]) >= L(l, 4))
    nar = rng <= _edge(np.min, rng, 7)
    quiet = (v <= 0.6 * k["v20"]) & (L(v) <= 0.75 * k["v20"]) & (rng <= 0.9 * atr)
    return {
        "hammer": foot & fall1, "inv_hammer": head & fall1, "hanging": foot & rise1, "shooting": head & rise1,
        "doji_low": cross & fall1, "doji_high": cross & rise1, "maru_up": solid & green, "maru_down": solid & red,
        "engulf_up": fall1 & B(red) & green & (L(body) >= 0.25 * atr) & (o <= L(c)) & (c >= L(o)) & (body > 1.1 * L(body)),
        "engulf_down": rise1 & B(green) & red & (L(body) >= 0.25 * atr) & (o >= L(c)) & (c <= L(o)) & (body > 1.1 * L(body)),
        "harami_up": fall1 & B(red & long_) & small & (np.maximum(o, c) <= L(o)) & (np.minimum(o, c) >= L(c)) & (rng > 0),
        "harami_down": rise1 & B(green & long_) & small & (np.maximum(o, c) <= L(c)) & (np.minimum(o, c) >= L(o)) & (rng > 0),
        "pierce": fall1 & B(red & long_) & green & (o < L(c)) & (c > L(mid)) & (c < L(o)),
        "cloud": rise1 & B(green & long_) & red & (o > L(c)) & (c < L(mid)) & (c > L(o)),
        "tweezer_low": fall1 & B(red) & green & (np.abs(l - L(l)) <= near) & (body >= 0.4 * atr) & (L(body) >= 0.4 * atr),
        "tweezer_high": rise1 & B(green) & red & (np.abs(h - L(h)) <= near) & (body >= 0.4 * atr) & (L(body) >= 0.4 * atr),
        "morning": fall2 & B(red & long_, 2) & B(small) & green & (body >= 0.5 * atr) & (L(mid) < L(c, 2)) & (c > L(mid, 2)),
        "evening": rise2 & B(green & long_, 2) & B(small) & red & (body >= 0.5 * atr) & (L(mid) > L(c, 2)) & (c < L(mid, 2)),
        "soldiers": green & B(green) & B(green, 2) & (c > L(c)) & (L(c) > L(c, 2)) & (o >= L(o)) & (L(o) >= L(o, 2)) & (np.minimum.reduce([body, L(body), L(body, 2)]) >= 0.5 * atr) & (top <= 0.35 * rng) & (L(top) <= 0.35 * L(rng)),
        "crows": red & B(red) & B(red, 2) & (c < L(c)) & (L(c) < L(c, 2)) & (o <= L(o)) & (L(o) <= L(o, 2)) & (np.minimum.reduce([body, L(body), L(body, 2)]) >= 0.5 * atr) & (bot <= 0.35 * rng) & (L(bot) <= 0.35 * L(rng)),
        "three_up": B(green & long_, 4) & inside3 & green & long_ & (c > L(h, 4)), "three_down": B(red & long_, 4) & inside3 & red & long_ & (c < L(l, 4)),
        "gap_up": (l > L(h) + 0.15 * atr) & (c >= o), "gap_down": (h < L(l) - 0.15 * atr) & (c <= o),
        "spring": real & (l < k["lo20"]) & (c > k["lo20"]) & (c - l >= 0.6 * rng) & (v >= k["v20"]), "upthrust": real & (h > k["hi20"]) & (c < k["hi20"]) & (h - c >= 0.6 * rng) & (v >= k["v20"]),
        "break_up": (c > k["hi20"]) & big_v & green, "break_down": (c < k["lo20"]) & big_v & red,
        "climax_low": fall1 & (rng >= 1.4 * atr) & (v >= 2 * k["v20"]) & (c - l >= 0.6 * rng), "climax_high": rise1 & (rng >= 1.4 * atr) & (v >= 2 * k["v20"]) & (h - c >= 0.6 * rng),
        "dry_up": quiet & (c > k["ma50"]) & (k["ma50"] > L(k["ma50"], 10)) & (c < L(c, 3)), "squeeze": nar & (rng <= 0.5 * atr) & (rng > 0),
        "absorb": (v >= 2 * k["v20"]) & (np.abs(c - k["p"]) <= 0.25 * atr) & (rng <= atr) & (rng > 0),
    }
