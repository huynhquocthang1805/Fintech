"""Chấm sắc thái tin tài chính tiếng Việt bằng luật: ghép đối tượng tốt/xấu với chiều tăng/giảm, xét phủ định, rồi gom tin theo chủ đề.

Không cần AI. Khi có AI, phần này vẫn là điểm nền để đối chiếu.
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter

# thứ tăng là tốt cho cổ phiếu
GOOD = """lợi nhuận|lãi ròng|lãi trước thuế|lãi sau thuế|doanh thu|doanh số|cổ tức|xuất khẩu|đơn hàng|gdp|tăng trưởng|thanh khoản|dòng tiền|giải ngân|đầu tư công|vốn fdi|fdi|tín dụng|sản lượng|biên lợi nhuận|
vốn hóa|dự trữ ngoại hối|kiều hối|tiêu dùng|thị phần|công suất|niềm tin|nhu cầu|giá cổ phiếu|cổ phiếu|chứng khoán|vn-index|vnindex|chỉ số|thị trường|kinh tế|sản xuất|pmi|xếp hạng tín nhiệm|du lịch|khách quốc tế|chứng khoán mỹ|phố wall|dow jones|s&p 500|nasdaq|bitcoin|room ngoại|tài sản|vốn chủ sở hữu|hiệu quả|số lượng tài khoản|quý 1|quý 2|quý 3|quý 4"""
# thứ tăng là xấu
BAD = """nợ xấu|lạm phát|cpi|lãi suất|tỷ giá|usd|đồng đô la|chi phí|giá vốn|tồn kho|nợ vay|nợ quá hạn|thất nghiệp|thua lỗ|khoản lỗ|lỗ lũy kế|lỗ|rủi ro|áp lực|thuế quan|thuế|trích lập dự phòng|dự phòng|bán ròng|giải chấp|lợi suất trái phiếu|lợi suất|nhập siêu|bội chi|căng thẳng|bất ổn|đơn kiện|số ca|phạt"""
UP = """tăng tốc|tăng vọt|tăng mạnh|tăng trưởng|tăng|vượt đỉnh|vượt|bứt phá|bứt tốc|bật tăng|lập đỉnh|phá đỉnh|đạt đỉnh|cao kỷ lục|cao nhất|kỷ lục|leo thang|đi lên|lên đỉnh|mở rộng|cải thiện|phục hồi|hồi phục|khởi sắc|nhảy vọt|gấp đôi|gấp ba|gấp \\d+|phi mã|dâng cao|nới rộng|dồi dào|bùng nổ|hút"""
DOWN = """giảm sâu|giảm mạnh|giảm|lao dốc|sụt giảm|sụt|tụt|rơi|thấp nhất|chạm đáy|thủng|mất mốc|đi xuống|thu hẹp|suy giảm|suy yếu|chững lại|hạ nhiệt|hạ|cạn kiệt|bốc hơi|đi lùi|xuống dốc|đảo chiều giảm|co lại|teo tóp|cắt giảm|sập|đổ đèo|hụt"""
# cụm từ tự nó đã mang sắc thái, kèm độ mạnh
PLUS = {"báo lãi": 1, "lãi lớn": 1.5, "lãi đậm": 1.5, "lãi kỷ lục": 2, "có lãi": 1, "trúng thầu": 1.2, "ký hợp đồng": 1, "hợp tác": .5, "nâng hạng": 1.5, "nâng dự báo": 1, "khuyến nghị mua": 1, "mua ròng": 1.2, "gom mạnh": 1, "đăng ký mua": .8, "mua vào": .5,
        "chia cổ tức": 1, "trả cổ tức": 1, "chốt quyền": .4, "cổ phiếu thưởng": .6, "được chấp thuận": .7, "được phê duyệt": .7, "cấp phép": .6, "khởi công": .6, "khánh thành": .6, "vận hành": .4, "tháo gỡ": 1, "gỡ vướng": 1, "hỗ trợ": .5, "ưu đãi": .5, "thắng kiện": 1,
        "thoát lỗ": 1.3, "hết lỗ": 1.2, "xóa lỗ lũy kế": 1.5, "vượt kế hoạch": 1.3, "hoàn thành kế hoạch": .8, "đột phá": .8, "triển vọng": .6, "lạc quan": 1, "tích cực": .8, "sắc xanh": 1, "xanh trở lại": 1, "ngược dòng": .8, "kịch trần": 1.2, "tăng trần": 1.5, "tím trần": 1.5,
        "trả hết nợ": 1, "tất toán": .6, "mua lại cổ phiếu quỹ": 1, "mua cổ phiếu quỹ": 1, "thoái vốn thành công": .7, "được vinh danh": .5, "giải thưởng": .4, "top 10": .3, "dẫn đầu": .6, "đứng đầu": .5, "bơm ròng": .6, "nới lỏng": .8, "kích cầu": .7, "thặng dư": .6, "xuất siêu": .8,
        "ngừng bán": .2, "dỡ bỏ": .6, "miễn thuế": .7, "giảm thuế": .9, "hạ lãi suất": 1.2, "giảm lãi suất": 1.2, "tái cơ cấu thành công": .8, "được xếp hạng": .3, "nhận chuyển nhượng": .2, "đặt mục tiêu lợi nhuận tăng": .6, "hồi sinh": .9, "vực dậy": .9, "an toàn": .2}
MINUS = {"báo lỗ": 1.5, "lỗ nặng": 2, "thua lỗ": 1.5, "lỗ kỷ lục": 2, "lỗ ròng": 1.3, "âm vốn": 1.8, "bán ròng": 1.2, "xả hàng": 1.2, "bán tháo": 1.8, "tháo chạy": 1.5, "đăng ký bán": .8, "bán ra": .5, "bán sạch": 1, "giải chấp": 1.5, "call margin": 1.5, "bị phạt": 1.5, "xử phạt": 1.3,
         "truy thu": 1.2, "khởi tố": 2.2, "bắt tạm giam": 2.2, "bị bắt": 2, "điều tra": 1.3, "thanh tra": .8, "vi phạm": 1.2, "sai phạm": 1.5, "lừa đảo": 1.6, "gian lận": 1.6, "thao túng": 1.6, "hủy niêm yết": 2, "đình chỉ": 1.5, "hạn chế giao dịch": 1.4, "diện cảnh báo": 1.3, "diện kiểm soát": 1.4,
         "cảnh báo": .8, "vỡ nợ": 2, "chậm trả": 1.2, "chậm nộp": 1, "chậm công bố": .9, "nợ nần": 1, "mất thanh khoản": 1.6, "phá sản": 2, "giải thể": 1, "cắt giảm nhân sự": 1, "sa thải": 1, "đóng cửa": .7, "ngừng hoạt động": 1, "đình công": 1, "khủng hoảng": 1.5, "suy thoái": 1.5, "chiến tranh": 1.2,
         "xung đột": 1, "căng thẳng": .8, "áp thuế": 1.1, "trừng phạt": 1, "kiện": .8, "tranh chấp": .8, "từ nhiệm": .6, "miễn nhiệm": .2, "bi quan": 1, "tiêu cực": .8, "sắc đỏ": 1, "đỏ lửa": 1.3, "chìm trong sắc đỏ": 1.5, "giảm sàn": 1.6, "nằm sàn": 1.6, "kịch sàn": 1.5, "mất mốc": 1.2, "thủng mốc": 1.2,
         "tắc nghẽn": .8, "vướng mắc": .7, "khó khăn": .9, "thận trọng": .4, "lo ngại": .8, "gây lo": .8, "rủi ro": .4, "ế ẩm": 1, "đìu hiu": .9, "trầm lắng": .7, "ảm đạm": 1, "chật vật": 1, "hủy kế hoạch": .8, "không hoàn thành": 1, "lỡ hẹn": .8, "tạm dừng": .7, "thắt chặt": .8, "hút ròng": .6, "nhập siêu": .6,
         "tăng lãi suất": 1.1, "nâng lãi suất": 1.1, "đứt gãy": 1, "thu hồi": .7, "cháy": .7, "sự cố": .7, "ô nhiễm": .7, "hoãn": .5, "trì hoãn": .6, "không chia cổ tức": .9, "cầm cố": .3, "ý kiến ngoại trừ": 1.2, "nghi ngờ khả năng hoạt động": 1.8}
# tin tiếng Anh về crypto và thế giới
PLUS.update({"surge": 1.2, "surges": 1.2, "soar": 1.3, "soars": 1.3, "rally": 1, "rallies": 1, "rebound": .9, "rebounds": .9, "gains": .8, "jumps": 1, "climbs": .8, "record high": 1.5, "all-time high": 1.5, "inflows": 1, "approves": 1, "approval": .9, "approved": .9, "adoption": .8,
             "bullish": 1, "breakout": .8, "upgrade": .6, "partnership": .5, "launches": .3, "recovers": .8, "rises": .8, "wins": .7})
MINUS.update({"falls": .9, "drops": .9, "plunges": 1.5, "plunge": 1.5, "crash": 1.8, "crashes": 1.8, "slumps": 1.2, "slump": 1.2, "sinks": 1, "tumbles": 1.2, "slides": .9, "hack": 1.6, "hacked": 1.6, "exploit": 1.5, "stolen": 1.4, "scam": 1.5, "fraud": 1.5, "lawsuit": 1.1, "sues": 1, "ban": 1.1,
              "bans": 1.1, "outflows": 1.1, "liquidations": 1.2, "liquidated": 1.2, "bearish": 1, "fearful": .8, "fear": .7, "sell-off": 1.3, "selloff": 1.3, "bankruptcy": 1.8, "collapse": 1.7, "warns": .7, "delay": .5, "delays": .5, "arrested": 1.5, "charged": 1.1, "losses": 1, "recession": 1.4, "tariffs": .8})
NOT = r"(?:không còn|not|no|không|chưa|chẳng|chấm dứt|ngừng|thoát|hết|tránh|dập tắt|bác bỏ|phủ nhận)"
TOPICS = {"Lãi suất và tiền tệ": "lãi suất|ngân hàng nhà nước|tín phiếu|omo|tỷ giá|usd|cung tiền|tín dụng|huy động|fed|lạm phát|cpi", "Thị trường chứng khoán": "vn-index|vnindex|chứng khoán|cổ phiếu|khối ngoại|thanh khoản|nâng hạng|margin|tự doanh|etf",
          "Kết quả kinh doanh": "lợi nhuận|doanh thu|báo lãi|báo lỗ|kế hoạch kinh doanh|cổ tức|quý i|quý ii|quý iii|quý iv", "Bất động sản": "bất động sản|chung cư|nhà ở|đất|khu đô thị|dự án|căn hộ|khu công nghiệp",
          "Thương mại và thuế": "xuất khẩu|nhập khẩu|thuế quan|thuế|thương mại|hải quan|fta|hiệp định", "Hàng hóa": "giá vàng|vàng|giá dầu|dầu|xăng|thép|cà phê|gạo|phân bón|cao su|than|khí", "Pháp lý và vi phạm": "xử phạt|khởi tố|vi phạm|điều tra|thanh tra|bị bắt|lừa đảo|hủy niêm yết",
          "Đầu tư công và hạ tầng": "đầu tư công|cao tốc|sân bay|đường sắt|metro|hạ tầng|giải ngân|cảng", "Kinh tế thế giới": "mỹ|trung quốc|châu âu|nhật|hàn quốc|phố wall|dow jones|nasdaq|trump|fed|opec", "Công nghệ": "ai|bán dẫn|chip|công nghệ|chuyển đổi số|trung tâm dữ liệu|phần mềm"}


def _alt(text):
    return "|".join(sorted((x.strip() for x in text.replace("\n", "").split("|") if x.strip()), key=len, reverse=True))


W = r"(?<![\w])(?:%s)(?![\w])"
_PAIR = [(re.compile(W % _alt(obj) + r"((?:\W+[\w%.,&-]+){0,5}?)\W+" + W % f"(?P<way>{_alt(way)})"), sign) for obj, way, sign in ((GOOD, UP, 1), (GOOD, DOWN, -1), (BAD, UP, -1), (BAD, DOWN, 1))]
_BACK = [(re.compile(W % f"(?P<way>{_alt(way)})" + r"((?:\W+[\w%.,&-]+){0,2}?)\W+" + W % _alt(obj)), sign) for obj, way, sign in ((GOOD, UP, 1), (GOOD, DOWN, -1), (BAD, UP, -1), (BAD, DOWN, 1))]
_WORDS = [(re.compile(W % re.escape(k)), v * s) for d, s in ((PLUS, 1), (MINUS, -1)) for k, v in sorted(d.items(), key=lambda x: -len(x[0]))]
_NEG = re.compile(r"\b" + NOT + r"(?:\s+\w+){0,2}\s*$")
_STRONG = re.compile(W % "mạnh|vọt|kỷ lục|sâu|lớn|đột biến|chưa từng có|lao dốc|phi mã|gấp \\d+ lần|gấp đôi|gấp ba|lịch sử")


def flat(s):
    return unicodedata.normalize("NFC", s or "").lower()


def _one(t):
    hits, used = [], []

    def add(a, b, v):
        if any(a < y and x < b for x, y in used):
            return
        used.append((a, b))
        hits.append(-0.7 * v if _NEG.search(t[:a]) else v)
    for rx, v in _WORDS:
        for m in rx.finditer(t):
            add(m.start(), m.end(), v)
    for group in (_PAIR, _BACK):
        for rx, sign in group:
            for m in rx.finditer(t):
                direction = -sign if _NEG.search(t[m.start():m.start("way")]) else sign
                add(m.start(), m.end(), direction * (1.4 if _STRONG.search(m.group()) else 1.0))
    return sum(hits)


# So khớp trước các từ đơn. Ví dụ "giảm lỗ" và "lãi giảm" trái dấu.
_RESULT = [
    (re.compile(W % pattern), sign) for pattern, sign in (
        (r"(?:giảm|thu hẹp|cắt giảm|xóa|thoát|hết|không còn) (?:khoản |thua |báo )?lỗ|(?:khoản |thua )?lỗ (?:đã )?(?:giảm|thu hẹp)|lỗ chuyển (?:sang |thành )?lãi", 1),
        (r"(?:lợi nhuận|lãi(?: ròng| sau thuế| trước thuế)?|doanh thu) (?:tiếp tục |bất ngờ |vẫn )?(?:giảm|sụt|lao dốc|đi lùi|bốc hơi|tụt|chuyển (?:sang )?lỗ)|lỗ (?:tăng|nặng thêm)", -1),
        (r"(?:lãi|lợi nhuận|doanh thu) (?:tăng|phục hồi|bứt phá|vượt kế hoạch)", 1),
        (r"(?:giảm|ngừng|dừng) (?:bán ròng|xả hàng)|áp lực bán (?:suy yếu|giảm)|(?:chiến sự|xung đột|căng thẳng) (?:đã )?(?:hạ nhiệt|lắng xuống|kết thúc)", 1),
        (r"không (?:còn )?(?:bị )?(?:phạt|hủy niêm yết|đình chỉ|lỗ)|không còn nợ", 1),
        (r"(?:không|chưa) (?:thể )?(?:thoát lỗ|còn lãi|có lãi|trả được nợ|(?:chi )?trả cổ tức)", -1),
    )
]
# Một câu hỏi mở hoặc dự định giao dịch chưa phải kết quả kinh doanh.
_OPEN = re.compile(r"^(?:liệu|khi nào|làm gì|nên|nhóm nào|kỳ vọng gì|triển vọng nào)\b|\b(?:có (?:thể|tăng|giảm)|sẽ|sắp|hay|chăng)\b|(?:hay )?không\W*$")
_PLAN = re.compile(W % r"(?:đăng ký|muốn|lên kế hoạch|dự kiến|dự định) (?:sẽ )?(?:mua|bán|phát hành|trả cổ tức|chia cổ tức|thoái)|chốt quyền")
_MOVE = re.compile(W % r"tăng (?:mạnh|trần|giá|\d+)|giảm (?:mạnh|sâu|sàn|giá|\d+)|bị phạt|bị bắt|báo lỗ|lao dốc|bán tháo|giải chấp")
# Giá và chỉ số thường đi kèm một mệnh đề giải thích về lãi suất, dầu, USD...
_ASSET = r"(?:vn-?index|chứng khoán|dow jones|s&p 500|bitcoin|cổ phiếu|thị trường|giá (?:vàng|bạc|dầu)|vàng|thanh khoản|đồng yên)"
_TREND = re.compile(W % _ASSET + r"(?:\s+[\w-]+){0,4}?\s+" + W % (
    r"(?P<up>tăng|bật lên|bứt phá|bùng nổ|hồi(?: giá| điểm| mạnh| phục)?|phục hồi|lập (?:đỉnh|kỷ lục)|vượt (?:đỉnh|mốc)|áp sát đỉnh|lên cao nhất|kịch trần|tím ngắt)"
    r"|(?P<down>giảm|sụt|đi xuống|rơi|thủng|lao dốc|mất mốc|trượt (?:giá|dốc)|rớt|bán tháo|rất thấp|thấp kỷ lục|bốc hơi|đỏ lửa|gặp khó)"))
_POS = re.compile(W % r"tiềm năng tăng giá|hưởng lợi|thuận lợi lớn|lợi thế|lập kỷ lục|tăng trưởng ấn tượng|tăng sở hữu|nâng sở hữu|tái khởi động|bước tiến|vượt đỉnh|cơ hội tạo đáy|lực cầu (?:bắt đáy|cover)|được vinh danh|khai trương|thành công|chiếm lĩnh thị phần|gia tăng thị phần|ghi nhận lãi|đổ vào|gom (?:hàng|ròng)|vào ròng|giải ngân mạnh|hút vốn|mua mạnh|tím ngắt|đỉnh cao lịch sử|cổ phiếu(?: \w+){0,3} cháy")
_NEGATIVE = re.compile(W % r"rút ròng|rời sàn|rớt khỏi|giảm sở hữu|giảm tỷ lệ sở hữu|giảm mạnh kỳ vọng|lo lắng|mất địa vị|bị loại|bị hủy tư cách|hạ dự báo|áp lực (?:bán|đáo hạn|lạm phát|điều chỉnh)|sức ép|thất vọng|mừng hụt|hiệu suất âm|khó khăn|đứt gãy|gián đoạn|dịch tả|giảm la liệt|sụt giá|xả ròng|bay màu|tiêu cực|tụt hạng|ý kiến (?:kiểm toán )?ngoại trừ|bấp bênh|tháo chạy")


def _headline(t):
    t = re.sub(r"[“”‘’\"']", "", t)
    if "?" in t and (_OPEN.search(t) or not (_MOVE.search(t) or _TREND.search(t) or any(rx.search(t) for rx, _ in _RESULT))):
        return 0.
    if re.search(r"\b(?:chênh lệch giá|hủy niêm yết chứng quyền|đóng cửa phiên)\b", t) and not _MOVE.search(t):
        return 0.
    if _PLAN.search(t) and not _MOVE.search(t):
        return 0.
    t = re.sub(r"\bkhông loại trừ\b", "", t)
    t = re.sub(r"\b(?:điều kiện|sự kiện|kiện toàn|kiện tướng)\b", " ", t)
    for pattern, sign in _RESULT:
        m = pattern.search(t)
        if m:
            return -sign if _NEG.search(t[:m.start()]) else sign
    # Ưu tiên chỉ số/cổ phiếu khi một tin còn nhắc giá hàng hóa đi ngược chiều.
    moves = list(_TREND.finditer(t))
    if moves:
        m = min(moves, key=lambda x: x.group().startswith(("giá dầu", "giá vàng", "giá bạc", "vàng")))
        sign = 1 if m["up"] else -1
        pos = m.start("up" if m["up"] else "down")
        if _NEG.search(t[:pos]) and not t[:pos].endswith("không ngừng "):
            sign *= -1
        if not re.search(r"\b(?:lãi suất|chi phí|lạm phát|rủi ro|nợ xấu|áp lực)\b", m.group()):
            return sign * (1.4 if _STRONG.search(m.group()) else 1.)
    # Đơn vị tiền sau một số không phải chủ thể tăng/giảm của câu.
    t = re.sub(r"(?<=\d)\s+(?:(?:tỷ|triệu|nghìn) )?usd\b", "", t)
    score = _one(t)
    pos, neg = _POS.search(t), _NEGATIVE.search(t)
    if pos and not neg and not _NEG.search(t[:pos.start()]):
        return max(score, .9)
    if neg and not pos and not _NEG.search(t[:neg.start()]):
        return min(score, -.9)
    return score


def score(title, text=""):
    """Từ −1 (rất xấu) tới 1 (rất tốt). Tiêu đề nặng ký hơn phần tóm tắt."""
    return math.tanh((_headline(flat(title)) + 0.4 * _one(flat(text))) / 1.8)


def label(s):
    return "good" if s >= 0.3 else "bad" if s <= -0.3 else "flat"


# Chỉ nhận tên doanh nghiệp có trong danh sách mã hiện hành. Không suy từ tên người.
_ISSUERS = {
    "VCB": "vietcombank", "CTG": "vietinbank", "BID": "bidv", "MBB": "mbbank|mb bank",
    "TCB": "techcombank", "VPB": "vpbank", "VBB": "vietbank", "TPB": "tpbank",
    "TCX": "tcbs", "HCM": "hsc", "VCI": "vietcap", "FTS": "fpts", "VPX": "vpbanks",
    "TRA": "traphaco", "HAG": "hagl|hoàng anh gia lai", "HVN": "vietnam airlines",
    "GEX": r"gelex(?! electric)", "GEE": "gelex electric", "YEG": "yeah ?1", "HUT": "tasco",
    "CAN": "đồ hộp hạ long|halong canfoco", "VCG": "vinaconex", "GTD": "giầy thượng đình",
    "HHV": "hạ tầng (?:giao thông )?đèo cả", "HAH": "vận tải biển hải an|hải an (?=đầu tư|vận tải)",
    "HPG": "hòa phát", "VNM": "vinamilk", "MWG": "thế giới di động", "VIC": "vingroup",
    "VHM": "vinhomes", "MSN": "masan group", "VRE": "vincom retail",
}
_COMPANY = re.compile("|".join(f"(?P<{k}>{W % v})" for k, v in _ISSUERS.items()))
_COMPANY_CODE = re.compile(r"\b(?:chủ tịch |lãnh đạo |tổng giám đốc )?(CII|DIG|VND|BCC)\b(?=\s+(?:và [A-Z]{3}\b|hết nợ|tiếp tục|vừa|lên kế hoạch|báo|công bố|phát hành))")


def issuers(text, codes):
    found = {m.lastgroup for m in _COMPANY.finditer(flat(text))}
    found.update(_COMPANY_CODE.findall(text))
    return found.intersection(codes)


def topics(title, text=""):
    t = flat(title + " " + text)
    got = [(len(re.findall(W % v, t)), k) for k, v in TOPICS.items()]
    return [k for n, k in sorted(got, reverse=True) if n][:2]


def cluster(items, near=0.34):
    """Gom các tin nói về cùng một chuyện bằng độ giống nhau của từ trong tiêu đề (TF-IDF, cosine)."""
    bags = [Counter(w for w in _pairs(flat(x["title"]))) for x in items]
    df = Counter(w for b in bags for w in b)
    n, vec = len(items), []
    for b in bags:
        v = {w: c * math.log(1 + n / df[w]) for w, c in b.items()}
        z = math.sqrt(sum(x * x for x in v.values())) or 1
        vec.append({w: x / z for w, x in v.items()})
    groups = []
    for i, v in enumerate(vec):
        best = max(groups, key=lambda g: _dot(v, vec[g[0]]), default=None)
        if best is not None and _dot(v, vec[best[0]]) >= near:
            best.append(i)
        else:
            groups.append([i])
    return groups


def _pairs(t):
    w = [x for x in re.findall(r"\w+", t) if len(x) > 1 or x.isdigit()]
    return [f"{a} {b}" for a, b in zip(w, w[1:])] + [x for x in w if x.isdigit() or len(x) > 4]


def _dot(a, b):
    return sum(x * b.get(w, 0) for w, x in a.items())
