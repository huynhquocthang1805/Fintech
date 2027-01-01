"""Huấn luyện transformer nến cuốn chiếu, chỉ bằng cổ phiếu Việt Nam. Bản đi kèm phần mềm còn học trước bằng cổ phiếu Trung Quốc.

    python research/net_train.py goi that            đóng gói dữ liệu (chạy trên máy này)
    python research/net_train.py chon                xem nên học mấy vòng, chỉ dùng dữ liệu trước 2015
    python research/net_train.py hoc 2015 2025 0 1   năm đầu, năm cuối, các hạt giống, thêm tên bản thử nếu có
    python research/net_train.py cat that            ghép kết quả đã tải về thành điểm cho rank.py (chạy trên máy này)

Phần huấn luyện chỉ cần numpy, torch và net.py nên chạy được trên Colab. Mỗi (năm, hạt giống) là một file riêng, chạy lại thì bỏ qua phần đã xong.
SO_GOI là thư mục chứa gói dữ liệu, SO_RA là thư mục ghi kết quả.
"""
import os
import sys
import time
from pathlib import Path

import numpy as np
import torch

import net

SPANS, WEIGHT = (5, 20, 60), (0.5, 1.0, 0.5, 0.25)      # ba tầm nhìn và mức dao động 20 phiên tới
DAYS, WIDTH, EPOCHS = 8, 256, int(os.environ.get("SO_VONG", "4"))      # số vòng chọn bằng 2013 và 2014, xem lệnh chon
BOX, OUT = Path(os.environ.get("SO_GOI", ".")), Path(os.environ.get("SO_RA", "."))


# ---------- gói dữ liệu ----------

def pack(kind="that"):
    """Đặc trưng đã xếp hạng và nhãn đã xếp hạng, không có giá. Chia thành phần nhỏ để tải lên."""
    import data
    import feats
    P, D = data.Panel(), feats.load(kind, ("rows", "day", "X", "S", "M", "group"))
    t, j = D["rows"].T
    with np.errstate(invalid="ignore", divide="ignore"):
        r = np.log(P.C[1:] / P.C[:-1])
    r = np.vstack([np.full((1, P.N), np.nan, np.float32), np.clip(r, -0.3, 0.3)])
    c1, c2, n = (np.cumsum(np.vstack([np.zeros((1, P.N)), np.nan_to_num(x).astype(float)]), 0) for x in (r, r * r, np.isfinite(r)))
    vol = np.full((P.T, P.N), np.nan, np.float32)      # dao động của phiên t+1 đến t+20
    k = np.maximum(n[21:] - n[1:-20], 1)
    vol[:P.T - 20] = np.sqrt(np.maximum((c2[21:] - c2[1:-20]) / k - ((c1[21:] - c1[1:-20]) / k) ** 2, 0))
    Y = np.stack([feats.dayrank(feats.forward(P, h)[t, j], D["day"]) for h in SPANS] + [feats.dayrank(vol[t, j], D["day"])], 1)
    box = data.HOME / "goi" / kind
    box.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(box / "chung.npz", day=D["day"].astype(np.int32), dates=P.dates.astype(np.int32), j=j.astype(np.int16), group=D["group"].astype(np.int32), M=D["M"], state=np.array([D["X"][a, net.STOCK:] if a < b else np.zeros(net.STATE) for a, b in zip(D["day"][:-1], D["day"][1:])], np.float32), Y=Y.astype(np.float16))
    np.savez_compressed(box / "S.npz", S=np.asarray(D["S"], np.float16))
    size = 200_000
    for i, a in enumerate(range(0, len(t), size)):
        np.savez_compressed(box / f"X{i}.npz", X=np.asarray(D["X"][a:a + size, :net.STOCK], np.float16))
    for p in sorted(box.iterdir()):
        print(p.name, f"{p.stat().st_size / 1e6:.0f} MB")


class Feed:
    """Cả bảng nằm trên card đồ họa ở dạng float16, mỗi lô chỉ là phép lấy chỉ số."""

    def __init__(self, box=None, device="cuda"):
        box = Path(box or BOX)
        z = np.load(box / "chung.npz")
        self.day, self.dates, self.y, self.T, self.dev = z["day"], z["dates"], z["Y"].astype(np.float32), len(z["dates"]), device
        put = lambda x, d=torch.float16: torch.as_tensor(x, dtype=d).to(device)
        self.X = torch.cat([put(np.load(box / f"X{i}.npz")["X"]) for i in range(len(list(box.glob("X*.npz"))))])
        self.S, self.M, self.Y, self.state = put(np.load(box / "S.npz")["S"]), put(z["M"], torch.float32), put(np.nan_to_num(self.y, nan=9.0)), put(z["state"], torch.float32)
        self.g, self.gj = put(z["group"], torch.int64), put(z["j"], torch.int64)
        self.back = torch.arange(-net.SEQ + 1, 1, device=device)

    def mess(self, seed=0):
        """Dò rò rỉ: tráo nhãn giữa các mã trong cùng phiên. Mạng học từ nhãn này mà vẫn đoán đúng thì có chỗ nhìn thấy tương lai."""
        rng, at = np.random.default_rng(seed), np.arange(len(self.y))
        for a, b in zip(self.day[:-1], self.day[1:]):
            at[a:b] = rng.permutation(at[a:b])
        self.Y = self.Y[torch.as_tensor(at, device=self.dev)]

    def row(self, day):
        return int(np.searchsorted(self.dates, day))

    def batch(self, days, width=None, rng=None):
        got = []
        for t in days:
            i = np.arange(self.day[t], self.day[t + 1])
            got.append(np.sort(rng.choice(i, width, replace=False)) if width and len(i) > width else i)
        W = max(len(i) for i in got)
        idx = np.full((len(got), W), -1, np.int64)
        for k, i in enumerate(got):
            idx[k, :len(i)] = i
        idx, d = torch.as_tensor(idx, device=self.dev), torch.as_tensor(np.asarray(days, np.int64), device=self.dev)
        live, at = idx >= 0, idx.clamp(min=0)
        j = self.gj[at]
        seq = self.S[(d[:, None] + self.back)[:, None], j[:, :, None]].float()
        return seq * live[..., None, None], self.X[at].float() * live[..., None], self.state[d], self.M[d[:, None] + self.back], self.g[j] * live, live, at

    def cut(self, year):
        """Phiên học cuối cho từng nhãn: cách đầu năm kiểm tra 2h phiên."""
        s0 = self.row(year * 10000 + 101)
        return [s0 - 2 * h for h in SPANS + (20,)], s0, min(self.row(year * 10000 + 10101), self.T)


# ---------- học ----------

def loss(pred, y, live, d, last):
    """Một trừ tương quan hạng trong ngày, chỉ tính các nhãn đã biết trước khoảng trống."""
    total = 0.0
    for k, w in enumerate(WEIGHT):
        use = live & (y[..., k] < 5) & (d <= last[k])[:, None]
        if use.any():
            total = total + w * (1 - net.agree(pred[..., k], y[..., k], use))
    return total / sum(WEIGHT)


def predict(F, m, a, b):
    """Điểm từng dòng của các phiên a đến b, chuẩn hóa trong ngày như phần mềm làm trước khi lấy trung bình các mạng."""
    m.eval()
    out = np.full((F.day[b] - F.day[a], 4), np.nan, np.float32)
    days = [t for t in range(a, b) if F.day[t + 1] > F.day[t]]
    with torch.no_grad(), torch.autocast(F.dev, net.half(F.dev), enabled=F.dev == "cuda"):
        for k in range(0, len(days), 6):
            *x, live, at = F.batch(days[k:k + 6])
            r = m(*x, live)[0].float()
            w = live[..., None]
            n = w.sum(1, keepdim=True)
            mu = (r * w).sum(1, keepdim=True) / n
            r = (r - mu) / torch.sqrt((((r - mu) * w) ** 2).sum(1, keepdim=True) / n).clamp(min=1e-6)
            out[(at[live] - int(F.day[a])).cpu().numpy()] = r[live].cpu().numpy()
    return out


def fit(F, last, epochs=EPOCHS, seed=0, rate=1e-3, drop=0.2, decay=0.05, watch=None, blind=False, **shape):
    """last: phiên học cuối của từng nhãn. blind: bỏ tám biến chung của thị trường. watch(mạng, vòng) chỉ dùng khi chọn số vòng."""
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    m, ema = net.Net(drop=drop, **shape).to(F.dev), net.Net(drop=drop, **shape).to(F.dev)
    ema.load_state_dict(m.state_dict())
    days = np.array([t for t in range(300, max(last) + 1) if F.day[t + 1] - F.day[t] >= 40])
    kind, steps = net.half(F.dev), epochs * (len(days) // DAYS)
    scaler = torch.amp.GradScaler("cuda", enabled=kind is torch.float16)
    opt = torch.optim.AdamW(m.parameters(), rate, betas=(0.9, 0.98), weight_decay=decay)
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, rate, total_steps=steps + 1, pct_start=0.15, final_div_factor=100)
    end, k = torch.tensor(last, device=F.dev), 0
    for e in range(epochs):
        m.train()
        mix = rng.permutation(days)
        for i in range(0, len(mix) - DAYS + 1, DAYS):
            d = mix[i:i + DAYS]
            *x, live, at = F.batch(d, WIDTH, rng)
            if blind:
                x[2] = x[2] * 0
            with torch.autocast(F.dev, kind, enabled=F.dev == "cuda"):
                r, _ = m(*x, live)
            c = loss(r.float(), F.Y[at].float(), live, torch.as_tensor(d, device=F.dev), end)
            opt.zero_grad(set_to_none=True)
            scaler.scale(c).backward()
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(m.parameters(), 1.0)
            scaler.step(opt)
            scaler.update()
            plan.step()
            k += 1
            stay = min(0.995, (1 + k) / (10 + k))
            with torch.no_grad():
                torch._foreach_lerp_(list(ema.parameters()), list(m.parameters()), 1 - stay)
        if watch:
            watch(ema, e + 1)
    if blind:
        with torch.no_grad():
            ema.tab[0].weight[:, net.STOCK:] = 0
    return ema


def ics(F, out, a, b):
    """Tương quan hạng trung bình với nhãn của ba tầm nhìn."""
    n, got = int(F.day[a]), []
    for k in range(len(SPANS)):
        x = []
        for t in range(a, b):
            i = slice(F.day[t] - n, F.day[t + 1] - n)
            p, y = out[i, k], F.y[F.day[t]:F.day[t + 1], k]
            ok = np.isfinite(p) & np.isfinite(y)
            if ok.sum() >= 20:
                x.append(np.corrcoef(np.argsort(np.argsort(p[ok])), y[ok])[0, 1])
        got.append(float(np.mean(x)) if x else float("nan"))
    return got


def choose(totals=(4, 8, 16), seeds=(0, 1)):
    """Chọn số vòng học bằng 2013 và 2014, là hai năm trước mọi năm kiểm tra."""
    F = Feed()
    s0, s1 = F.row(20130101), F.row(20150101) - 120
    last = [s0 - 2 * h for h in SPANS + (20,)]
    say = lambda x: " ".join(f"{v:.3f}" for v in x)
    for total in totals:
        for seed in seeds:
            began = time.time()
            m = fit(F, last, total, seed)
            print(f"{total} vòng, hạt {seed}: IC 5/20/60 phiên trên 2013-2014 = {say(ics(F, predict(F, m, s0, s1), s0, s1))} | trên đoạn đã học {say(ics(F, predict(F, m, s0 - 500, s0 - 250), s0 - 500, s0 - 250))} | {time.time() - began:.0f} giây", flush=True)


def walk(first, final, seeds, tag="mang", mess=False, **more):
    box = OUT / tag
    box.mkdir(parents=True, exist_ok=True)
    F = Feed()
    if mess:
        F.mess()
    for seed in seeds:
        for year in range(first, final + 1):
            path = box / f"{year}-{seed}.npy"
            if path.exists():
                continue
            began = time.time()
            last, a, b = F.cut(year)
            m = fit(F, last, seed=seed, **more)
            out = predict(F, m, a, b)
            np.savez(box / f"{year}-{seed}.npz", **net.export(m))
            np.save(path, out)
            print(f"{tag} {year} hạt {seed}: IC 5/20/60 phiên", " ".join(f"{x:.3f}" for x in ics(F, out, a, b)), f"| {time.time() - began:.0f} giây", flush=True)


def scores(kind="that", tag="mang", seeds=(0, 1, 2)):
    """Ghép các năm, lấy trung bình các hạt giống: (dòng, 4). Chạy trên máy này sau khi tải kết quả về."""
    import data
    P, day = data.Panel(), np.load(data.HOME / "dac-trung" / kind / "day.npy")
    out = np.full((day[-1], 4), np.nan, np.float32)
    for year in range(2015, 2026):
        a, b = day[P.row(year * 10000 + 101)], day[min(P.row(year * 10000 + 10101), P.T)]
        out[a:b] = np.mean([np.load(data.HOME / "diem" / kind / tag / f"{year}-{s}.npy") for s in seeds], 0)
    return out


VARIANTS = {"mang": {}, "mang-khong-tt": {"blind": True}, "mang-nho": {"d": 32, "depth": 1}, "mang-trao": {"mess": True}}


def full(kind, tag):
    """Các hạt giống đã học đủ mọi năm 2015 đến 2025."""
    import rank
    return tuple(s for s in range(3) if all((rank.SCORES / kind / tag / f"{y}-{s}.npy").exists() for y in range(2015, 2026)))


def store(kind="that"):
    """Bản chính và mạng nhỏ cất riêng ba tầm nhìn như phần mềm để gộp với cây. Hai bản thử còn cất thành một điểm: cộng hạng trong ngày của ba tầm nhìn."""
    import rank
    day = np.load(rank.data.HOME / "dac-trung" / kind / "day.npy")
    for tag, name in (("mang", None), ("mang-khong-tt", "transformer bỏ biến thị trường"), ("mang-nho", "transformer nhỏ")):
        got = full(kind, tag)
        if len(got) < (3 if name is None else 1):
            print(f"{tag}: mới xong {len(got)} hạt giống")
            continue
        S = scores(kind, tag, got)
        if tag != "mang-khong-tt":
            for k, h in enumerate(SPANS):
                rank.keep(kind, f"form{h}" + (" nhỏ" if name else ""), S[:, k])
        if name:
            rank.keep(kind, name, np.sum([rank.feats.dayrank(S[:, k], day) for k in range(len(SPANS))], 0))
        print(f"{tag}: đã cất trung bình của {len(got)} hạt giống, {np.isfinite(S[:, 0]).sum()} dòng có điểm")


def main(args):
    if args[0] == "goi":
        for kind in args[1:] or ["that"]:
            pack(kind)
    elif args[0] == "chon":
        choose()
    elif args[0] == "cat":
        store(*args[1:])
    else:
        tag = next((a for a in args if a in VARIANTS), "mang")
        n = [int(x) for x in args if x.isdigit()]
        walk(n[0], n[1], n[2:] or [0], tag, **VARIANTS[tag])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
