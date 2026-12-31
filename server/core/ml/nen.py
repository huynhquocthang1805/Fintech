"""Bot nến: chấm hình 5 cây nến gần nhất, khối lượng, dòng tiền và vị trí giá để đoán 5 phiên tới mã nào khá hơn mã nào.

Mô hình cây học từ 2008, đo trên từng năm mô hình chưa thấy (2013 đến 2026). Mọi tỷ lệ hiện cho người dùng nằm trong nen.json.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .. import candles, fmt
from .trees import Trees

HERE = Path(__file__).resolve().parent
p1 = lambda x, d=1: fmt.pct(abs(x), d)


def beside(x, d=1):
    """Hơn hay kém trung bình thị trường, viết thành chữ."""
    return "ngang trung bình thị trường" if abs(x) < 0.0005 else f"{'hơn' if x > 0 else 'kém'} trung bình thị trường {p1(x, d)}"


class Nen:
    def __init__(self):
        self.j, self.trees = json.loads((HERE / "nen.json").read_text(encoding="utf-8")), None

    def raw(self, X):
        """Điểm thô, càng cao thì 5 phiên tới càng dễ hơn các mã khác."""
        if self.trees is None:
            with np.load(HERE / "nen.npz") as z:
                self.trees = [Trees({k: z[f"{i}|{k}"] for k in "ftlrv"}) for i in range(self.j["model"])]
        return np.mean([t(X) for t in self.trees], 0)

    def place(self, raw):
        """Vị trí 1 đến 100 theo phân bố trong quá khứ, dùng khi chưa có bảng cả thị trường."""
        return int(np.clip(np.searchsorted(self.j["raw"], raw) + 1, 1, 100))

    def why(self, x, others):
        """Từng nhóm đặc trưng góp bao nhiêu: thay nhóm đó bằng của các mã khác rồi xem điểm đổi thế nào."""
        back = others[np.linspace(0, len(others) - 1, min(48, len(others))).astype(int)]
        full, out = float(self.raw(x[None])[0]), []
        for name, keys in candles.GROUPS:
            m, at = np.repeat(x[None], len(back), 0), [candles.FEATURES.index(k) for k in keys]
            m[:, at] = back[:, at]
            out.append((name, full - float(self.raw(m).mean())))
        top = max(max(abs(v) for _, v in out), 0.01)
        return [{"name": n, "value": round(v / top, 2)} for n, v in out]

    # ---------- viết thành chữ ----------

    def meaning(self, rank):
        """Các mã từng ở mức điểm này về sau ra sao."""
        c = self.j["cal"][min(9, (rank - 1) // 10)]
        return {"edge": c["edge"], "beat": c["beat"], "win": c["win"], "all": self.j["all"]["win"], "t": c["t"],
                "text": f"Từ {self.j['from']}, các mã ở mức điểm này 5 phiên sau {beside(c['edge'])}, có lãi {fmt.pct(c['win'], 0)} số lần (mọi mã: {fmt.pct(self.j['all']['win'], 0)})."}

    def timing(self, rank, share):
        """Ghép với hạng học máy: share là vị trí trong bảng, 0 là đứng đầu."""
        g = sum(share > e for e in (0.1, 0.3, 0.7, 0.9))
        part = "nến 30% đầu" if rank > 70 else "nến 30% cuối" if rank <= 30 else "nến giữa"
        now, good = self.j["cross"]["5"][part][g], self.j["cross"]["5"]["nến 30% đầu"][g]
        place = ("10% đầu bảng học máy", "phần khá của bảng học máy", "giữa bảng học máy", "phần yếu của bảng học máy", "10% cuối bảng học máy")[g]
        level = "cao" if rank > 70 else "thấp" if rank <= 30 else "trung bình"
        text = f"Mã ở {place} khi điểm nến {level}: 5 phiên sau {beside(now['edge'])}, có lãi {fmt.pct(now['win'], 0)} số lần."
        if rank <= 70 and g <= 1:
            text += f" Nếu định mua, chờ điểm nến lên trên 70 thì có lợi hơn: khi đó {beside(good['edge'])}."
        elif rank > 70 and g <= 1:
            text += " Đây là lúc thuận hơn để vào, nếu bạn đã định mua mã này."
        elif rank <= 30:
            text += " Chưa phải lúc bắt đáy."
        return {"text": text, "edge": now["edge"], "t": now["t"], "good": rank > 70 and g <= 1, "wait": rank <= 70 and g <= 1}

    def pattern(self, k):
        """Lời giải thích và kết quả thật của một mẫu nến."""
        name, side, n = candles.PATTERNS[k]
        look, book = candles.WORDS[k]
        r, base = self.j["patterns"][k], self.j["base"]
        a, b = r["5"], r["20"]
        sure = lambda x: abs(x["t"]) >= 2.5 and x["old"] * x["new"] > 0
        if a["edge"] * b["edge"] < 0 and sure(a) and abs(b["t"]) >= 1.9:
            say = "Tuần đầu hay đi ngược, sau đó mới nhỉnh hơn." if a["edge"] < 0 else "Nhỉnh hơn trong tuần đầu rồi hụt hơi."
            kind = "mixed"
        else:
            way = (1 if a["edge"] > 0 else -1) if sure(a) else (1 if b["edge"] > 0 else -1) if sure(b) else 0
            kind = "none" if not way else "same" if way == side else "against" if side else "same"
            say = {"none": "Chưa hơn gì chọn mã ngẫu nhiên, khác biệt còn trong phạm vi may rủi.", "same": "Có khác biệt thật nhưng nhỏ, đừng dùng một mình." if side else "Các phiên sau nhỉnh hơn một chút, đừng dùng một mình.",
                   "against": "Ngược với sách: mua vì mẫu này thường kém hơn mua mã khác." if side > 0 else "Ngược với sách: bán vì mẫu này thường là bán hụt."}[kind]
        return {"id": k, "name": name, "side": side, "n": n, "look": look, "book": book, "kind": kind, "say": say,
                "stat": f"{fmt.num(a['n'])} lần từ 2008. 5 phiên sau {beside(a['edge'])}, có lãi {fmt.pct(a['win'], 0)} số lần (mọi mã: {fmt.pct(base['5']['win'], 0)}). 20 phiên sau {beside(b['edge'])}."}

    def case(self, change, net):
        """Giá và lực mua bán chủ động trong ngày rơi vào tình huống nào."""
        k = None if change is None or net is None else "up_buy" if change >= 0.01 and net >= 0.15 else "up_sell" if change >= 0.01 and net <= -0.3 else "down_buy" if change <= -0.01 and net >= 0.15 else "down_sell" if change <= -0.01 and net <= -0.3 else None
        if not k:
            return None
        c = self.j["active"]["cases"][k]["5"]
        head = {"up_buy": "Giá tăng nhờ bên mua chủ động, dễ thành mua đuổi.", "up_sell": "Giá tăng nhưng bên bán chủ động hơn.", "down_buy": "Giá giảm dù bên mua chủ động đỡ.", "down_sell": "Giá giảm vì bị bán chủ động."}[k]
        tail = "" if abs(c["t"]) >= 2 else " Khác biệt này còn trong phạm vi may rủi."
        return {"id": k, "text": f"{head} Những phiên như vậy ({fmt.num(c['n'])} lần, 2023 đến 2025), 5 phiên sau {beside(c['edge'])}.{tail}"}

    def gauge(self, key, value):
        """Thước đo đang ở khoảng nào so với mọi mã, và những lần như vậy 5 phiên sau ra sao."""
        g = self.j["gauges"][key]
        lo, _, mid, _, hi = g["q"]
        k = sum(value > x for x in (g["q"][0], g["q"][1], g["q"][3], g["q"][4]))
        lean = (value - mid) / max(hi - mid, 1e-9) if value >= mid else (value - mid) / max(mid - lo, 1e-9)
        return {"lean": round(float(np.clip(lean, -1, 1)), 2), "edge": g["five"][k]["5"]["edge"], "t": g["five"][k]["5"]["t"]}

    def usual(self, value):
        """Khoảng chênh mua bán chủ động thường thấy trong một phiên, theo độ lớn của mã (tỷ đồng mỗi phiên)."""
        return self.j["active"]["big" if value >= 10 else "small"]

    def notes(self):
        """Câu dẫn cho từng bộ lọc ở Bảng giá."""
        c, k, s, r = self.j["active"]["cases"], self.j["cal"], self.j["sum"], self.j["patterns"]
        up, dn = s["up"]["now"]["20"], s["down"]["now"]["20"]
        return {
            "buyers": f"Giá tăng mà bên mua chủ động áp đảo: 5 phiên sau {beside(c['up_buy']['5']['edge'])}. Thấy bên mua mạnh rồi đuổi theo thường không lợi.",
            "sellers": f"Giá giảm vì bên bán chủ động áp đảo: 5 phiên sau {beside(c['down_sell']['5']['edge'])}. Nhưng bị bán chủ động nặng suốt 20 phiên thì 20 phiên sau {beside(c['long_sell']['20']['edge'])}.",
            "foreign": "Khối ngoại mua ròng hay bán ròng 20 phiên đều chưa cho thấy khác biệt rõ về sau, chỉ nên xem để hiểu ai đang giao dịch.",
            "volume": "Khối lượng tăng gấp đôi cho biết mã đang được chú ý. Riêng nó không nói giá sẽ đi hướng nào.",
            "bull": f"Mọi mẫu nến báo tăng theo sách gộp lại, 20 phiên sau {beside(up['edge'])}. Xem từng mã để biết mẫu nào đáng để ý.",
            "bear": f"Mọi mẫu nến báo giảm theo sách gộp lại, 20 phiên sau {beside(dn['edge'])}. Thấy mẫu báo giảm mà bán ngay thường là bán hụt.",
            "break": f"Vượt đỉnh 20 phiên với khối lượng lớn: 5 phiên đầu {beside(r['break_up']['5']['edge'])} vì hay rung lắc, 20 phiên sau {beside(r['break_up']['20']['edge'])}.",
            "nen": f"10% mã có điểm nến cao nhất, 5 phiên sau {beside(k[9]['edge'])}. Trừ phí mua bán thì phần hơn còn rất ít, nên dùng để chọn lúc vào chứ đừng lướt theo.",
            "ml": "Nhóm 10% đầu bảng học máy. Bản kiểm chứng đầy đủ nằm ở trang Bot AI.",
            "rule": "Đạt điều kiện mua của quy tắc kỹ thuật. Bấm vào mã để xem dừng lỗ và khối lượng nên mua.",
        }

    def lines(self, rank):
        """Cho các bot ngôn ngữ."""
        return [f"Điểm nến và sức mua bán (mô hình cây, thang 1 đến 100): {rank}. {self.meaning(rank)['text']}",
                f"Tên gọi các mẫu nến gần như không dự báo được gì ở Việt Nam: gộp mọi mẫu báo tăng theo sách, 20 phiên sau {beside(self.j['sum']['up']['now']['20']['edge'])}."]
