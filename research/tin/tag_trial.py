"""Thử nghiệm nhận tên công ty. Chưa đủ bằng chứng để thay bộ gắn mã trong ứng dụng."""
import re

from server.core.info import about
from server.core.news import W, flat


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


class Newsroom:
    def tag(self, m, text, codes):
        if m == "crypto":
            return [c for c in self.core(m) if re.search(rf"(?<!\w){c}(?!\w)", text)][:6]
        core = self.core(m)
        out = about(text, [c for c in core if c in text])
        out.update(issuers(text, codes))
        if "SJC" in out and re.search(r"vàng(?: miếng)? SJC", text, re.I) and not re.search(r"(?:cổ phiếu|mã) SJC\b", text, re.I):
            out.discard("SJC")
        for c in re.findall(r"(?:cổ phiếu|mã|\(|HOSE:|HNX:|UPCoM:)\s*([A-Z][A-Z0-9]{2})(?!\w)", text):
            if c in codes and c not in core:
                out.add(c)
        return sorted(out)[:6]
