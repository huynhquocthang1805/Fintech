"""Vĩ mô thế giới, tỷ giá và dòng tiền khối ngoại, đều từ nguồn công khai không cần khóa.

FRED (Cục Dự trữ Liên bang St. Louis): lợi suất, VIX, S&P 500, chỉ số USD, dầu Brent. currency-api: tỷ giá USD/VND và vàng. VNDirect: khối ngoại.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from . import market as mk
from .info import FINFO, raw

FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}&cosd={}"
FX = "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@{}/v1/currencies/usd.min.json"
# mã: (tên, đơn vị, khoảng đo tính theo số quan sát, chiều ảnh hưởng khi tăng, là mức % hay là giá, vì sao)
SERIES = {
    "SP500": ("Chứng khoán Mỹ (S&P 500)", "", 20, 1, False, "Phố Wall tăng thường kéo tâm lý chung lên."),
    "VIXCLS": ("Chỉ số lo ngại VIX", "", 20, -1, True, "VIX tăng là thế giới đang né rủi ro."),
    "DGS10": ("Lợi suất trái phiếu Mỹ 10 năm", "%", 60, -1, True, "Lợi suất Mỹ tăng thì tiền rút khỏi thị trường mới nổi."),
    "DTWEXBGS": ("Sức mạnh đồng USD", "", 60, -1, False, "USD mạnh gây sức ép lên tỷ giá và khối ngoại."),
    "USDVND": ("Tỷ giá USD/VND", "đ", 60, -1, False, "Tỷ giá căng khiến khối ngoại bán và lãi suất khó giảm."),
    "DCOILBRENTEU": ("Dầu Brent", "USD", 60, 0, False, "Có lợi cho dầu khí, bất lợi cho vận tải và phân bón."),
    "GOLD": ("Vàng thế giới", "USD", 60, 0, False, "Vàng tăng nhanh thường là lúc nhà đầu tư tìm chỗ trú."),
}
KEY = {"SP500": "SPX", "VIXCLS": "VIX", "DGS10": "US10Y", "DTWEXBGS": "DXY", "USDVND": "USDVND"}   # tên trong phần hiệu chỉnh trend.json


class Macro:
    def __init__(self, db, info):
        self.db, self.info, self.pool = db, info, ThreadPoolExecutor(6)

    def _fred(self, code):
        def load():
            since = (mk.now_vn() - timedelta(days=900)).strftime("%Y-%m-%d")
            rows = [x.split(",") for x in raw(FRED.format(code, since)).decode("utf-8").strip().splitlines()[1:]]
            out = [[d, float(v)] for d, v in rows if v not in ("", ".")]
            if len(out) < 30:
                raise ValueError(code)
            return out
        return self.info._keep(f"fred.{code}", 6 * 3600, load) or []

    def _fx(self):
        """Tỷ giá và vàng: mỗi tuần một điểm trong năm qua, cộng vài ngày gần nhất."""
        def load():
            old, out = dict((x[0], x[1:]) for x in (self.db.cached("fx")[1] or [])), {}
            days = sorted({(mk.now_vn() - timedelta(days=k)).date() for k in [1, 2, 3] + list(range(7, 372, 7))})

            def one(d):
                k = d.isoformat()
                if k in old:
                    return k, old[k]
                try:
                    j = mk.fetch(FX.format(f"{d.year}.{d.month}.{d.day}"), 15)["usd"]
                    return k, [round(float(j["vnd"]), 1), round(1 / float(j["xau"]), 1)]
                except mk.NotFound:
                    return k, None
            for k, v in self.pool.map(one, days):
                if v:
                    out[k] = v
            if len(out) < 20:
                raise ValueError("fx")
            return [[k, *v] for k, v in sorted(out.items())]
        return self.info._keep("fx", 12 * 3600, load) or []

    def flows(self):
        """Khối ngoại toàn sàn HOSE theo ngày, và từng mã trong phiên gần nhất."""
        def load():
            j = mk.fetch(f"{FINFO}/foreigns?q=code:STOCK_HOSE&sort=tradingDate:desc&size=250&fields=tradingDate,buyVal,sellVal,netVal")
            days = [[r["tradingDate"], float(r["netVal"]), float(r["buyVal"]) + float(r["sellVal"])] for r in j["data"]][::-1]
            if not days:
                raise ValueError("foreigns")
            return days
        days = self.info._keep("foreign.hose", 1800, load) or []

        def each():
            net = {}
            for d, *_ in days[-5:]:
                key = f"foreign.{d}"
                body = self.db.cached(key)[1]
                if body is None or d == days[-1][0]:
                    j = mk.fetch(f"{FINFO}/foreigns?q=tradingDate:{d}~type:STOCK&sort=netVal:desc&size=2000&fields=code,netVal", 20)
                    body = {r["code"]: round(float(r["netVal"]) / 1e9, 2) for r in j["data"] if len(r["code"]) == 3 and abs(float(r["netVal"])) > 1e7}
                    self.db.keep(key, body)
                for s, v in body.items():
                    net.setdefault(s, []).append([d, v])
            return {"days": [d for d, *_ in days[-5:]], "net": net}
        return {"days": days, "each": (self.info._keep("foreign.each", 1800, each) if days else None) or {"days": [], "net": {}}}

    def board(self):
        """Mỗi chỉ số một dòng: giá trị, thay đổi, mức bất thường và tác động lên cổ phiếu Việt Nam."""
        codes = [c for c in SERIES if c not in ("USDVND", "GOLD")]
        got = dict(zip(codes, self.pool.map(self._fred, codes)))
        fx, out = self._fx(), []
        got["USDVND"], got["GOLD"] = [[r[0], r[1]] for r in fx], [[r[0], r[2]] for r in fx]
        for code, (name, unit, span, sign, level, why) in SERIES.items():
            s = got.get(code) or []
            days = span if code not in ("USDVND", "GOLD") else round(span * 1.45)   # chuỗi tỷ giá thưa, phải tính theo ngày lịch
            if len(s) < 10:
                out.append({"id": code, "name": name, "error": True})
                continue
            now, last = s[-1][1], mk.date.fromisoformat(s[-1][0])
            if code in ("USDVND", "GOLD"):
                before = min(s, key=lambda r: abs((last - mk.date.fromisoformat(r[0])).days - days))[1]
                past = [abs(b[1] / a[1] - 1) for a, b in zip(s, s[8:])]
                scale = (sum(x * x for x in past) / len(past)) ** 0.5 if past else 0.01
            else:
                before = s[-1 - span][1] if len(s) > span else s[0][1]
                past = [(b[1] - a[1]) if level else (b[1] / a[1] - 1) for a, b in zip(s, s[span:])]
                scale = (sum(x * x for x in past) / len(past)) ** 0.5 if past else 1.0
            change = now - before if level else now / before - 1
            z = max(-3.0, min(3.0, change / scale)) if scale else 0.0
            step = max(1, len(s) // 90) if len(s) > 120 else 1
            out.append({"id": code, "name": name, "unit": unit, "at": s[-1][0], "value": now, "change": change, "level": level, "span": span, "z": round(z, 2), "push": round(z * sign, 2) if sign else None, "sign": sign, "why": why,
                        "path": [round(r[1], 4) for r in s[-250:][::step]]})
        return out


def wind(board, k):
    """Điểm gió vĩ mô, dùng đúng năm thước đo và hằng số đã hiệu chỉnh trên quá khứ."""
    got = []
    for x in board:
        if x["id"] in KEY and not x.get("error"):
            _, sign, _, mean, std = k[KEY[x["id"]]]
            got.append(max(-3.0, min(3.0, sign * (x["change"] - mean) / std)) if x["id"] != "DTWEXBGS" else x["push"])   # chỉ số USD rộng dao động ít hơn DXY nên dùng thang riêng của nó
    return round(sum(got) / len(got), 3) if len(got) >= 3 else None


__all__ = ["Macro", "wind", "SERIES"]
