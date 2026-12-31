"""Tổng hợp xu hướng: thị trường chung, ngành, vĩ mô, khối ngoại và tin tức, kèm độ tin đo được trên quá khứ."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from . import fmt, macro, signals
from .market import INDEX_NAME

STATES = ("Giảm, dao động mạnh", "Trầm lắng", "Tăng, lan tỏa rộng")


class Outlook:
    def __init__(self, bots, learner):
        self.db, self.mk, self.info, self.learner = bots.db, bots.mk, bots.info, learner
        self.macro, self.pool = macro.Macro(bots.db, bots.info), ThreadPoolExecutor(4)

    def build(self, market, book):
        known = [r["symbol"] for r in self.db.all("SELECT symbol FROM watch WHERE market=?", market)]
        if market == "vn" and self.learner.profile:
            known = sorted(set(known) | set(self.learner.profile["core"]))
        parts = {"board": self.pool.submit(self.macro.board), "news": self.pool.submit(self.info.pulse, market, known if market == "vn" else [s.replace("USDT", "") for s in known])}
        if market == "vn":
            parts["flows"] = self.pool.submit(self.macro.flows)
        got = {k: f.result() for k, f in parts.items()}
        out = {"market": market, "index": INDEX_NAME[market], "board": got["board"], "news": got["news"], "ready": False, "busy": False}
        ix = self.mk.index(market)
        side = signals.regime(ix).get(ix["d"][-1]) if ix["d"] else None
        out["side"] = side
        if market == "crypto":
            out["mood"] = self.info.mood()
            return out
        out["flows"] = self._flows(got["flows"])
        t = self.learner.table()
        out.update({k: t.get(k) for k in ("ready", "busy", "step", "error", "day", "trend", "sectors")})
        out["sector_past"] = self.learner.profile["tested"].get("sector") if self.learner.profile else None
        if t.get("trend"):
            k = self.learner.profile["trend"]
            wind = macro.wind(got["board"], k["macro"])
            out["wind"], out["cal"], out["rel"] = wind, {"macro": k["macro_cal"], "inner": k["inner_cal"], "vol": k["vol_cal"]}, k["rel"]
            total = t["trend"]["inner"] + (wind if wind is not None else 0.0)
            n = sum(total > e for e in k["total"]["edges"])
            out["verdict"] = {"score": round(total, 2), "step": n, "steps": len(k["total"]["bins"]), **k["total"]["bins"][n], "t": k["total"]["t"], "risk": min(2, int(t["trend"]["vol_pct"] * 3)), "macro": wind is not None}
            by = out["flows"]["net"] if out["flows"] else {}
            for s in out["sectors"] or []:
                s["foreign"] = round(sum(sum(v for _, v in by.get(x, [])) for x in s["all"]), 1) if by else None
        return out

    @staticmethod
    def _flows(f):
        """Khối ngoại: 5, 20, 60 phiên, chuỗi mua bán ròng liên tiếp, mã được mua và bị bán nhiều nhất."""
        days = f["days"]
        if not days:
            return None
        net = [x[1] / 1e9 for x in days]
        run = 0
        for x in reversed(net):
            if run and (x > 0) != (run > 0):
                break
            run += 1 if x > 0 else -1
        share = sum(x[2] for x in days[-20:]) / 1e9 / min(20, len(days))
        tot = sorted(((s, sum(v for _, v in xs)) for s, xs in f["each"]["net"].items()), key=lambda x: x[1])
        return {"day": days[-1][0], "last": round(net[-1], 1), "d5": round(sum(net[-5:]), 1), "d20": round(sum(net[-20:]), 1), "d60": round(sum(net[-60:]), 1), "run": run, "avg": round(share, 1), "path": [[d[0], round(x, 1)] for d, x in zip(days[-60:], net[-60:])],
                "buy": [[s, round(v, 1)] for s, v in reversed(tot[-6:]) if v > 0], "sell": [[s, round(v, 1)] for s, v in tot[:6] if v < 0], "net": f["each"]["net"], "span": len(f["each"]["days"])}

    # ----- cho bot ngôn ngữ -----

    def lines(self, market):
        """Bản tóm tắt bằng chữ cho hội đồng, trợ lý và bot xu hướng."""
        o, out, P = self.build(market, "real"), [], lambda x, d=1: fmt.signed(x * 100, d) + "%"
        v, t = o.get("verdict"), o.get("trend")
        if v:
            out.append(f"Điểm xu hướng tổng hợp ở mức {v['step'] + 1} trên {v['steps']} (1 là xấu nhất). Quá khứ ở mức này, VN-Index 20 phiên sau tăng {fmt.pct(v['up'], 0)} số lần, trung bình {P(v['mean'])}. Mối liên hệ này yếu, chỉ nên tham khảo.")
            st = max(range(3), key=lambda i: t["states"][i])
            out.append(f"Mô hình trạng thái: {STATES[st]} (xác suất {fmt.pct(t['states'][st], 0)}). {fmt.pct(t['breadth'], 0)} số mã nằm trên MA50, 10 phiên trước chênh {P(t['dbreadth'], 0)}.")
            out.append(f"Biến động dự báo cao hơn {fmt.pct(t['vol_pct'], 0)} thời gian trong quá khứ, mức rủi ro {('thấp', 'vừa', 'cao')[v['risk']]}.")
        for x in o["board"]:
            if not x.get("error"):
                ch = fmt.signed(x["change"], 2) + " điểm" if x["level"] else P(x["change"])
                out.append(f"{x['name']}: {fmt.num(x['value'], 2 if x['value'] < 1000 else 0)}{x['unit'] if x['unit'] == '%' else ''}, {x['span']} phiên thay đổi {ch}." + (" Đang bất lợi cho cổ phiếu Việt Nam." if (x["push"] or 0) <= -0.7 else " Đang thuận lợi." if (x["push"] or 0) >= 0.7 else ""))
        f = o.get("flows")
        if f:
            out.append(f"Khối ngoại trên HOSE: 5 phiên {'mua' if f['d5'] > 0 else 'bán'} ròng {fmt.num(abs(f['d5']))} tỷ, 20 phiên {'mua' if f['d20'] > 0 else 'bán'} ròng {fmt.num(abs(f['d20']))} tỷ. {'Mua' if f['run'] > 0 else 'Bán'} ròng {abs(f['run'])} phiên liên tiếp.")
        for s in (o.get("sectors") or [])[:4]:
            out.append(f"Ngành mạnh theo học máy: {s['name']}, 60 phiên {P(s['r60'])} so với thị trường, đầu ngành {', '.join(s['top'])}.")
        for s in (o.get("sectors") or [])[-3:]:
            out.append(f"Ngành yếu theo học máy: {s['name']}, 60 phiên {P(s['r60'])} so với thị trường.")
        n = o["news"]
        if n:
            out.append(f"Sắc thái tin 7 ngày: {n['all']['good']} tin tốt, {n['all']['bad']} tin xấu trên {n['all']['n']} tin, chỉ số {fmt.signed(n['all']['index'], 2)} trên thang −1 đến 1.")
        return out, o


TREND_ASK = """Bạn là bot xu hướng, chuyên ghép vĩ mô, vi mô, dòng tiền và tin tức thành một bức tranh dễ hiểu.
Viết đúng bốn phần, mỗi phần bắt đầu bằng tên phần trên một dòng riêng:
BỨC TRANH CHUNG: ba câu, nói thị trường đang ở đâu và lực nào đang chi phối mạnh nhất.
VĨ MÔ: hai hoặc ba câu, nối các con số vĩ mô với tác động cụ thể lên cổ phiếu Việt Nam.
NGÀNH VÀ DÒNG TIỀN: hai hoặc ba câu, ngành nào đang khỏe, ngành nào nên tránh, khối ngoại đang làm gì.
CẦN THEO DÕI: ba gạch đầu dòng, mỗi dòng là một điều nếu xảy ra sẽ đổi bức tranh này, kèm mốc số nếu có.
Các tín hiệu mâu thuẫn nhau thì nói rõ là mâu thuẫn. Cả bài không quá 230 chữ."""
HEADS = ("BỨC TRANH CHUNG", "VĨ MÔ", "NGÀNH VÀ DÒNG TIỀN", "CẦN THEO DÕI")
