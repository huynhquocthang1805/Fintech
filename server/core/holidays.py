"""Ngày nghỉ giao dịch của HOSE và HNX, đọc từ lich-nghi.json. Mỗi năm một danh sách, kèm nguồn là thông báo của hai sở."""
from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

FIXED = {(1, 1), (4, 30), (5, 1), (9, 2), (11, 24)}      # lễ có ngày dương lịch cố định, chỉ dùng cho năm chưa có danh sách
AHEAD = 14                                               # ngày: đủ để thấy trước mọi ngày hàng và tiền về


def load(path=Path(__file__).with_name("lich-nghi.json")):
    return {int(y): x["ngay"] for y, x in json.loads(path.read_text("utf-8"))["nam"].items()}


YEARS = load()


def closed(x):
    """Ngày x hai sở có nghỉ lễ không. Năm chưa có danh sách thì chỉ biết các ngày lễ cố định, không biết Tết và Giỗ Tổ."""
    days = YEARS.get(x.year)
    if days is not None:
        return x.isoformat() in days
    return (x.month, x.day) in FIXED and (x.month != 11 or x.year >= 2026)      # Ngày Văn hóa Việt Nam 24/11 nghỉ từ năm 2026


def missing(today):
    """Năm nào sắp dùng tới mà chưa có danh sách: năm nay, hoặc năm sau khi chỉ còn hai tuần."""
    return next((y for y in (today.year, (today + timedelta(days=AHEAD)).year) if y not in YEARS), None)


def warning(today):
    """Câu báo cho người dùng khi thiếu danh sách. Đủ thì trả về None."""
    y = missing(today)
    return y and f"Chưa có lịch nghỉ giao dịch năm {y} của HOSE và HNX. Ngày mở cửa, ngày tiền và cổ phiếu về có thể sai quanh Tết, Giỗ Tổ và các ngày nghỉ bù. Hãy xem lại với công ty chứng khoán và cập nhật phần mềm."
