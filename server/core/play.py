"""Chơi theo giá trực tiếp: cất lại từng ván, và trả lời câu quan trọng nhất là bạn có hơn bấm bừa không."""
from __future__ import annotations

import json
import math

from .market import clean, now_vn
from .service import Bad

MINUTES = (5, 15, 30)
TOP = 400


class Play:
    def __init__(self, db):
        self.db = db

    def rows(self, market):
        got = self.db.all("SELECT * FROM round WHERE market=? ORDER BY id DESC LIMIT ?", market, TOP)
        return [{**r, "path": json.loads(r["path"] or "[]"), "acts": json.loads(r["acts"] or "[]")} for r in got]

    def page(self, market):
        rows = self.rows(market)
        return {"rows": [{**r, "path": thin(r["path"], 60)} for r in rows[:60]], "sum": self.sum(rows)}

    @staticmethod
    def sum(rows):
        """Bấm bừa thì hạng của bạn rải đều từ 0 tới 1, trung bình một nửa. Lệch khỏi một nửa bao xa mới là không phải may rủi."""
        ranked = [r["rank"] for r in rows if r["rank"] is not None]
        n = len(ranked)
        if not n:
            return {"n": len(rows), "ranked": 0, "mean": None, "z": None, "win": sum(r["ret"] > 0 for r in rows), "beat": sum(r["ret"] > r["hold"] for r in rows), "need": 30}
        mean = sum(ranked) / n
        return {"n": len(rows), "ranked": n, "mean": mean, "z": (mean - .5) * math.sqrt(12 * n), "win": sum(r["ret"] > 0 for r in rows), "beat": sum(r["ret"] > r["hold"] for r in rows), "need": max(0, 30 - n)}

    def save(self, market, b):
        """Nhận một ván vừa xong. Tính lại từ các lần bấm để số trong sổ luôn khớp với đường giá."""
        try:
            symbol, mins, fee, tax = clean(market, b.get("symbol")), int(b["mins"]), float(b["fee"]), float(b["tax"])
            path = [[float(t), float(p)] for t, p in b["path"]][:4000]
            acts = [[float(t), float(p), 1 if k > 0 else -1] for t, p, k in b.get("acts") or []][:400]
            rank = None if b.get("rank") is None else float(b["rank"])
        except (KeyError, TypeError, ValueError):
            raise Bad("Ván này gửi về không đủ số liệu.")
        nums = [x for row in path + acts for x in row] + [fee, tax]
        if mins not in MINUTES or len(path) < 2 or any(not math.isfinite(x) for x in nums) or any(p <= 0 for _, p in path) or (rank is not None and not 0 <= rank <= 1):
            raise Bad("Ván này gửi về không hợp lệ.")
        ret, hold = result(path, acts, fee, tax), path[-1][1] / path[0][1] * (1 - fee - tax) / (1 + fee) - 1
        self.db.run("INSERT INTO round(market,at,symbol,mins,fee,ret,hold,rank,trades,path,acts) VALUES(?,?,?,?,?,?,?,?,?,?,?)", market, now_vn().isoformat()[:16], symbol, mins, fee + tax, ret, hold, rank if acts else None,
                    sum(k > 0 for _, _, k in acts), json.dumps(thin(path, 240), separators=(",", ":")), json.dumps(acts, separators=(",", ":")))
        return self.page(market)

    def clear(self, market):
        self.db.run("DELETE FROM round WHERE market=?", market)
        return self.page(market)


def result(path, acts, fee, tax):
    """Lãi/lỗ của một ván mua hết, bán hết: phí tính cả hai đầu, hết giờ còn giữ thì bán ở giá cuối."""
    cash, qty = 1.0, 0.0
    for _, p, k in acts:
        if k > 0 and not qty:
            qty, cash = cash / (p * (1 + fee)), 0.0
        elif k < 0 and qty:
            cash, qty = qty * p * (1 - fee - tax), 0.0
    if qty:
        cash = qty * path[-1][1] * (1 - fee - tax)
    return cash - 1


def thin(path, n):
    """Bớt điểm cho nhẹ nhưng giữ điểm đầu và điểm cuối."""
    if len(path) <= n:
        return path
    step = (len(path) - 1) / (n - 1)
    return [path[round(i * step)] for i in range(n)]
