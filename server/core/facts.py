"""Gom số liệu thật thành các đoạn chữ ngắn cho bot đọc. Mọi con số đều do phần mềm tính, bot chỉ nhận xét."""
from __future__ import annotations

import re
import unicodedata
from math import sqrt

from . import coach, fmt, signals
from .info import RATIOS
from .market import COINS, INDEX, INDEX_NAME

# nhóm cổ phiếu lớn và giao dịch nhiều, dùng khi quét rộng ngoài danh sách theo dõi
WIDE = ("ACB BCM BID CTG DGC FPT GAS GVR HDB HPG LPB MBB MSN MWG PLX SAB SHB SSB SSI STB TCB TPB VCB VHM VIB VIC VJC VNM VPB VPL VRE "
        "VND VCI HCM VIX SHS MBS DXG KDH NLG PDR DIG KBC IDC SZC GMD HAH PVD PVS BSR POW NT2 REE PC1 GEX VGC HSG NKG DCM DPM VHC ANV "
        "DGW FRT PNJ CTR CMG VTP BVH EIB MSB OCB BAF DBC HAG SBT TCH CII HHV CTD VCG").split()


def day(d):
    return f"{d[8:10]}/{d[5:7]}/{d[:4]}"


def big(x):
    """Số tiền lớn theo tỷ đồng."""
    a = abs(x)
    return f"{fmt.num(x / 1e9, 0 if a >= 1e11 else 1)} tỷ đồng" if a >= 1e8 else f"{fmt.num(x / 1e6, 1)} triệu đồng"


def sp(x, d=1):
    return fmt.signed(x * 100, d) + "%"


def moves(c, spans):
    return {n: c[-1] / c[-1 - n] - 1 for n in spans if len(c) > n}


def levels(b, px, look=140, k=4):
    """Đỉnh và đáy gần đây, dùng làm vùng cản và vùng đỡ."""
    h, l = b["h"][-look:], b["l"][-look:]
    hi = [h[i] for i in range(k, len(h) - k) if h[i] == max(h[i - k:i + k + 1])]
    lo = [l[i] for i in range(k, len(l) - k) if l[i] == min(l[i - k:i + k + 1])]

    def near(xs, side):
        out = []
        for x in sorted(xs, key=lambda x: abs(x - px)):
            if side * (x - px) > px * 0.004 and all(abs(x / y - 1) > 0.015 for y in out):
                out.append(x)
        return out[:2]
    return near(hi + lo, -1), near(hi + lo, 1)


def market_lines(sv, market):
    ix, q, name = sv.mk.index(market), sv.mk.index_quote(market), INDEX_NAME[market]
    if not ix["c"]:
        return ["Chưa lấy được dữ liệu thị trường chung."]
    c, reg = ix["c"], signals.regime(ix).get(ix["d"][-1])
    px = q["price"] if q else c[-1]
    out = [f"{name} {fmt.num(px, 2)}" + (f", thay đổi {sp(px / q['ref'] - 1, 2)} so với phiên trước." if q and q.get("ref") else ".")]
    mv = moves(c, (20, 60, 250))
    if mv:
        out.append(f"{name} " + ", ".join(f"{n} phiên {sp(v)}" for n, v in mv.items()) + ".")
    if reg:
        out.append(f"{name} {'trên' if reg[0] else 'dưới'} MA50, {'trên' if reg[1] else 'dưới'} MA200.")
    return out


def tech_lines(sv, a, market):
    P, b, ind, px = (lambda x: fmt.price(market, x)), a["bars"], a["ind"], a["price"]
    c, q, name = b["c"], a["quote"], INDEX_NAME[market]
    last = lambda k: next((x for x in reversed(ind[k]) if x is not None), None)
    gap = lambda x: f"giá {'cao' if px >= x else 'thấp'} hơn {fmt.pct(abs(px / x - 1))}" if abs(px / x - 1) >= 0.0005 else "giá đúng mức này"
    out = [f"Giá hiện tại {P(px)}" + (f", phiên trước {P(q['ref'])}, thay đổi {sp(px / q['ref'] - 1, 2)}." if q.get("ref") else ".")]
    mv, ix = moves(c, (5, 20, 60, 250)), sv.mk.index(market)["c"]
    if mv:
        im = moves(ix, mv) if ix and a["symbol"] != INDEX[market] else {}
        out.append("Thay đổi: " + ", ".join(f"{n} phiên {sp(v)}" + (f" ({name} {sp(im[n])})" if n in im else "") for n, v in mv.items()) + ".")
    mas = [(n, last(f"ma{n}")) for n in (20, 50, 200)]
    if any(v for _, v in mas):
        out.append("Trung bình giá: " + "; ".join(f"MA{n} {P(v)}, {gap(v)}" for n, v in mas if v) + ".")
    if last("rsi") is not None and last("macdh") is not None:
        out.append(f"RSI 14 phiên {fmt.num(last('rsi'))}. MACD {'trên' if last('macdh') > 0 else 'dưới'} đường tín hiệu.")
    if a["atr"]:
        out.append(f"Mức dao động trung bình mỗi phiên (ATR) {P(a['atr'])}, bằng {fmt.pct(a['atr'] / px)} giá.")
    if a["avg_vol"]:
        out.append(f"Khối lượng phiên gần nhất bằng {fmt.num(b['v'][-1] / a['avg_vol'], 1)} lần trung bình 20 phiên.")
    lv = a["levels"]
    out.append(f"Trong {lv['span']} phiên qua: cao nhất {P(lv['hi'])}, {gap(lv['hi'])}; thấp nhất {P(lv['lo'])}, {gap(lv['lo'])}.")
    lo, hi = levels(b, px)
    if lo:
        out.append("Vùng đỡ gần nhất: " + "; ".join(P(x) for x in lo) + ".")
    if hi:
        out.append("Vùng cản gần nhất: " + "; ".join(P(x) for x in hi) + ".")
    s = a["signal"]
    if s:
        out.append(f"Quy tắc của phần mềm chấm {fmt.signed(s['score'])} điểm trên thang −100 đến 100, kết luận: {s['label']}.")
        out += [f"{p['name']}: {p['text']}" for p in s["parts"] if p["name"] in ("Dòng tiền", "Xu hướng dài hạn", "Xu hướng trung hạn")]
    return out


def test_line(a):
    t = a["test"]
    if not t or not t["n"]:
        return "Chưa đủ lịch sử giá để kiểm chứng quy tắc trên mã này."
    return (f"Quy tắc này từng chạy trên {a['symbol']}: {t['n']} lệnh trong {fmt.num(t['years'], 1)} năm, thắng {fmt.pct(t['win'], 0)}, lãi {sp(t['rule']['cagr'])} mỗi năm, "
            f"sụt sâu nhất {fmt.pct(t['rule']['dd'], 0)}. Mua rồi giữ: lãi {sp(t['hold']['cagr'])} mỗi năm, sụt sâu nhất {fmt.pct(t['hold']['dd'], 0)}.")


def business_lines(info, symbol):
    r = info.ratios(symbol)
    out, when = [], []
    for k, (name, kind) in RATIOS.items():
        if k not in r:
            continue
        v, d = r[k]
        text = f"{fmt.num(v, 2)} lần" if kind == "x" else big(v) if kind == "d" else fmt.num(v) if kind == "n" else sp(v) if k.endswith("GRYOY") else fmt.pct(v)
        out.append(f"{name}: {text}.")
        if kind == "%" and k != "DIVIDEND_YIELD" and k != "FOREIGN_OWNERSHIP":
            when.append(d)
    if when:
        out.append(f"Số liệu kinh doanh tính tới {day(max(when))}.")
    return out


def crypto_lines(sv, info, a):
    """Crypto không có báo cáo tài chính, thay bằng tâm lý chung và mức phụ thuộc vào Bitcoin."""
    out, m = [], info.mood()
    if m:
        out.append(f"Chỉ số sợ hãi và tham lam của thị trường crypto: {m['value']} trên 100, {m['label']}. Khoảng một tuần trước: {m['week']}.")
    b, x = a["bars"], sv.mk.index("crypto")
    if a["symbol"] != INDEX["crypto"] and x["c"]:
        mine, btc = dict(zip(b["d"], b["c"])), dict(zip(x["d"], x["c"]))
        ds = [d for d in b["d"][-91:] if d in btc]
        ra, rb = ([s[q] / s[p] - 1 for p, q in zip(ds, ds[1:])] for s in (mine, btc))
        if len(ra) > 30:
            ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
            cov, va, vb = sum((p - ma) * (q - mb) for p, q in zip(ra, rb)), sum((p - ma) ** 2 for p in ra), sum((q - mb) ** 2 for q in rb)
            if va and vb:
                out.append(f"So với Bitcoin trong {len(ra)} phiên: hệ số tương quan {fmt.num(cov / sqrt(va * vb), 2)}; Bitcoin đổi 1% thì mã này thường đổi {fmt.num(cov / vb, 1)}%.")
    return out


def event_lines(info, symbol):
    """Quyền cổ đông sắp tới của một mã, để bot tin tức biết ngày nào giá sẽ bị điều chỉnh."""
    from .daily import said
    from .market import now_vn
    today = now_vn().date().isoformat()
    return [f"Lịch: ngày {day(e['day'])}, {said(e)}" for e in info.events() if e["s"] == symbol and e["day"] >= today][:4]


def news_lines(items):
    return [f"[{i}] {day(x['at'])}, {x['source']}: {x['title']}." + (f" {x['text']}" if x["text"] else "") for i, x in enumerate(items, 1) if x["at"]]


def sized(sv, st, a):
    """Khối lượng theo giới hạn rủi ro người dùng đặt."""
    p, s = a["plan"], st["summary"]
    held = next((r["value"] for r in st["positions"] if r["symbol"] == a["symbol"]), 0.0)
    return coach.size(st["market"], p["entry"], p["stop"], st["conf"]["risk"], s["equity"], s["free"], held, st["conf"]) if p else None


def risk_lines(sv, st, a, market):
    P, M, b, px = (lambda x: fmt.price(market, x)), (lambda x: fmt.money(market, x)), a["bars"], a["price"]
    c = b["c"][-251:]
    ch, out = sorted(y / x - 1 for x, y in zip(c, c[1:])), []
    if len(ch) > 60:
        peak = dd = 0.0
        for x in c:
            peak = max(peak, x)
            dd = min(dd, x / peak - 1)
        out.append(f"Trong {len(ch)} phiên qua: phiên giảm mạnh nhất {sp(ch[0])}, cứ 20 phiên có một phiên giảm quá {fmt.pct(-ch[len(ch) // 20])}, có lúc rơi {fmt.pct(-dd)} từ đỉnh.")
    if a["avg_vol"] and market == "vn":
        out.append(f"Thanh khoản trung bình 20 phiên: {big(a['avg_vol'] * px * 1000)} mỗi phiên.")
    p, conf, s = a["plan"], st["conf"], st["summary"]
    if p:
        out.append(f"KẾ HOẠCH theo quy tắc: vào {P(p['entry'])}, dừng lỗ {P(p['stop'])} (thấp hơn {fmt.pct(1 - p['stop'] / p['entry'])}), mục tiêu {P(p['target'])}.")
        z = sized(sv, st, a)
        if s["equity"] > 0 and z:
            out.append(f"Theo giới hạn của người dùng, mua tối đa {fmt.qty(z['qty'])}{' cổ phiếu' if market == 'vn' else ''}, cần {M(z['pay'])}, nếu chạm dừng lỗ thì mất {M(z['lose'])}." if z["qty"]
                       else "Theo giới hạn của người dùng, hiện không mua thêm được.")
        elif s["equity"] <= 0:
            out.append("Người dùng chưa ghi vốn nên chưa tính được khối lượng.")
    if a["limit"] and market == "vn":
        out.append(f"Cổ phiếu mua xong phải chờ T+2 mới bán được, trong lúc đó hai phiên sàn liên tiếp là mất {fmt.pct(1 - (1 - a['limit']) ** 2)}.")
    if a["signal"] and a["signal"]["far"] > signals.FAR_ATR:
        out.append(f"Giá đang cao hơn MA20 {fmt.num(a['signal']['far'], 1)} lần mức dao động một phiên, dễ là mua đuổi.")
    out.append(f"Giới hạn người dùng đặt: mỗi lệnh mất tối đa {fmt.num(conf['risk'], 1)}% tài sản, mỗi mã tối đa {fmt.num(conf['max_weight'])}% tài sản, tổng rủi ro đang mở tối đa {fmt.num(conf['max_risk'])}%.")
    if s["equity"] > 0:
        out.append(f"Danh mục hiện có {len(st['positions'])} mã, tiền mặt {fmt.pct(s['cash'] / s['equity'], 0)} tài sản, tổng rủi ro đang mở {fmt.pct(s['at_risk'] / s['equity'])} tài sản" +
                   (f", {s['no_stop']} mã chưa đặt dừng lỗ." if s["no_stop"] else "."))
    out.append(test_line(a))
    return out


def held_line(st, symbol, market):
    r = next((r for r in st["positions"] if r["symbol"] == symbol), None)
    if not r:
        return None
    P = lambda x: fmt.price(market, x)
    return (f"Người dùng đang giữ {fmt.qty(r['qty'])} {symbol}, giá vốn {P(r['avg'])}, {'lãi' if r['pnl'] >= 0 else 'lỗ'} {fmt.pct(abs(r['ret']))}, chiếm {fmt.pct(r['weight'], 0)} tài sản, "
            + (f"dừng lỗ {P(r['stop'])}." if r["stop"] else "chưa đặt dừng lỗ.") + (f" Mức kéo dừng lỗ theo quy tắc: {P(r['trail'])}." if r["trail"] else ""))


def book_lines(st, market):
    """Danh mục đang giữ, viết gọn."""
    M, s = (lambda x: fmt.money(market, x)), st["summary"]
    if not st["count"]:
        return ["Người dùng chưa ghi giao dịch nào vào sổ."]
    gain = s["equity"] - s["invested"]
    out = [f"Tổng tài sản {M(s['equity'])}, tiền mặt {M(s['cash'])}. {'Lãi' if gain >= 0 else 'Lỗ'} {M(abs(gain))} so với vốn đã nạp {M(s['invested'])}. Đã chốt {'lãi' if s['realized'] >= 0 else 'lỗ'} {M(abs(s['realized']))}."]
    if s["equity"] > 0:
        out.append(f"Nếu mọi dừng lỗ cùng chạm thì mất {M(s['at_risk'])}, bằng {fmt.pct(s['at_risk'] / s['equity'])} tài sản." + (f" Có {s['no_stop']} mã chưa đặt dừng lỗ." if s["no_stop"] else ""))
    out += [held_line(st, r["symbol"], market).replace("Người dùng đang giữ", "Đang giữ") + (f" Tín hiệu: {r['label']}, {fmt.signed(r['score'])} điểm." if r["label"] else "") for r in st["positions"]]
    if not st["positions"]:
        out.append("Hiện không giữ mã nào.")
    return out


def todo_lines(st):
    return [f"{t['symbol'] + ': ' if t['symbol'] else ''}{t['text']}" for t in st["todo"]]


def habit_lines(rv, market):
    s = rv["stats"]
    if not s["n"]:
        return ["Chưa có vị thế nào đã đóng để đánh giá."]
    M = lambda x: fmt.money(market, x)
    out = [f"{s['n']} vị thế đã đóng, thắng {fmt.pct(s['win_rate'], 0)}" + (f", cần {fmt.pct(s['breakeven'], 0)} để hòa vốn" if s["breakeven"] is not None else "") +
           f". Lệnh lãi trung bình {M(s['avg_win'])}, lệnh lỗ trung bình {M(s['avg_loss'])}. Tổng {'lãi' if s['total'] >= 0 else 'lỗ'} {M(abs(s['total']))}. Phí và thuế {M(s['fees'])}."]
    return out + [f"{h['title']}: {h['text']}" for h in rv["habits"]]


def scan_lines(rows, market, top=25):
    out = []
    for r in sorted((r for r in rows if r["score"] is not None), key=lambda r: -r["score"])[:top]:
        out.append(f"{r['symbol']}{' (đang giữ)' if r['held'] else ''}: giá {fmt.price(market, r['price'])}, {fmt.signed(r['score'])} điểm, {r['label']}, RSI {fmt.num(r['rsi'])}, {sp(r['from50'])} so với MA50.")
    return out


# ---------- tìm mã trong câu hỏi ----------

NAMES = {v.lower(): k for k, v in COINS.items() if v.lower() not in ("near", "bnb", "xrp", "sui", "optimism")}
PLAIN = {"btc", "eth", "bnb", "sol", "xrp", "doge", "ada", "ltc", "avax", "trx"}


def mentioned(sv, market, text, known):
    """Các mã được nhắc trong câu. Chữ thường chỉ nhận mã quen, vì nhiều mã trùng với từ tiếng Việt không dấu."""
    text = unicodedata.normalize("NFC", text)
    shout, out = text.upper() == text and len(text) > 12, []
    if market == "crypto":
        have = {k + "USDT" for k in COINS} | set(known)
        for w in re.findall(r"[A-Za-z0-9]{2,12}", text):
            s = NAMES.get(w.lower()) or (w.upper() if w.lower() in PLAIN or (w.isupper() and not shout) else None)
            s = s and (s if s.endswith("USDT") else s + "USDT")
            if s in have and s not in out:
                out.append(s)
        return out
    listed, easy = {r["s"] for r in sv.mk.symbols("vn")} | set(known), set(known) | set(WIDE)
    for w in re.findall(r"(?<![\w])[A-Za-z][A-Za-z0-9]{2,7}(?![\w])", text):
        s = w.upper()
        if s not in out and s in (listed if w.isupper() and not shout else easy):
            out.append(s)
    return out


# ---------- soát số trong câu trả lời ----------

NUMBER = re.compile(r"(?<![\w.,])[−+\-–]?\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?(?![\w])|(?<![\w.,])[−+\-–]?\d+(?:[.,]\d+)?")
COMMON = {0.0, 30.0, 50.0, 70.0, 100.0}


def readings(token):
    """Các cách hiểu một con số: 47.100 có thể là 47,1 hoặc bốn mươi bảy nghìn một trăm."""
    t = re.sub(r"[−+\-–]", "", token)
    out = set()
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", t):
        out.add((float(t.replace(".", "").replace(",", ".")), len(t.partition(",")[2])))
    if re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", t):
        out.add((float(t.replace(",", "")), len(t.partition(".")[2])))
    if re.fullmatch(r"\d+([.,]\d+)?", t):
        out.add((float(t.replace(",", ".")), len(re.split(r"[.,]", t)[1]) if re.search(r"[.,]", t) else 0))
    return out


def odd_numbers(text, facts):
    """Những con số bot viết ra mà không có trong dữ liệu và cũng không suy ra được từ hai mức giá trong dữ liệu."""
    base = {v for t in NUMBER.findall(facts) for v, _ in readings(t)} | COMMON
    prices = sorted({v for line in facts.split("\n") if re.search(r"[Gg]iá|MA\d|[Dd]ừng lỗ|cao nhất|Vùng", line) for t in NUMBER.findall(line) if "," in t for v, _ in readings(t) if v > 0})[:60]
    out = []
    for m in NUMBER.finditer(text):
        t, after = m.group(), text[m.end():m.end() + 12].lstrip()
        rs = readings(t)
        percent = after.startswith("%") or after.startswith("phần trăm")
        if not rs or any(v == int(v) and (v <= 12 or 1990 <= v <= 2100) and d == 0 and not percent for v, d in rs):
            continue

        def ok(v, d):
            tol = 0.5 * 10 ** -d + 1e-9
            for k in (1, 1e3, 1e-3, 1e6, 1e-6, 1e9, 1e-9):
                if any(abs(f - v * k) <= max(tol * k, f * 0.002) for f in base):
                    return True
            if percent:
                return any(abs(abs(a / b - 1) * 100 - v) <= max(tol, 0.11) for a in prices for b in prices if a != b)
            return any(abs(abs(a - b) - v) <= tol for a in prices for b in prices)
        if not any(ok(v, d) for v, d in rs) and t not in out:
            out.append(t)
    return out
