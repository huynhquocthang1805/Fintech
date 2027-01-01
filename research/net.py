"""Transformer nến của phần mềm, viết lại bằng PyTorch để huấn luyện. Cùng tên trọng số với former.py nên xuất ra là chạy được bằng numpy.

    python research/net.py [cpu|cuda]             đo tốc độ trên dữ liệu ngẫu nhiên, chạy được một mình trên Colab

File này chỉ cần numpy và torch. Phần huấn luyện nằm ở net_train.py.
"""
import math
import os
import sys
import time

import numpy as np
import torch
import torch.nn.functional as nnf
from torch import nn

SEQ, PATCH, CH, MCH, STOCK, STATE = 60, 5, 8, 5, 58, 8
HORIZONS, LEVELS = (1, 3, 5, 10, 20, 40, 60), (0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95)


class Rms(nn.Module):
    def __init__(self, d):
        super().__init__()
        self.g = nn.Parameter(torch.ones(d))

    def forward(self, x):
        return x / torch.sqrt((x * x).mean(-1, keepdim=True) + 1e-6) * self.g


class Block(nn.Module):
    def __init__(self, d, h, drop):
        super().__init__()
        self.n1, self.n2, self.h, self.p = Rms(d), Rms(d), h, drop
        self.q, self.o = nn.Linear(d, 3 * d, bias=False), nn.Linear(d, d, bias=False)
        self.a, self.b = nn.Linear(d, 4 * d, bias=False), nn.Linear(2 * d, d, bias=False)

    def forward(self, x, mask):
        B, T, d = x.shape
        q, k, v = self.q(self.n1(x)).view(B, T, 3, self.h, d // self.h).permute(2, 0, 3, 1, 4)
        y = nnf.scaled_dot_product_attention(q, k, v, attn_mask=mask, dropout_p=self.p if self.training else 0.0)
        x = x + nnf.dropout(self.o(y.transpose(1, 2).reshape(B, T, d)), self.p, self.training)
        a, g = self.a(self.n2(x)).chunk(2, -1)
        return x + nnf.dropout(self.b(a * nnf.silu(g)), self.p, self.training)


class Net(nn.Module):
    """Một phiên là một nhóm mã: đọc 60 phiên của từng mã, rồi các mã cùng phiên so với nhau."""

    def __init__(self, d=64, h=4, depth=2, drop=0.2, tab=STOCK, out=4):
        super().__init__()
        nt = SEQ // PATCH
        self.inp, self.mk = nn.Linear(CH * PATCH, d), nn.Linear(MCH * PATCH, d)
        self.pos, self.mpos = nn.Parameter(torch.randn(nt, d) * 0.1), nn.Parameter(torch.randn(nt, d) * 0.1)
        self.mb, self.tb, self.cb = (nn.ModuleList([Block(d, h, drop) for _ in range(n)]) for n in (1, depth, 1))
        self.film, self.gate = nn.Linear(d, 2 * d), nn.Linear(d, tab)
        self.tab = nn.Sequential(nn.Linear(tab + STATE, 2 * d), nn.SiLU(), nn.Dropout(drop), nn.Linear(2 * d, d))
        self.fuse, self.same = nn.Linear(2 * d, d), nn.Parameter(torch.zeros(h))
        self.no, self.nq, self.rank, self.qh = Rms(d), Rms(d), nn.Linear(d, out), nn.Linear(d, len(HORIZONS) * len(LEVELS))
        self.register_buffer("past", torch.tril(torch.ones(nt, nt, dtype=torch.bool)), persistent=False)
        self.nt, self.ntab = nt, tab
        for m in (self.film, self.gate):
            nn.init.normal_(m.weight, std=0.01)
            nn.init.zeros_(m.bias)

    def forward(self, seq, tab, state, mk, group, live):
        """seq (B, N, 60, 8), tab (B, N, đặc trưng), state (B, 8), mk (B, 60, 5), group (B, N), live (B, N): ô nào là mã thật."""
        B, N = tab.shape[:2]
        m = self.mk(mk.reshape(B, self.nt, -1)) + self.mpos
        for b in self.mb:
            m = b(m, self.past)
        sc, sh = self.film(m).chunk(2, -1)
        x = (self.inp(seq.reshape(B, N, self.nt, -1)) + self.pos) * (1 + sc[:, None]) + sh[:, None]
        x = x.reshape(B * N, self.nt, -1)
        for b in self.tb:
            x = b(x, self.past)
        gate = 2 * torch.sigmoid(self.gate(m[:, -1]))
        t = self.tab(torch.cat([tab * gate[:, None], state[:, None].expand(B, N, STATE)], -1))
        z = self.fuse(torch.cat([x[:, -1].reshape(B, N, -1), t], -1))
        q = self.qh(self.nq(z)).view(B, N, len(HORIZONS), len(LEVELS))
        same = (group[:, :, None] == group[:, None]) & (group[:, :, None] > 0)
        mask = self.same[None, :, None, None] * same[:, None].to(z.dtype)
        mask = mask.masked_fill(~live[:, None, None], -1e9)
        for b in self.cb:
            z = b(z, mask)
        up, dn = torch.cumsum(nnf.softplus(q[..., 4:]), -1), torch.cumsum(nnf.softplus(q[..., :3].flip(-1)), -1).flip(-1)
        return self.rank(self.no(z)), torch.cat([q[..., 3:4] - dn, q[..., 3:4], q[..., 3:4] + up], -1)


def export(net):
    """Trọng số để đưa thẳng vào Former của phần mềm."""
    return {k: v.detach().float().cpu().numpy() for k, v in net.state_dict().items()}


def agree(p, y, live):
    """Tương quan trong từng phiên giữa điểm và hạng thật, trung bình trên các phiên."""
    w = (live & torch.isfinite(y)).to(p.dtype)
    y = torch.nan_to_num(y)
    n = w.sum(1, keepdim=True).clamp(min=1)
    p, y = (p - (p * w).sum(1, keepdim=True) / n) * w, (y - (y * w).sum(1, keepdim=True) / n) * w
    return ((p * y).sum(1) / torch.sqrt((p * p).sum(1) * (y * y).sum(1) + 1e-8)).mean()


def half(device):
    """Kiểu số rút gọn mà card thật sự chạy nhanh. T4 chỉ giả lập bfloat16 nên phải dùng float16."""
    if device != "cuda":
        return None
    try:
        real = torch.cuda.is_bf16_supported(including_emulation=False)
    except TypeError:
        real = torch.cuda.is_bf16_supported()
    return torch.bfloat16 if real else torch.float16


# ---------- đo tốc độ ----------

def speed(device, days=8, width=256, steps=30, warm=5):
    """Số mã mỗi giây khi huấn luyện, cùng một mạng và cùng cỡ lô ở mọi máy."""
    torch.manual_seed(0)
    if device == "cpu":
        torch.set_num_threads(int(os.environ.get("SO_LUONG", str(max(1, (os.cpu_count() or 4) - 6)))))
    net = Net().to(device)
    opt = torch.optim.AdamW(net.parameters(), 1e-3)
    seq, tab, state, mk = (torch.randn(s, device=device) for s in ((days, width, SEQ, CH), (days, width, STOCK), (days, STATE), (days, SEQ, MCH)))
    group, live, y = torch.randint(0, 19, (days, width), device=device), torch.ones(days, width, dtype=torch.bool, device=device), torch.randn(days, width, device=device)
    amp, kind = device == "cuda", half(device)
    scaler = torch.amp.GradScaler("cuda", enabled=kind is torch.float16)
    for k in range(steps + warm):
        if k == warm:
            if amp:
                torch.cuda.synchronize()
            began = time.time()
        with torch.autocast(device, kind, enabled=amp):
            r, _ = net(seq, tab, state, mk, group, live)
        loss = 1 - agree(r[..., 0].float(), y, live)
        opt.zero_grad(set_to_none=True)
        scaler.scale(loss).backward()
        scaler.step(opt)
        scaler.update()
    if amp:
        torch.cuda.synchronize()
    sec = time.time() - began
    name = torch.cuda.get_device_name(0) if amp else f"CPU {torch.get_num_threads()} luồng"
    mem = f", {torch.cuda.max_memory_allocated() / 1e6:.0f} MB, {str(kind)[6:]}" if amp else ""
    print(f"{name}: {days * width * steps / sec:,.0f} mã mỗi giây, {sum(p.numel() for p in net.parameters()):,} tham số{mem}, torch {torch.__version__}", flush=True)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    for dev in [a for a in sys.argv[1:] if a in ("cpu", "cuda")] or (["cuda", "cpu"] if torch.cuda.is_available() else ["cpu"]):
        speed(dev, steps=30 if dev == "cuda" else 6, warm=5 if dev == "cuda" else 1)
