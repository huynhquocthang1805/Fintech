"""Đọc lệnh từ Excel, CSV hoặc nội dung dán vào, và xuất sổ lệnh ra Excel. Không cần thư viện ngoài."""
from __future__ import annotations

import csv
import io
import re
import unicodedata
import zipfile
from datetime import datetime, timedelta
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
COLUMNS = {
    "ts": "ngay ngaygiaodich ngaygd ngaykhop thoigian thoigiankhop thoigiangd date time datetime dateutc tradedate createdtime",
    "symbol": "ma mack macp machungkhoan macophieu chungkhoan symbol ticker coin pair",
    "kind": "loai loailenh loaigd loaigiaodich muaban lenh lenhmuaban side type giaodich",
    "qty": "khoiluong kl klkhop khoiluongkhop khoiluonggd klgd soluong sl quantity qty executed filled",
    "price": "gia giakhop giakhoptb giatb giagd giakhoptrungbinh price avgprice averageprice",
    "fee": "phi phigd phigiaodich fee commission",
    "tax": "thue thuetncn thueban tax",
    "amount": "sotien giatri thanhtien giatrikhop giatrigd total",
    "stop": "dunglo catlo stoploss stop",
    "target": "muctieu chotloi takeprofit target",
    "tag": "lydo chienluoc tag strategy",
    "note": "ghichu note",
}
LOOKUP = {name: field for field, names in COLUMNS.items() for name in names.split()}
COLS = 256                # file lệnh thật chỉ chừng chục cột, cột quá xa là file hỏng hoặc cố ý làm đầy bộ nhớ
UNPACKED = 200_000_000    # file Excel là file nén, đây là mức tối đa sau khi giải nén
MOST = None               # số dòng tối đa mỗi file, bản web đặt trong cloud/serve.py
KINDS = {"buy": "Mua", "sell": "Bán", "div": "Cổ tức tiền", "bonus": "Cổ phiếu thưởng", "deposit": "Nạp tiền", "withdraw": "Rút tiền"}


def plain(text):
    t = unicodedata.normalize("NFD", str(text).replace("Đ", "D").replace("đ", "d"))
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in t if not unicodedata.combining(c)).lower())


def number(text, integer=False):
    """Hiểu cả 1.234.567,8 lẫn 1,234,567.8. Với số nguyên, 1.000 là một nghìn."""
    if isinstance(text, (int, float)):
        return float(text)
    s = re.sub(r"[^\d.,\-()]", "", str(text or ""))
    neg = s.startswith("-") or s.startswith("(")
    s = s.strip("-()")
    if not re.search(r"\d", s):
        return None
    dot, comma = s.count("."), s.count(",")
    if dot and comma:
        dec = "." if s.rfind(".") > s.rfind(",") else ","
        s = s.replace("," if dec == "." else ".", "").replace(dec, ".")
    elif dot + comma:
        sep = "." if dot else ","
        head, tail = s.rsplit(sep, 1)
        grouped = len(tail) == 3 and head.replace(sep, "").lstrip("0") != ""
        s = s.replace(sep, "") if dot + comma > 1 or (integer and grouped) else head + "." + tail
    try:
        return -float(s) if neg else float(s)
    except ValueError:
        return None


def when(value):
    """Trả về 'YYYY-MM-DD' hoặc 'YYYY-MM-DDTHH:MM', hoặc None nếu không đọc được."""
    if isinstance(value, float) or re.fullmatch(r"\d{5}(\.\d+)?", str(value).strip()):
        d = datetime(1899, 12, 30) + timedelta(days=float(value))
        return d.strftime("%Y-%m-%dT%H:%M") if float(value) % 1 else d.strftime("%Y-%m-%d")
    s = str(value).strip()
    clock = re.search(r"(\d{1,2}):(\d{2})", s)
    a = re.search(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", s)
    b = re.search(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})(?!\d)", s)
    if a:
        y, m, d = map(int, a.groups())
    elif b:
        d, m, y = map(int, b.groups())
        y += 2000 if y < 100 else 0
    else:
        return None
    try:
        out = datetime(y, m, d)
    except ValueError:
        return None
    return out.strftime("%Y-%m-%d") + (f"T{int(clock[1]):02d}:{clock[2]}" if clock and int(clock[1]) < 24 else "")


def read(data, name=""):
    """bytes hoặc str thành danh sách dòng."""
    rows = _rows(data)
    if MOST and len(rows) > MOST:
        raise ValueError("File có quá nhiều dòng, mỗi lần nhập tối đa " + f"{MOST:,}".replace(",", ".") + " dòng.")
    return rows


def _rows(data):
    if isinstance(data, bytes) and data[:2] == b"PK":
        return _xlsx(data)
    if isinstance(data, bytes) and data[:4] == b"\xd0\xcf\x11\xe0":
        raise ValueError("File .xls đời cũ chưa đọc được. Mở bằng Excel rồi lưu lại thành .xlsx, hoặc chép các ô và dán vào đây.")
    if isinstance(data, bytes):
        for enc in ("utf-8-sig", "utf-16", "cp1258", "latin-1"):
            try:
                data = data.decode(enc)
                break
            except UnicodeError:
                continue
    lines = [x for x in data.splitlines() if x.strip()]
    if not lines:
        return []
    sample = lines[:20]
    sep = max("\t;,|", key=lambda c: min(sum(x.count(c) for x in sample), 10 ** 6))
    return [[c.strip() for c in r[:COLS]] for r in csv.reader(io.StringIO("\n".join(lines)), delimiter=sep)]


def _xlsx(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    if sum(x.file_size for x in z.infolist()) > UNPACKED:
        raise ValueError("File Excel này quá lớn. Chép riêng bảng lệnh sang một file mới rồi thử lại.")
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
            shared.append("".join(t.text or "" for t in si.iter(f"{{{NS['m']}}}t")))
    first = ET.fromstring(z.read("xl/workbook.xml")).find("m:sheets/m:sheet", NS).get(REL)
    path = next(r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels")) if r.get("Id") == first)
    path = path.lstrip("/") if path.startswith("/") else "xl/" + path
    rows = []
    for r in ET.fromstring(z.read(path)).iterfind("m:sheetData/m:row", NS):
        cells = {}
        for k, c in enumerate(r.findall("m:c", NS)):
            ref = re.match(r"[A-Z]+", c.get("r") or "")
            col = k
            if ref:
                col = 0
                for ch in ref[0]:
                    col = col * 26 + ord(ch) - 64
                col -= 1
            if col >= COLS:
                continue
            v, kind = c.find("m:v", NS), c.get("t")
            if kind == "s" and v is not None:
                cells[col] = shared[int(v.text)]
            elif kind == "inlineStr":
                cells[col] = "".join(t.text or "" for t in c.iter(f"{{{NS['m']}}}t"))
            elif v is not None and v.text:
                cells[col] = v.text if kind in ("str", "b", "e") else float(v.text)
        if any(str(x).strip() for x in cells.values()):
            rows.append([cells.get(i, "") for i in range(max(cells) + 1)])
    return rows


def _kinds(values):
    """Chữ B nghĩa là Buy hay Bán tùy các dòng còn lại dùng S hay M."""
    seen = {plain(v) for v in values}
    b = "sell" if "m" in seen and "s" not in seen else "buy"
    fixed = {"b": b, "m": "buy", "s": "sell"}

    def one(v):
        t = plain(v)
        if t in fixed:
            return fixed[t]
        for key, kind in (("thuong", "bonus"), ("bonus", "bonus"), ("cotuccophieu", "bonus"), ("cotuc", "div"), ("dividend", "div"),
                          ("nap", "deposit"), ("deposit", "deposit"), ("rut", "withdraw"), ("withdraw", "withdraw"),
                          ("mua", "buy"), ("buy", "buy"), ("ban", "sell"), ("sell", "sell")):
            if key in t:
                return kind
        return None
    return one


def _fee(text, symbol, price, whole):
    """Phí ghi kèm tên coin (0.0001BTC) được quy ra USDT, coin khác thì bỏ để tính theo mức phí đã cài."""
    unit = re.sub(r"[^A-Z]", "", str(text).upper())
    v = number(text, whole)
    if v is None or not unit or unit in ("USDT", "USDC", "VND", "D"):
        return v
    return v * price if price and plain(symbol).upper().startswith(unit) else None


def parse(rows, whole=True):
    """Dò dòng tiêu đề rồi đọc từng lệnh. Trả về (lệnh, lỗi).

    whole: khối lượng và số tiền là số nguyên, nên 1.000 nghĩa là một nghìn.
    """
    head, cols = None, {}
    for i, r in enumerate(rows[:25]):
        found = {}
        for j, c in enumerate(r):
            f = LOOKUP.get(plain(c))
            if f and f not in found:
                found[f] = j
        if len(found) > len(cols):
            head, cols = i, found
    need = {"ts": "ngày", "symbol": "mã", "kind": "mua/bán", "qty": "khối lượng", "price": "giá"}
    lack = [v for k, v in need.items() if k not in cols]
    if lack:
        raise ValueError("Không tìm thấy cột " + ", ".join(lack) + ". Dòng đầu cần có tên cột, ví dụ: Ngày, Mã, Loại, Khối lượng, Giá, Phí, Thuế.")
    body = rows[head + 1:]
    cell = lambda r, f: r[cols[f]] if f in cols and cols[f] < len(r) else ""
    kind_of = _kinds([cell(r, "kind") for r in body])
    out, errors = [], []
    for n, r in enumerate(body, head + 2):
        if not str(cell(r, "ts")).strip() and not str(cell(r, "symbol")).strip():
            continue
        t = {"ts": when(cell(r, "ts")), "symbol": str(cell(r, "symbol")).strip(), "kind": kind_of(cell(r, "kind")),
             "qty": number(cell(r, "qty"), whole), "price": number(cell(r, "price")),
             "tax": number(cell(r, "tax"), whole), "amount": number(cell(r, "amount"), whole), "stop": number(cell(r, "stop")),
             "target": number(cell(r, "target")), "tag": str(cell(r, "tag")).strip(), "note": str(cell(r, "note")).strip()}
        t["fee"] = _fee(cell(r, "fee"), t["symbol"], t["price"], whole)
        if not t["ts"]:
            if t["kind"]:
                errors.append(f"Dòng {n}: không đọc được ngày “{cell(r, 'ts')}”.")
            continue
        if not t["kind"]:
            errors.append(f"Dòng {n}: không hiểu loại lệnh “{cell(r, 'kind')}”.")
            continue
        for k in ("qty", "amount", "fee", "tax"):
            t[k] = abs(t[k]) if t[k] is not None else None
        if len(t["ts"]) == 10:
            t["ts"] += "T14:30" if t["kind"] == "sell" else "T09:15"
        out.append(t)
    return out, errors


def write(txs):
    """Sổ lệnh thành file .xlsx (bytes)."""
    head = ["Ngày", "Loại", "Mã", "Khối lượng", "Giá", "Số tiền", "Phí", "Thuế", "Dừng lỗ", "Mục tiêu", "Lý do", "Ghi chú"]
    rows = [head] + [[t["ts"].replace("T", " "), KINDS[t["kind"]], t["symbol"] or "", t["qty"], t["price"], t["amount"], t["fee"], t["tax"],
                      t["stop"], t["target"], t["tag"] or "", t["note"] or ""] for t in txs]

    def cell(v, r, c):
        ref = f"{chr(65 + c)}{r}"
        if v is None or v == "":
            return ""
        if isinstance(v, (int, float)):
            return f'<c r="{ref}"><v>{v!r}</v></c>'
        return f'<c r="{ref}" t="inlineStr"{" s=" + chr(34) + "1" + chr(34) if r == 1 else ""}><is><t xml:space="preserve">{escape(str(v))}</t></is></c>'
    body = "".join(f'<row r="{i}">{"".join(cell(v, i, j) for j, v in enumerate(r))}</row>' for i, r in enumerate(rows, 1))
    main = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    pkg = "http://schemas.openxmlformats.org/package/2006"
    ct = "application/vnd.openxmlformats-officedocument.spreadsheetml"
    x = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    files = {
        "[Content_Types].xml": f'{x}<Types xmlns="{pkg}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="{ct}.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="{ct}.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="{ct}.styles+xml"/></Types>',
        "_rels/.rels": f'{x}<Relationships xmlns="{pkg}/relationships"><Relationship Id="rId1" Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'{x}<workbook {main} xmlns:r="{rel}"><sheets><sheet name="Sổ lệnh" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": f'{x}<Relationships xmlns="{pkg}/relationships"><Relationship Id="rId1" Type="{rel}/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="{rel}/styles" Target="styles.xml"/></Relationships>',
        "xl/styles.xml": f'{x}<styleSheet {main}><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="2"><xf fontId="0"/><xf fontId="1" applyFont="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>',
        "xl/worksheets/sheet1.xml": f'{x}<worksheet {main}><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols><col min="1" max="1" width="17" customWidth="1"/><col min="2" max="10" width="13" customWidth="1"/><col min="11" max="12" width="26" customWidth="1"/></cols><sheetData>{body}</sheetData></worksheet>',
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for k, v in files.items():
            z.writestr(k, v)
    return buf.getvalue()
