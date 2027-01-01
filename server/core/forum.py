"""Phòng họp thị trường: các bot bàn về VN-Index trong 20 phiên tới, rồi chủ tọa chốt nên đi đủ hay nửa quy mô.

Mỗi ghế chỉ được đọc phần số liệu của mình và nói trước khi nghe người khác, vì cùng đọc một thứ thì các bot chỉ hùa theo nhau.
Sau đó phe tăng và phe giảm lấy bằng chứng của mọi ghế ra cãi, mỗi bên phải trả lời điểm mạnh nhất của bên kia.
Chưa nối AI thì cuộc họp vẫn diễn ra bằng số liệu và thống kê quá khứ. Có AI thì lời nói do AI viết, còn xác suất của phần mềm vẫn tính riêng
để về sau so được AI có hơn không. Lần họp nào cũng được ghi lại và chấm sau 20 phiên.
"""
from __future__ import annotations

import json
import math
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from . import facts, fmt, llm
from .market import INDEX_NAME, last_closed, now_vn
from .ml import fan

HERE = Path(__file__).resolve().parent / "ml"
SPAN = 20         # số phiên cuộc họp nhìn tới
SEATS = ("xu-huong", "dong-tien", "nganh", "vi-mo", "tin-tuc", "mo-hinh", "tien-le")
NAMES = {"xu-huong": "Xu hướng", "dong-tien": "Dòng tiền", "nganh": "Ngành và độ rộng", "vi-mo": "Vĩ mô", "tin-tuc": "Tin tức", "mo-hinh": "Mô hình học sâu", "tien-le": "Tiền lệ",
         "phe-tang": "Phe tăng", "phe-giam": "Phe giảm", "truong-nhom": "Chủ tọa"}
STATES = ("giảm và dao động mạnh", "trầm lắng", "tăng, nhiều mã cùng lên")
MACRO = {"SP500": "chứng khoán Mỹ", "VIXCLS": "chỉ số lo ngại VIX", "DGS10": "lợi suất Mỹ 10 năm", "DTWEXBGS": "đồng USD", "USDVND": "tỷ giá USD/VND"}
TRUST = 0.35      # AI chưa có thành tích đoán chỉ số nên chỉ lấy một phần chênh lệch so với mức bình thường. Các thử nghiệm phòng họp AI cho thấy kéo về như vậy thì sai ít hơn
CALLS = {"full": "Mua đủ mức thường ngày", "half": "Chỉ mua nửa mức thường ngày"}
P = lambda x, d=1: fmt.signed(x * 100, d) + "%"
U = lambda x: fmt.pct(x, 0)
clip = lambda x, lo=-1.0, hi=1.0: max(lo, min(hi, x))
logit = lambda p: math.log(p / (1 - p))
sig = lambda x: 1 / (1 + math.exp(-x))


# ---------- lời dặn khi có AI ----------

ROLE = {
    "xu-huong": "Bạn đọc xu hướng giá của VN-Index: vị trí so với các đường trung bình, đà, trạng thái thị trường.",
    "dong-tien": "Bạn đọc dòng tiền: khối ngoại, bên mua và bên bán chủ động, giá trị giao dịch, số mã tăng giảm.",
    "nganh": "Bạn đọc độ rộng thị trường và các ngành: bao nhiêu mã đang khỏe, ngành nào dẫn, ngành nào đuối.",
    "vi-mo": "Bạn đọc vĩ mô: lãi suất Mỹ, đồng USD, tỷ giá, VIX, chứng khoán thế giới, và chúng đang đỡ hay cản cổ phiếu Việt Nam.",
    "tin-tuc": "Bạn đọc tin tức bảy ngày qua: sắc thái chung, chuyện nào thật sự có thể đổi hướng thị trường, chuyện nào chỉ là ồn ào.",
    "mo-hinh": "Bạn đọc kết quả của các mô hình học máy: dự báo gộp từ hàng trăm mã, biến động dự báo, và mức đáng tin của chính các mô hình đó.",
    "tien-le": "Bạn đọc tiền lệ: những lần thị trường từng giống hôm nay nhất, sau đó đã xảy ra gì, và lần này khác ở đâu.",
}
SAY = """Đây là phòng họp về VN-Index trong {span} phiên tới. Bạn chỉ thấy phần số liệu của mình, các bot khác thấy phần khác.
Hãy nói điều số liệu của bạn cho thấy, đừng đoán ý người khác và đừng nói dựa.
Trong quá khứ VN-Index tăng sau {span} phiên khoảng {base} số lần. Chỉ lệch xa mức đó khi bằng chứng thật rõ.
Trả lời đúng theo mẫu sau, không thêm phần nào khác:
CHIỀU: TĂNG hoặc ĐI NGANG hoặc GIẢM
XÁC SUẤT TĂNG: một số từ 0 đến 100
- ý thứ nhất, kèm con số làm bằng chứng
- ý thứ hai
- ý thứ ba
Mỗi ý một dòng, tối đa 30 chữ."""
OPEN = """Bạn là luật sư của {side}. Việc của bạn là dựng lập luận mạnh nhất cho khả năng VN-Index {way} trong {span} phiên tới, từ những gì các ghế vừa nói.
Chỉ dùng bằng chứng có thật trong phần dưới, chọn cái mạnh nhất, bỏ cái yếu. Bằng chứng yếu mà cố dùng thì bên kia sẽ bẻ.
Viết đúng ba gạch đầu dòng, mỗi dòng tối đa 35 chữ và có ít nhất một con số."""
BACK = """Bạn là luật sư của {side}. Bên kia vừa trình bày. Hãy trả lời thẳng vào điểm mạnh nhất của họ, không lảng sang chuyện khác.
Viết đúng ba dòng:
- PHẢN BÁC: điểm mạnh nhất của bên kia sai hoặc thiếu ở đâu, kèm con số
- NHẮC LẠI: vì sao bằng chứng của bạn vẫn đứng vững
- THỪA NHẬN: một điều bên kia nói đúng mà bạn không bác được
Mỗi dòng tối đa 40 chữ."""
CHAIR = """Bạn là chủ tọa phòng họp về VN-Index. Bạn đã nghe từng ghế nói riêng và hai phe tranh luận.
Cách chốt:
- Quá khứ cho thấy đoán chiều chỉ số rất khó, vì vậy XÁC SUẤT TĂNG chỉ nên lệch khỏi {base} khi nhiều ghế độc lập cùng chỉ một hướng. Đừng đếm phe nào nói hay hơn.
- Nhiều ghế đồng ý vì cùng dựa vào một chuyện thì chỉ tính là một bằng chứng.
- Quy tắc đã kiểm chứng: VN-Index dưới MA200 thì đi nửa quy mô. Muốn làm khác phải nêu lý do thật rõ.
- Không hứa lợi nhuận, không nói chắc.
Trả lời đúng theo mẫu sau, không thêm phần nào khác:
KẾT LUẬN: ĐỦ QUY MÔ hoặc NỬA QUY MÔ
XÁC SUẤT TĂNG: một số từ 0 đến 100
TÓM TẮT: một hoặc hai câu, nói thẳng nên làm gì và vì sao.
VÌ SAO:
- tối đa ba ý, mỗi ý một dòng
SAI KHI:
- tối đa hai điều nếu xảy ra thì kết luận này không còn đúng, kèm mốc số nếu có
VIỆC NÊN LÀM:
- tối đa ba việc cụ thể người dùng làm được ngay"""
WAYS = {"TĂNG": "good", "ĐI NGANG": "flat", "GIẢM": "bad"}


def percent(text):
    """Xác suất tăng mà bot AI nói ra, đổi về 0 đến 1. Chỉ đọc đúng dòng đã dặn, vì trong các ý cũng hay có chữ xác suất."""
    t = text.upper()
    m = re.search(r"XÁC SUẤT(?: VN-INDEX)? (TĂNG)\W*?(\d{1,3}(?:[.,]\d+)?)(?![\d/])", t) or re.search(r"^\W*XÁC SUẤT(?: (GIẢM))?\W*:\W*?(\d{1,3}(?:[.,]\d+)?)(?![\d/])", t, re.M)
    if not m:
        return None
    v = float(m[2].replace(",", "."))
    v = v if v <= 1 and re.search(r"[.,]", m[2]) else v / 100      # có model viết 0,65 thay vì 65
    return clip(1 - v if m[1] == "GIẢM" else v, 0.02, 0.98) if v <= 1 else None


def plainly(text):
    """Bỏ các dòng chỉ để máy đọc: chiều và xác suất do chính bot ước lượng, không phải số lấy từ dữ liệu."""
    return "\n".join(x for x in text.split("\n") if not re.match(r"\W*(CHIỀU|XÁC SUẤT)", x.strip().upper()))


def calm(x):
    """GHẾ XU HƯỚNG trong lời AI thành ghế xu hướng, bỏ thẻ dữ liệu chép lẫn vào."""
    x = re.sub(r"</?\w+>", "", x)
    for name in NAMES.values():
        x = re.sub(rf"\bGHẾ {re.escape(name.upper())}\b", f"ghế {name.lower()}", x)
    return x[:1].upper() + x[1:]


def points(text, most=3, long=260):
    """Các ý trong một đoạn AI viết. Model nhỏ hay quên gạch đầu dòng thì lấy từng dòng."""
    from .bots import bullets
    got = []
    for x in bullets(text) or [x.strip() for x in text.split("\n")]:
        x = calm(x)
        if len(x) > long:      # cắt ở cuối câu gần nhất, không có thì cắt ở khoảng trắng
            cut = max(x.rfind(". ", 80, long), x.rfind("; ", 80, long))
            x = x[:cut + 1] if cut > 0 else x[:x.rfind(" ", 0, long)] + "…"
        if x and not re.match(r"Hôm nay là \d", x):      # model nhỏ hay chép lại câu mở đầu của lời dặn
            got.append(x)
    return got[:most]


class Forum:
    def __init__(self, bots):
        self.ai, self.db, self.mk = bots, bots.db, bots.mk
        self.lock = threading.Lock()
        self.db.run("CREATE TABLE IF NOT EXISTS forum(id INTEGER PRIMARY KEY, day TEXT, at TEXT, mode TEXT, px REAL, p REAL, body TEXT)")
        try:
            self.k = json.loads((HERE / "ho-so.json").read_text(encoding="utf-8")).get("forum")
        except (OSError, ValueError):
            self.k = None
        self.old = None

    # ----- số liệu riêng của từng ghế -----

    def read(self):
        """Mỗi ghế: độ nghiêng −1..1, vài câu có số, và quá khứ lúc nghiêng như vậy."""
        o, ix = self.ai.view.build("vn", "real"), self.mk.index("vn")
        if not self.k or "now" not in (o.get("trend") or {}) or len(ix["c"]) < 260:      # bảng của bản cũ chưa có đủ số đo thì đợi bot học máy chấm lại
            return None
        end = last_closed("vn", "1d", ix)
        c, day, t, seats = np.array(ix["c"][:end + 1], float), ix["d"][end], o["trend"], {}
        for name in SEATS:
            got = getattr(self, "_" + name.replace("-", "_"))(o, c, ix["d"][:end + 1], t)
            if got:
                seats[name] = got
        for name, s in seats.items():
            s["proof"] = [(name, x, round(float(w), 2)) for x, w in s["say"]]      # từng bằng chứng nghiêng về phe nào, mạnh tới đâu
            s["say"] = [x for x, _ in s["say"]]
            s["lean"] = round(clip(s["lean"]), 2)
            s["cal"] = self._past(name, s["lean"])
        pool = self.pool(seats)
        ma = float(c[-200:].mean())
        return {"day": day, "price": float(c[-1]), "ma200": ma, "above": bool(c[-1] > ma), "seats": seats, **pool, "vol": t["vol_pct"]}

    def _z(self, k, v):
        m, s = self.k["con"][k]
        return clip((v - m) / s, -3, 3) if v is not None and s else 0.0

    def _past(self, name, lean):
        k = self.k["seats"].get(name)
        if not k:
            return None
        i = sum(lean > e for e in k["edges"])
        return {**k["bins"][i], "at": i, "k": max(0.0, k["k"])}

    def _xu_huong(self, o, c, d, t):
        n, st = t["now"], t["states"]
        lean = math.tanh(sum(self._z(k, n[k]) for k in ("mom20", "mom120", "ma200", "kalman", "state")) / 5 * 0.8)
        ma50, ma200, top = c[-50:].mean(), c[-200:].mean(), max(range(3), key=lambda i: st[i])
        r20, gap = c[-1] / c[-21] - 1, c[-1] / ma200 - 1
        say = [(f"VN-Index {fmt.num(c[-1], 0)} điểm, 20 phiên {P(r20)}, 60 phiên {P(c[-1] / c[-61] - 1)}, 250 phiên {P(c[-1] / c[-251] - 1)}.", clip(r20 / 0.06)),
               (f"Chỉ số {'cao' if c[-1] > ma50 else 'thấp'} hơn MA50 {fmt.pct(abs(c[-1] / ma50 - 1))} và {'cao' if gap > 0 else 'thấp'} hơn MA200 {fmt.pct(abs(gap))}.", 0.45 * np.sign(gap) + 0.35 * np.sign(c[-1] - ma50)),
               (f"Mô hình trạng thái đọc là {STATES[top]}, xác suất {U(min(st[top], 0.99))}. Nhịp hiện tại đã kéo dài khoảng {fmt.num(t['run'])} phiên.", (-0.6, 0.0, 0.6)[top])]
        like = self._alike(c, gap)
        if like:
            say.append((f"{like['n']} đợt trước đây chỉ số cũng {'cao' if gap > 0 else 'thấp'} hơn MA200 chừng này, {SPAN} phiên sau tăng {like['up']} đợt, trung bình {P(like['mean'])}.", clip((like["up"] / like["n"] - self.k["base"]) / 0.2) * 0.8))
        return {"lean": lean, "say": say}

    @staticmethod
    def _alike(c, gap):
        """Những đợt chỉ số từng cách MA200 một khoảng gần bằng bây giờ, mỗi đợt cách nhau ít nhất 20 phiên."""
        if len(c) < 800 or abs(gap) < 0.04:
            return None
        ma = np.convolve(c, np.ones(200) / 200, "valid")
        g, got = c[199:] / ma - 1, []
        for i in np.where(np.abs(g - gap) < 0.02)[0]:
            if i + SPAN < len(g) and (not got or i - got[-1] >= SPAN):
                got.append(int(i))
        if len(got) < 8:
            return None
        after = [c[199 + i + SPAN] / c[199 + i] - 1 for i in got]
        return {"n": len(got), "up": sum(x > 0 for x in after), "mean": float(np.mean(after))}

    def _dong_tien(self, o, c, d, t):
        f, say, got = o.get("flows"), [], []
        if f:
            x5, x20 = clip(f["d5"] / max(5 * f["avg"] * 0.12, 1), -3, 3), clip(f["d20"] / max(20 * f["avg"] * 0.08, 1), -3, 3)
            got += [x5, x20]
            kind = lambda v: "mua ròng" if v > 0 else "bán ròng"
            say.append((f"Khối ngoại {kind(f['d5'])} {fmt.num(abs(f['d5']))} tỷ trong 5 phiên, {kind(f['d20'])} {fmt.num(abs(f['d20']))} tỷ trong 20 phiên" + (f", đã {kind(f['run'])} {abs(f['run'])} phiên liền." if abs(f["run"]) >= 3 else "."), clip((x5 + x20) / 4)))
        rows = [r for r in self.ai.board.live()[1].values() if r and r[0] and r[1] and (r[8] or 0) >= 1]
        if len(rows) >= 80:
            up, down = sum(r[0] > r[1] * 1.0005 for r in rows), sum(r[0] < r[1] * 0.9995 for r in rows)
            val, buy, sell = sum(r[8] for r in rows), sum((r[9] or 0) * r[0] for r in rows), sum((r[10] or 0) * r[0] for r in rows)
            wide = (up - down) / max(up + down, 1)
            got.append(clip(wide * 2, -3, 3))
            say.append((f"Phiên gần nhất, trong các mã giao dịch từ 1 tỷ đồng có {fmt.num(up)} mã tăng, {fmt.num(down)} mã giảm, khớp tổng cộng {fmt.num(val)} tỷ đồng.", clip(wide * 1.2)))
            if buy + sell > 0:
                share = buy / (buy + sell)
                got.append(clip((share - 0.5) * 20, -3, 3))
                say.append((f"Bên mua chủ động chiếm {fmt.pct(share)} khối lượng khớp chủ động, {'bên mua đang gấp hơn' if share > 0.515 else 'bên bán đang gấp hơn' if share < 0.485 else 'hai bên gần ngang nhau'}.", clip((share - 0.5) * 9)))
        return {"lean": math.tanh(sum(got) / len(got) * 0.6), "say": say} if got else None

    def _nganh(self, o, c, d, t):
        n, s = t["now"], o.get("sectors") or []
        lean = math.tanh((self._z("breadth", n["breadth"]) + self._z("dbreadth", n["dbreadth"])) / 2 * 0.8)
        say = [(f"{U(t['breadth'])} số mã nằm trên MA50, {'tăng' if t['dbreadth'] >= 0 else 'giảm'} {fmt.num(abs(t['dbreadth']) * 100)} điểm phần trăm sau 10 phiên.", clip((t["breadth"] - 0.5) * 1.6 + t["dbreadth"] * 1.5))]
        if len(s) >= 6:
            by = sorted(s, key=lambda x: -x["r20"])
            say.append((f"Vẫn có chỗ khỏe: 20 phiên qua {by[0]['name'].lower()} {P(by[0]['r20'])} và {by[1]['name'].lower()} {P(by[1]['r20'])} so với thị trường.", 0.25))
            say.append((f"Đuối nhất là {by[-1]['name'].lower()} {P(by[-1]['r20'])} và {by[-2]['name'].lower()} {P(by[-2]['r20'])} so với thị trường.", -0.25))
        a = t["absorb_pct"]
        say.append((f"Các mã đang cùng chạy một hướng ở mức cao hơn {U(a)} thời gian trong quá khứ, {'dễ rơi dây chuyền' if a > 0.7 else 'mã khỏe và mã yếu tách nhau rõ' if a < 0.3 else 'mức thường gặp'}.", -0.5 if a > 0.7 else 0.3 if a < 0.3 else 0.0))
        return {"lean": lean, "say": say}

    def _vi_mo(self, o, c, d, t):
        rows = [x for x in o["board"] if not x.get("error") and x["id"] in MACRO and x.get("push") is not None]
        if o.get("wind") is None or not rows:
            return None
        ch = lambda x: (fmt.num(abs(x["change"]), 2) + " điểm") if x["level"] else fmt.pct(abs(x["change"]))
        head = lambda w: w[0].upper() + w[1:]
        big = sorted(rows, key=lambda x: -abs(x["push"]))[:4]
        say = [(f"{head(MACRO[x['id']])} {'tăng' if x['change'] > 0 else 'giảm'} {ch(x)} sau {x['span']} phiên, {'đang đỡ' if x['push'] > 0 else 'đang cản'} cổ phiếu Việt Nam.", clip(x["push"] / 2)) for x in big]
        return {"lean": math.tanh(o["wind"] * 1.2), "say": say}

    def _tin_tuc(self, o, c, d, t):
        n = o.get("news")
        if not n:
            return None
        a, tone = n["all"], {"good": 0.35, "bad": -0.35}
        say = [(f"Bảy ngày qua có {fmt.num(a['good'])} tin tốt và {fmt.num(a['bad'])} tin xấu trên {fmt.num(a['n'])} tin, sắc thái chung {fmt.signed(a['index'], 2)} trên thang −1 đến 1.", clip(a["index"] * 4))]
        say += [(f"{'Tin tốt' if x['label'] == 'good' else 'Tin xấu' if x['label'] == 'bad' else 'Đáng chú ý'}: {x['title']} ({x['source']}).", tone.get(x["label"], 0.0) + 0.02 * min(x["count"], 5) * np.sign(tone.get(x["label"], 0.0))) for x in n["stories"][:3]]
        return {"lean": math.tanh(a["index"] * 4), "say": say}

    def _mo_hinh(self, o, c, d, t):
        m, band, say, v = (self.ai.ml.kept() or {}).get("deep"), self.band(c), [], t["vol_pct"]
        lean = clip((m["up"] - m["usual"]) / max(m["std"], 0.02) * 0.4) if m else 0.0
        if m:
            say.append((f"Transformer đọc {fmt.num(m['n'])} mã: {U(m['up'])} số mã có mức giữa của dự báo cao hơn giá hiện tại, bình thường là {U(m['usual'])}.", lean))
        say.append((f"Tám trên mười lần, VN-Index sau {SPAN} phiên sẽ nằm trong khoảng {fmt.num(band['low'])} đến {fmt.num(band['high'])} điểm.", 0.0))
        say.append((f"Biến động dự báo cao hơn {U(v)} thời gian trong quá khứ, {'nên hẹp tay' if v > 0.7 else 'sóng đang êm' if v < 0.3 else 'ở mức thường gặp'}.", -0.5 if v > 0.7 else 0.3 if v < 0.3 else 0.0))
        return {"lean": lean, "say": say}

    def _tien_le(self, o, c, d, t):
        tw = self.twins(o, c, d, t)
        if not tw:
            return None
        n, up = len(tw["rows"]), tw["up"]
        lean, near, worst = clip((up / n - self.k["base"]) / 0.2), tw["rows"][0], min(tw["rows"], key=lambda r: r["after"])
        say = [(f"Trong {n} lần thị trường giống hôm nay nhất từ 2009, {SPAN} phiên sau có {up} lần tăng, trung bình {P(tw['mean'])}.", lean),
               (f"Giống nhất là ngày {facts.day(near['d'])}, {SPAN} phiên sau {P(near['after'])}.", clip(near["after"] * 8, -0.5, 0.5)),
               (f"Lần xấu nhất là ngày {facts.day(worst['d'])}, {SPAN} phiên sau {P(worst['after'])}.", clip(worst["after"] * 4, -0.6, 0.0))]
        return {"lean": lean, "say": say, "twins": tw["rows"][:8]}

    # ----- tiền lệ và khoảng dự báo -----

    def _table(self):
        if self.old is None:
            with np.load(HERE / "tien-le.npz") as z:
                self.old = {k: z[k] for k in z.files}
        return self.old

    def twins(self, o, c, d, t, want=20):
        """Những phiên quá khứ giống hôm nay nhất theo tám số đo, cách nhau ít nhất 20 phiên."""
        try:
            z = self._table()
        except (OSError, KeyError, ValueError):
            return None
        n, vix = t["now"], next((x["value"] for x in o["board"] if x["id"] == "VIXCLS" and not x.get("error")), None)
        now = np.array([self._z(k, {**n, "vix": vix if vix is not None else self.k["con"]["vix"][0]}[k]) for k in self.k["twin"]])
        gap, got = ((z["x"].astype(float) - now) ** 2).sum(1), []
        at = {int(x.replace("-", "")): i for i, x in enumerate(d)}
        last = len(z["d"]) - 1 - SPAN
        for i in np.argsort(gap[:last + 1], kind="stable"):
            if all(abs(i - j) > SPAN for j in got):
                got.append(int(i))
            if len(got) >= want:
                break
        rows = []
        for i in got:
            k = at.get(int(z["d"][i]))      # có VN-Index thật của ngày ấy thì dùng số thật
            path = c[k:k + SPAN + 1] / c[k] - 1 if k is not None and k + SPAN < len(c) else z["v"][i:i + SPAN + 1] / z["v"][i] - 1
            s = str(int(z["d"][i]))
            rows.append({"d": f"{s[:4]}-{s[4:6]}-{s[6:]}", "after": round(float(path[-1]), 4), "path": [round(float(x), 4) for x in path], "like": round(float(np.exp(-gap[i] / 16)), 2)})
        a = [r["after"] for r in rows]
        return {"rows": rows, "up": sum(x > 0 for x in a), "mean": sum(a) / len(a)}

    @staticmethod
    def band(c):
        """Quạt dự báo của VN-Index và khoảng 8 trên 10 của 20 phiên tới."""
        f = fan.ahead(c, fan.conf()["index"], 0.002)
        q = f["q"][f["h"].index(SPAN)]
        return {**f, "low": q[fan.LOW], "mid": q[fan.MID], "high": q[fan.HIGH]}

    # ----- gộp ý kiến -----

    def pool(self, seats):
        """Cộng tỷ lệ cược của các ghế, mỗi ghế nặng nhẹ theo điều đo được trên quá khứ. Ghế chưa đo được chỉ có tiếng nói nhỏ."""
        base = self.k["base"]
        x = sum((s["cal"]["k"] if s["cal"] else 0.1) * s["lean"] for s in seats.values()) / max(len(seats), 1) * 2
        lean = sum(s["lean"] for n, s in seats.items() if n in ("xu-huong", "nganh", "vi-mo", "tien-le")) / max(sum(n in ("xu-huong", "nganh", "vi-mo", "tien-le") for n in seats), 1)
        i = sum(lean > e for e in self.k["all"]["edges"])
        for s in seats.values():
            s["p"] = round(sig(logit(base) + (s["cal"]["k"] if s["cal"] else 0.1) * s["lean"]), 3)
        return {"p": round(sig(logit(base) + x), 3), "base": base, "lean": round(lean, 2), "past": {**self.k["all"]["bins"][i], "at": i}}

    # ----- cuộc họp bằng số liệu -----

    def argue(self, g):
        """Hai phe lấy bằng chứng mạnh nhất của mọi ghế, rồi trả lời điểm mạnh nhất của bên kia bằng điều đã xảy ra trong quá khứ."""
        proof, out, side = [x for s in g["seats"].values() for x in s["proof"]], {}, {}
        for way in (1, -1):
            got = []
            for x in sorted((x for x in proof if x[2] * way >= 0.2), key=lambda x: -x[2] * way):
                if sum(y[0] == x[0] for y in got) < 2 and len(got) < 3:      # mỗi ghế góp nhiều nhất hai ý
                    got.append(x)
            side[way] = got
        for way, me in ((1, "phe-tang"), (-1, "phe-giam")):
            say, back = [f"{NAMES[n]}: {re.sub(r'^Tin (tốt|xấu): ', '', x)}" for n, x, _ in side[way]] or ["Không ghế nào đưa ra bằng chứng đủ rõ cho bên này."], []
            if side[-way]:
                n = side[-way][0][0]
                k, word = g["seats"][n]["cal"], NAMES[n].lower()
                if k and k["at"] == (0 if way > 0 else 2):
                    back.append(f"Bên kia dựa nhiều nhất vào {word}. Trong quá khứ, lúc ghế này {'xấu' if way > 0 else 'đẹp'} như vậy, VN-Index {SPAN} phiên sau tăng {U(k['up'])} số lần, bình thường là {U(g['base'])}. " +
                                ("Khác biệt đó quá nhỏ để đặt cược." if abs(k["up"] - g["base"]) < 0.06 else "Có khác biệt thật, nhưng còn rất xa mức chắc chắn." if (k["up"] - g["base"]) * way < 0 else "Kết quả thật lại ngược với điều họ nói."))
                elif k:
                    back.append(f"Bên kia dựa nhiều nhất vào {word}, nhưng tính cả ghế này thì số liệu chưa nghiêng hẳn về bên nào.")
                else:
                    back.append(f"Bên kia dựa nhiều nhất vào {word}, mà loại số liệu này chưa đủ lịch sử để biết nó báo trước được gì.")
                back.append(f"Điều họ nói đúng: {re.sub(r'^Tin (tốt|xấu): ', '', side[-way][0][1])}")
            else:
                back.append("Bên kia không có bằng chứng nào đủ rõ.")
            out[me] = {"say": say, "back": back}
        return out

    def close(self, g):
        """Chủ tọa chốt bằng quy tắc đã kiểm chứng: dưới MA200 hoặc cả phòng nghiêng xấu rõ thì đi nửa quy mô."""
        half = not g["above"] or g["lean"] < self.k["bad"]
        best, worst = (max(g["seats"], key=lambda n: g["seats"][n]["lean"]), min(g["seats"], key=lambda n: g["seats"][n]["lean"]))
        r, gap = self.k["rule"], g["price"] / g["ma200"] - 1
        why = [f"VN-Index đang {'trên' if g['above'] else 'dưới'} MA200 {fmt.pct(abs(gap))}. Từ {r['from']}, ai giảm một nửa cổ phiếu mỗi khi chỉ số dưới đường này thì lãi {fmt.pct(r['half']['year'])} mỗi năm và lúc tệ nhất mất {U(-r['half']['drop'])}, còn giữ đủ suốt thì {fmt.pct(r['full']['year'])} và mất {U(-r['full']['drop'])}.",
               f"Gộp cả phòng: những lúc nghiêng như hôm nay, {SPAN} phiên sau VN-Index tăng {U(g['past']['up'])} số lần, trung bình {P(g['past']['mean'])}.",
               " ".join([f"Ghế lạc quan nhất là {NAMES[best].lower()}." if g["seats"][best]["lean"] > 0.1 else "Không ghế nào lạc quan rõ.", f"Ghế lo nhất là {NAMES[worst].lower()}." if g["seats"][worst]["lean"] < -0.1 else "Không ghế nào lo rõ."])]
        do = (["Mã mới chỉ mua nửa khối lượng phần mềm tính ra.", "Giữ phần tiền còn lại, chờ chỉ số đóng cửa lại trên MA200."] if half else ["Mua theo khối lượng phần mềm tính ra, không vượt giới hạn rủi ro đã đặt.", "Ưu tiên mã đứng đầu bảng học máy và có điểm quy tắc tốt."]) + \
            (["Biến động đang cao, đặt dừng lỗ ngay khi mua."] if g["vol"] > 0.7 else [])
        wrong = [f"VN-Index đóng cửa {'dưới' if g['above'] else 'trên'} MA200, lúc này ở {fmt.num(g['ma200'])} điểm."] + ([f"{NAMES[worst]} xấu thêm và kéo cả phòng nghiêng hẳn về phía giảm."] if not half else ["Số mã nằm trên MA50 tăng nhanh và khối ngoại quay lại mua ròng nhiều phiên liền."])
        brief = ("Mỗi lệnh mới chỉ nên bằng nửa khối lượng phần mềm tính ra. " if half else "Mỗi lệnh mới có thể theo đúng khối lượng phần mềm tính ra. ") + (f"Khả năng VN-Index cao hơn sau {SPAN} phiên khoảng {U(g['p'])}, mức bình thường là {U(g['base'])}, tức là chưa có dấu hiệu rõ về chiều." if abs(g["p"] - g["base"]) < 0.03 else
                                                            f"Khả năng VN-Index cao hơn sau {SPAN} phiên khoảng {U(g['p'])}, {'cao' if g['p'] > g['base'] else 'thấp'} hơn mức bình thường {U(g['base'])}.")
        return {"call": "half" if half else "full", "p": g["p"], "brief": brief, "why": why, "wrong": wrong, "do": do}

    def plain(self, g):
        return {"mode": "so", "models": {}, "names": {k: v for k, v in NAMES.items() if k in g["seats"] or k in ("phe-tang", "phe-giam", "truong-nhom")},
                "bots": {n: {"stance": "good" if s["lean"] > 0.15 else "bad" if s["lean"] < -0.15 else "flat", "lean": s["lean"], "p": s["p"], "points": s["say"], "cal": s["cal"], "twins": s.get("twins"), "odd": []} for n, s in g["seats"].items()},
                "talk": self.argue(g), "final": {**self.close(g), "odd": []}}

    # ----- cuộc họp có AI -----

    def roster(self):
        """Mọi AI mà người trả tiền cho phòng họp đã kết nối. Nhiều hãng thì mỗi ghế một hãng, vì cùng một hãng thường sai giống nhau."""
        conf = self.ai.conf
        main, conn = conf.load(), conf.db.get("ai.conn") or {}
        rest = [{**c, "key": conf.key(p, c["base"])} for p, c in conn.items() if main and p != main["provider"] and p in conf.providers]
        ready = [c for c in rest if c["key"] or c["provider"] in ("ollama", "other")]
        return ([main] if main else []) + ready

    def meet(self, emit, stop):
        """Họp bằng AI: từng ghế nói riêng, hai phe mở lời rồi phản bác, chủ tọa chốt."""
        from .bots import pick, rules, sections, tidy
        crew = self.roster()
        if not crew:
            raise llm.LLMError("Chưa kết nối AI. Mở trang Bot AI để chọn dịch vụ.", "key")
        emit({"k": "step", "t": "Đang gom số liệu cho từng ghế"})
        g = self.read()
        if not g:
            raise llm.LLMError("Chưa đủ số liệu thị trường. Đợi bot học máy chấm xong rồi họp lại.")
        out, base, truth = self.plain(g), U(g["base"]), "\n".join(x for s in g["seats"].values() for x in s["say"])
        seats = list(g["seats"])
        cfg = {n: crew[i % len(crew)] for i, n in enumerate(seats)}
        cfg.update({"phe-tang": crew[0], "phe-giam": crew[1 % len(crew)], "truong-nhom": crew[0]})
        out.update(mode="ai", models={})      # ghế nào nói xong mới ghi mô hình đã trả lời
        emit({"k": "facts", "names": out["names"], "models": {n: c["model"] for n, c in cfg.items()}, "day": g["day"]})
        guard, failed, texts = rules("vn").replace("Giá cổ phiếu ghi theo nghìn đồng, ví dụ 47,10 là 47.100 đồng.", "VN-Index tính bằng điểm."), [], {}

        def ask(bot, system, user, effort="medium"):
            emit({"k": "start", "bot": bot})
            text, model = self.ai._ask(cfg[bot], f"{system}\n\n{guard}", user, stop, lambda t: emit({"k": "text", "bot": bot, "t": t}), lambda s: emit({"k": "wait", "bot": bot, "s": round(s)}), effort)
            texts[bot], had = tidy(text), out["models"].get(bot)
            out["models"][bot] = model if had in (None, model) else f"{had}, {model}"      # hai phe nói hai lượt, lượt sau có khi bằng mô hình khác
            return texts[bot]

        def seat(n):
            past, data = g["seats"][n]["cal"], "\n".join(g["seats"][n]["say"])
            if past:
                data += f"\nQuá khứ lúc số liệu của ghế này nghiêng như hiện nay: VN-Index {SPAN} phiên sau tăng {U(past['up'])} số lần, trung bình {P(past['mean'])}."
            try:
                t = ask(n, f"{ROLE[n]}\n{SAY.format(span=SPAN, base=base)}", "DỮ LIỆU:\n" + (f"<tin>\n{data}\n</tin>" if n == "tin-tuc" else data))
            except llm.LLMError as e:
                if e.kind in ("key", "quota", "model") and len(crew) == 1:
                    raise
                failed.append(e)
                emit({"k": "fail", "bot": n, "t": str(e)})
                return
            body = plainly(t)
            p, way = percent(t), pick(t, "CHIỀU", WAYS, r"[^\n]{0,20}?")
            lean = clip((p - g["base"]) / 0.2) if p is not None else {"good": 0.5, "bad": -0.5}.get(way, 0.0)
            r = {**out["bots"][n], "stance": way or "flat", "lean": round(lean, 2), "said": p, "points": points(body, 4), "odd": facts.odd_numbers(body, data + "\n" + base)}
            out["bots"][n] = r
            emit({"k": "bot", "bot": n, **r})

        many = 1 if any(c["provider"] in ("ollama", "other") for c in crew[:1]) else 4
        with ThreadPoolExecutor(many) as pool:
            jobs = [pool.submit(seat, n) for n in seats]
            try:
                for j in jobs:
                    j.result()
            except BaseException:
                stop.set()
                raise
        spoke = [n for n in seats if n in texts]
        if len(spoke) < 3:
            raise failed[0] if failed else llm.LLMError("Không đủ ghế phát biểu để cuộc họp có ý nghĩa.")
        # chỉ chuyền lý lẽ, không chuyền xác suất, để không ghế nào kéo cả phòng theo một con số
        said = "\n\n".join(f"GHẾ {NAMES[n].upper()}:\n" + "\n".join("- " + x for x in out["bots"][n]["points"]) for n in spoke)
        sides = {"phe-tang": ("phe tăng", "tăng"), "phe-giam": ("phe giảm", "giảm")}

        def round_(make):
            with ThreadPoolExecutor(min(many, 2)) as pool:
                return dict(zip(sides, pool.map(make, sides)))
        emit({"k": "step", "t": "Hai phe mở lời"})
        proof, sign = [x for s in g["seats"].values() for x in s["proof"]], {"phe-tang": 1, "phe-giam": -1}

        def own(b):
            """Bằng chứng nghiêng về phe b, mạnh trước. Đưa lên đầu để model nhỏ cũng không lấy nhầm bằng chứng của bên kia."""
            got = [f"- {NAMES[n]}: {x}" for n, x, w in sorted(proof, key=lambda x: -x[2] * sign[b]) if w * sign[b] >= 0.15][:5]
            return "\n".join(got) or "Không ghế nào có bằng chứng rõ cho bên bạn. Hãy nói thẳng điều đó."
        first = round_(lambda b: ask(b, OPEN.format(side=sides[b][0], way=sides[b][1], span=SPAN), f"BẰNG CHỨNG NGHIÊNG VỀ BÊN BẠN, MẠNH TRƯỚC:\n{own(b)}\n\nCÁC GHẾ ĐÃ NÓI:\n{said}"))
        emit({"k": "step", "t": "Hai phe phản bác"})
        other = {"phe-tang": "phe-giam", "phe-giam": "phe-tang"}
        second = round_(lambda b: ask(b, BACK.format(side=sides[b][0]), f"{said}\n\nBẠN ĐÃ NÓI:\n{first[b]}\n\nBÊN KIA VỪA NÓI:\n{first[other[b]]}"))
        out["talk"] = {b: {"say": points(first[b]), "back": points(second[b]), "odd": facts.odd_numbers(first[b] + "\n" + second[b], truth + "\n" + said)} for b in sides}
        emit({"k": "talk", "talk": out["talk"]})
        emit({"k": "step", "t": "Chủ tọa đang chốt"})
        f = out["final"]
        ground = "\n".join([f"VN-Index {fmt.num(g['price'], 0)} điểm, MA200 ở {fmt.num(g['ma200'], 0)} điểm.", *f["why"], f"Phần mềm tính xác suất tăng là {U(f['p'])} và đề nghị: {CALLS[f['call']].lower()}."])
        talk = "\n\n".join(f"{sides[b][0].upper()}:\n{first[b]}\nPHẢN BÁC:\n{second[b]}" for b in sides)
        text = ask("truong-nhom", CHAIR.format(base=base), f"SỐ LIỆU ĐÃ KIỂM CHỨNG:\n{ground}\n\n{said}\n\nTRANH LUẬN\n{talk}", "high")
        parts = sections(text, ["KẾT LUẬN", "XÁC SUẤT TĂNG", "TÓM TẮT", "VÌ SAO", "SAI KHI", "VIỆC NÊN LÀM"])
        lines = lambda k: points(parts.get(k, ""))
        out["rule"], told = {"call": f["call"], "p": f["p"]}, percent(text)      # ý của phần mềm giữ riêng để sau này so với AI
        out["final"] = {"call": pick(text, "KẾT LUẬN", {"ĐỦ QUY MÔ": "full", "NỬA QUY MÔ": "half"}, r"[^\n]{0,20}?") or f["call"], "said": told, "p": round(g["base"] + TRUST * (told - g["base"]), 3) if told is not None else f["p"], "brief": calm(parts.get("TÓM TẮT", "").replace("\n", " ").strip()) or f["brief"],
                        "why": lines("VÌ SAO") or f["why"], "wrong": lines("SAI KHI") or f["wrong"], "do": lines("VIỆC NÊN LÀM") or f["do"], "odd": facts.odd_numbers(plainly(text), truth + "\n" + ground + "\n" + said + "\n" + talk)}
        emit({"k": "done", **self._keep(g, out)})

    # ----- ghi lại và chấm điểm -----

    def _keep(self, g, out):
        ix = self.mk.index("vn")
        end = ix["d"].index(g["day"])
        out.update(day=g["day"], px=g["price"], ma200=round(g["ma200"], 2), lean=g["lean"], past=g["past"], base=g["base"], fan=self.band(np.array(ix["c"][:end + 1], float)))
        at = now_vn().isoformat(timespec="minutes")
        with self.lock:
            if out["mode"] == "so":      # mỗi phiên chỉ giữ một lần họp bằng số liệu
                self.db.run("DELETE FROM forum WHERE day=? AND mode='so'", g["day"])
            self.db.run("INSERT INTO forum(day,at,mode,px,p,body) VALUES(?,?,?,?,?,?)", g["day"], at, out["mode"], g["price"], out["final"]["p"], json.dumps(out, ensure_ascii=False))
        return {**out, "at": at}

    def quick(self, force=False):
        """Họp bằng số liệu cho phiên gần nhất. Đã họp rồi thì trả lại bản cũ."""
        ix = self.mk.index("vn")
        if not ix["d"]:
            return None
        day = ix["d"][last_closed("vn", "1d", ix)]
        r = self.db.all("SELECT * FROM forum WHERE day=? AND mode='so'", day)
        if r and not force:
            return {**json.loads(r[0]["body"]), "at": r[0]["at"]}
        g = self.read()
        return self._keep(g, self.plain(g)) if g else None

    def on(self):
        """Bản web cho quản trị viên tắt phòng họp. Trên máy cá nhân luôn mở."""
        return (self.db.get("forum.conf") or {}).get("on", True)

    def auto(self):
        """Mỗi chiều, khi bảng học máy của phiên vừa đóng đã xong thì tự họp một lần bằng số liệu. Trả về cuộc họp nếu là lần mới."""
        if not self.on():
            return None
        ix = self.mk.index("vn")
        day = ix["d"][last_closed("vn", "1d", ix)] if ix["d"] else None
        if not day or not self.k or self.db.all("SELECT 1 FROM forum WHERE day=? AND mode='so'", day) or self.ai.ml.kept().get("day") != day:
            return None
        return self.quick()

    def page(self):
        """Lần họp gần nhất (AI đứng trước nếu cùng phiên), các lần trước, và bảng điểm."""
        now = self.quick() if self.on() else None
        rows = self.db.all("SELECT id, day, at, mode, px, p, body FROM forum ORDER BY day DESC, mode='ai' DESC, id DESC LIMIT 60")
        last = {**json.loads(rows[0]["body"]), "at": rows[0]["at"]} if rows else now
        if last:
            ix = self.mk.index("vn")
            i = ix["d"].index(last["day"]) if last["day"] in ix["d"] else -1
            last["path"] = [round(x, 2) for x in ix["c"][max(0, i - 60):i + 1]] if i > 0 else []
        t = self.ai.ml.table()
        return {"last": last, "ready": bool(self.k), "busy": bool(t.get("busy")), "step": t.get("step"), "error": t.get("error"), "span": SPAN, "names": NAMES, "index": INDEX_NAME["vn"], "tested": self.k and {n: s["skill"] for n, s in self.k["seats"].items()},
                "crew": [c["model"] for c in self.roster()], "score": self.score(), "log": self.trail(rows)}

    def _after(self, h=SPAN):
        ix = self.mk.index("vn")
        end, at = last_closed("vn", "1d", ix) if ix["d"] else -1, {d: i for i, d in enumerate(ix["d"])}
        return lambda day: (ix["c"][at[day] + h] / ix["c"][at[day]] - 1) if day in at and at[day] + h <= end else None

    def trail(self, rows):
        """Các lần họp trước và điều đã xảy ra từ đó."""
        ix = self.mk.index("vn")
        end, at = last_closed("vn", "1d", ix) if ix["d"] else -1, {d: i for i, d in enumerate(ix["d"])}
        out = []
        for r in rows[:40]:
            i = at.get(r["day"])
            b, n = json.loads(r["body"]), min(end - i, SPAN) if i is not None else 0
            fan = b.get("fan")
            k = fan["h"].index(SPAN) if fan else None
            out.append({"day": r["day"], "at": r["at"], "mode": r["mode"], "call": b["final"]["call"], "p": b["final"]["p"], "px": r["px"], "low": fan and fan["q"][k][1], "high": fan and fan["q"][k][5], "gone": n,
                        "since": round(ix["c"][i + n] / ix["c"][i] - 1, 4) if n > 0 else None, "path": [round(x, 2) for x in ix["c"][i:i + n + 1]] if n > 0 else []})
        return out

    def score(self):
        """Điểm Brier của từng ghế, của phần mềm và của AI, so với người chỉ nói mức nền. Càng thấp càng tốt."""
        after, got, k = self._after(), {}, self.k
        if not k:
            return None
        add = lambda who, p, y: got.setdefault(who, []).append((p, y))
        for r in self.db.all("SELECT day, mode, body FROM forum ORDER BY id"):
            x = after(r["day"])
            if x is None:
                continue
            b, y = json.loads(r["body"]), float(x > 0)
            for n, s in b["bots"].items():
                if s.get("said") is not None:
                    add(n + ".ai", s["said"], y)
                elif r["mode"] == "so":
                    add(n, s["p"], y)
            add("chu-toa.ai" if r["mode"] == "ai" else "chu-toa", b["final"]["p"], y)
        base = k["base"]
        return {who: {"n": len(v), "up": round(sum(y for _, y in v) / len(v), 3), "brier": round(sum((p - y) ** 2 for p, y in v) / len(v), 4), "base": round(sum((base - y) ** 2 for _, y in v) / len(v), 4)} for who, v in got.items()}

    def lines(self):
        """Vài dòng cho bản tin, trợ lý và bot khác đọc."""
        r = self.db.all("SELECT * FROM forum ORDER BY day DESC, mode='ai' DESC, id DESC LIMIT 1")
        if not r:
            return []
        b = json.loads(r[0]["body"])
        f, band = b["final"], b["fan"]
        return [f"Phòng họp thị trường ngày {fmt.day(r[0]['day'])}: {CALLS[f['call']].lower()}. {f['brief']}", f"Khoảng 8 trên 10 của VN-Index sau {SPAN} phiên: {fmt.num(band['low'])} đến {fmt.num(band['high'])} điểm."]
