"""Mô phỏng danh mục theo mục 5 và 6 của PROTOCOL.md: quyết ở giá đóng cửa, khớp ở giá mở cửa phiên sau.

Một hàm chạy cho mọi phần, nên mọi bản được so đều chịu cùng phí, trần sàn, T+2 và cách xử lý mã ngừng giao dịch.
"""
from __future__ import annotations

import numpy as np
from numba import njit, prange

BUY_FEE, SELL_FEE, TAX, SLIP, ADVANCE = 0.0015, 0.0015, 0.001, 0.001, 0.001
WAIT_DEAD, LEFT = 20, 0.5      # ngừng khớp hẳn sau chừng này phiên thì coi như bán được LEFT phần giá cuối
SETTLE = 3                     # mua ở giá mở cửa phiên d thì sớm nhất bán ở giá mở cửa phiên d+3


def tick(price, ex, day):
    """Bước giá theo sàn và thời điểm, nghìn đồng. HOSE đổi bảng bước giá từ 12/9/2016."""
    late = (day >= 20160912)[:, None]
    hose = np.where(late, np.where(price < 10, 0.01, np.where(price < 50, 0.05, 0.1)), np.where(price < 50, 0.1, np.where(price < 100, 0.5, 1.0)))
    return np.where(ex == 0, hose, 0.1)


class Market:
    """Những gì mô phỏng cần: giá mở, giá đóng nối dài, mua được hay không, bán được hay không, trượt giá từng mã."""

    def __init__(self, P, flat_cost=None):
        C = P.C.copy()
        self.live = np.isfinite(C)
        last = np.where(self.live, np.arange(P.T)[:, None], -1)
        last = np.maximum.accumulate(last, 0)
        self.C = np.where(last >= 0, np.take_along_axis(C, np.maximum(last, 0), 0), np.nan).astype(np.float32)
        self.O = np.where(self.live, P.O, self.C).astype(np.float32)
        end = np.where(self.live.any(0), P.T - 1 - np.argmax(self.live[::-1], 0), -1)
        # chỉ coi là ngừng hẳn khi còn đủ dữ liệu phía sau để biết, mã ngừng sát cuối bảng thì giữ nguyên giá cuối
        self.dead = np.where(end + WAIT_DEAD < P.T - 1, end + WAIT_DEAD, P.T + 1).astype(np.int64)
        if flat_cost is None:
            with np.errstate(invalid="ignore"):
                self.buy_ok = self.live & ~(P.RAWO >= P.TOP - 1e-4)
                self.sell_ok = self.live & ~(P.RAWO <= P.LOW + 1e-4)
                slip = np.maximum(SLIP, 0.5 * tick(P.RAWO, P.EX, P.dates) / P.RAWO)
            self.slip = np.where(np.isfinite(slip), slip, SLIP).astype(np.float32)
            self.fee = np.array([BUY_FEE, SELL_FEE + TAX, ADVANCE])
        else:      # cách cũ của phần mềm: một mức gộp mỗi vòng, không xét trần sàn
            self.buy_ok = self.sell_ok = self.live
            self.slip = np.zeros_like(self.C)
            self.fee = np.array([flat_cost / 2, flat_cost / 2, 0.0])
        self.T, self.N, self.dates = P.T, P.N, P.dates


@njit(cache=True)
def _run(O, C, buy_ok, sell_ok, slip, dead, fee, plan_at, plan_from, plan_j, plan_w, expo, start, end, gate, wait, atr, stop0, trail, left, settle):
    """plan_at[t] = số thứ tự danh sách mới ở phiên t, −1 là không đổi. expo[t]: phần tài sản được phép mua cổ phiếu, quyết ở cuối phiên t."""
    N = C.shape[1]
    q, want, base = np.zeros(N), np.zeros(N), np.zeros(N)
    age, ent, top, risk = np.full(N, -999), np.zeros(N), np.zeros(N), np.zeros(N)
    pend, until = np.zeros(N), np.full(N, -1)
    n = end - start
    nav, turn, inside = np.ones(n), np.zeros(n), np.zeros(n)
    cash, raw, applied, trades = 1.0, np.zeros(SETTLE), -1.0, 0      # raw: tiền bán của ba phiên gần nhất, chưa về tài khoản
    held = np.zeros(N, np.bool_)
    for d in range(start, end):
        t = d - 1                                 # phiên ra quyết định
        raw[d % SETTLE] = 0.0
        event = t >= start - 1 and (plan_at[t] >= 0 or (applied >= 0 and abs(expo[t] - applied) > 1e-9))
        if event:
            if plan_at[t] >= 0:
                base[:] = 0.0
                for k in range(plan_from[plan_at[t]], plan_from[plan_at[t] + 1]):
                    base[plan_j[k]] = plan_w[k]
            applied = expo[t]
        worth = cash
        for j in range(N):
            if q[j] > 0:
                worth += q[j] * O[d, j]
        if event:
            for j in range(N):
                if q[j] > 0 or base[j] > 0:
                    goal = base[j] * applied * worth / O[d, j] if base[j] > 0 and O[d, j] > 0 else 0.0
                    want[j] = min(q[j], goal)
                    pend[j], until[j] = 0.0, -1
        sold = 0.0
        for j in range(N):
            if q[j] > want[j] * (1 + 1e-9) and q[j] > 0:
                if d >= dead[j]:
                    x = q[j] * C[d, j] * left
                    sold += x
                    q[j], want[j] = 0.0, 0.0
                elif sell_ok[d, j] and d - age[j] >= settle:
                    k = q[j] - want[j]
                    x = k * O[d, j] * (1 - slip[d, j])
                    turn[d - start] += k * O[d, j] / worth
                    sold += x * (1 - fee[1])
                    q[j] = want[j]
                    trades += 1
            elif q[j] > 0 and d >= dead[j]:
                sold += q[j] * C[d, j] * left
                q[j], want[j] = 0.0, 0.0
        cash += sold
        raw[d % SETTLE] += sold
        # mua: chỉ thử một lần ngay sau quyết định, trừ khi đang chờ tín hiệu vào lệnh
        need = 0.0
        for j in range(N):
            if event and base[j] > 0:
                pend[j] = base[j] * applied * worth - q[j] * O[d, j]
                until[j] = d + wait
        for j in range(N):
            if pend[j] > 0 and until[j] >= d:
                if (wait == 0 or gate[t, j]) and buy_ok[d, j] and d < dead[j]:
                    need += pend[j]
        if need > 1e-12:
            scale = min(1.0, max(cash, 0.0) / need)
            spent = 0.0
            for j in range(N):
                if pend[j] > 0 and until[j] >= d and (wait == 0 or gate[t, j]) and buy_ok[d, j] and d < dead[j]:
                    pay = pend[j] * scale
                    if pay > 1e-9:
                        px = O[d, j] * (1 + slip[d, j])
                        k = pay / (px * (1 + fee[0]))
                        if q[j] <= 0:
                            ent[j], top[j], risk[j] = px, px, atr[t, j]
                        q[j] += k
                        want[j] = q[j]
                        age[j] = d
                        spent += pay
                        turn[d - start] += pay / worth
                        trades += 1
                    pend[j] = 0.0
            fresh = raw.sum()                      # tiền bán chưa về, dùng tới thì trả phí ứng trước
            borrowed = max(0.0, spent - max(cash - fresh, 0.0))
            if fresh > 0:
                raw *= max(0.0, 1 - borrowed / fresh)
            cash -= spent + borrowed * fee[2]
        if wait == 0:
            pend[:] = 0.0
        val = 0.0
        for j in range(N):
            if q[j] > 0:
                val += q[j] * C[d, j]
                if C[d, j] > top[j]:
                    top[j] = C[d, j]
                if stop0 > 0 or trail > 0:         # dừng lỗ xét ở giá đóng cửa, bán ở giá mở cửa phiên sau
                    line = 0.0
                    if stop0 > 0:
                        line = ent[j] - stop0 * risk[j]
                    if trail > 0:
                        line = max(line, top[j] - trail * atr[d, j])
                    if C[d, j] <= line:
                        want[j] = base[j] = 0.0
        nav[d - start] = cash + val
        inside[d - start] = val / nav[d - start]
    return nav, turn, inside, trades


@njit(cache=True, parallel=True)
def _many(O, C, buy_ok, sell_ok, slip, dead, fee, plan_at, plan_from, plan_j, plan_w, expo, start, end, gate, wait, atr, stop0, trail, left, settle):
    K, n = plan_at.shape[0], end - start
    nav, turn, inside, trades = np.empty((K, n)), np.empty((K, n)), np.empty((K, n)), np.empty(K)
    for k in prange(K):
        nav[k], turn[k], inside[k], trades[k] = _run(O, C, buy_ok, sell_ok, slip, dead, fee, plan_at[k], plan_from, plan_j, plan_w, expo, start, end, gate, wait, atr, stop0, trail, left, settle)
    return nav, turn, inside, trades


def plans(T, picks, start, end, every=20):
    """picks[t] = (mã, tỷ trọng) cho từng phiên. Mỗi lịch đổi danh mục một lần mỗi `every` phiên, các lịch lệch nhau một phiên."""
    ptr, js, ws = [0], [], []
    use = range(start - 1, end - 1)
    where = np.full(T, -1, np.int64)
    for t in use:
        j, w = picks(t)
        where[t] = len(ptr) - 1
        js.append(np.asarray(j, np.int64))
        ws.append(np.asarray(w, float))
        ptr.append(ptr[-1] + len(j))
    at = np.full((every, T), -1, np.int64)
    for k in range(every):
        t = np.arange(start - 1, end - 1)
        t = t[(t - (start - 1)) % every == k]
        at[k, t] = where[t]
        if k:                      # lịch bắt đầu muộn thì ngày đầu vẫn vào thị trường bằng danh sách của ngày đầu
            at[k, start - 1] = where[start - 1]
    return at, np.array(ptr, np.int64), np.concatenate(js) if js else np.zeros(0, np.int64), np.concatenate(ws) if ws else np.zeros(0)


def simulate(M, picks, start, end, every=20, expo=None, gate=None, wait=0, atr=None, stop0=0.0, trail=0.0, left=LEFT, settle=SETTLE):
    """Trả về giá trị tài khoản (lịch, phiên), vòng quay, phần đang nằm trong cổ phiếu và số lệnh."""
    at, ptr, js, ws = plans(M.T, picks, start, end, every)
    expo = np.ones(M.T) if expo is None else np.asarray(expo, float)
    gate = np.zeros((1, 1), np.bool_) if gate is None else gate
    atr = np.zeros((1, 1), np.float32) if atr is None else atr
    if atr.shape[0] == 1:
        atr = np.broadcast_to(np.float32(0), (M.T, M.N)).copy() if M.T * M.N < 2e7 else np.zeros((M.T, M.N), np.float32)
    return _many(M.O, M.C, M.buy_ok, M.sell_ok, M.slip, M.dead, M.fee, at, ptr, js, ws, expo, start, end, gate, wait, atr, float(stop0), float(trail), float(left), int(settle))


def top(score, ok, k=10, share=None, least=5):
    """Chọn k mã điểm cao nhất trong nhóm được phép, hoặc share phần đứng đầu. Chia đều."""
    def picks(t):
        j = np.where(ok[t] & np.isfinite(score[t]))[0]
        n = k if share is None else max(least, int(round(len(j) * share)))
        j = j[np.argsort(-score[t, j], kind="stable")[:n]]
        return j, np.full(len(j), 1.0 / max(n, 1))
    return picks


def everything(ok):
    def picks(t):
        j = np.where(ok[t])[0]
        return j, np.full(len(j), 1.0 / max(len(j), 1))
    return picks
