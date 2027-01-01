"""Cài đặt của bản web, lấy từ biến môi trường. Thiếu hoặc sai mục nào thì nói rõ rồi dừng, không tự đoán."""
from __future__ import annotations

import ipaddress
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

ENV = "SO_GIAO_DICH_"
HERE = ("127.0.0.1", "localhost", "[::1]", "::1")
SECRET = re.compile(r"[A-Za-z0-9_-]{43,200}")
HOST = re.compile(r"(?=.{1,253}$)([a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*|\[::1\])(:\d{1,5})?")


class Wrong(Exception):
    """Cài đặt thiếu hoặc sai, máy chủ không được chạy."""


@dataclass(frozen=True)
class Conf:
    data: Path                 # sổ, tài khoản và phần chung
    saves: Path                # bản sao lưu
    secrets: tuple = field(repr=False)      # khóa bí mật, cái đầu để mã hóa, các cái sau chỉ để mở khóa cũ
    hosts: frozenset           # tên miền được nhận
    proxies: tuple             # máy đứng trước giữ HTTPS, chỉ tin địa chỉ khách do nó báo
    address: str
    port: int

    @property
    def plain(self):
        """Đang thử trên chính máy này: không ai khác vào được nên không cần HTTPS."""
        return not self.proxies and self.address in HERE and all(h.rsplit(":", 1)[0] in HERE for h in self.hosts)


def _folder(env, name, what):
    text = (env.get(ENV + name) or "").strip()
    if not text:
        raise Wrong(f"Thiếu {ENV}{name}: {what}.")
    p = Path(text)
    if not p.is_absolute():
        raise Wrong(f"{ENV}{name} phải là đường dẫn đầy đủ, đang là {text}.")
    return Path(os.path.abspath(p))


def _secrets(env):
    text, file = (env.get(ENV + "BI_MAT") or "").strip(), (env.get(ENV + "BI_MAT_FILE") or "").strip()
    if text and file:
        raise Wrong(f"Chỉ đặt một trong hai: {ENV}BI_MAT hoặc {ENV}BI_MAT_FILE.")
    if file:
        try:
            text = Path(file).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            raise Wrong(f"Không đọc được file ghi ở {ENV}BI_MAT_FILE.")
    got = tuple(x for x in re.split(r"[\s,]+", text) if x)
    if not got:
        raise Wrong(f"Thiếu {ENV}BI_MAT. Tạo khóa bằng: python server/quan_tri.py tao-bi-mat")
    if not all(SECRET.fullmatch(x) and len(set(x)) > 15 for x in got):
        raise Wrong(f"{ENV}BI_MAT không đủ mạnh. Tạo khóa mới bằng: python server/quan_tri.py tao-bi-mat")
    return got


def read(env=None):
    env = os.environ if env is None else env
    data, saves = _folder(env, "DATA", "thư mục cất sổ của mọi người"), _folder(env, "SAO_LUU", "thư mục cất bản sao lưu")
    if data == saves or data in saves.parents or saves in data.parents:
        raise Wrong("Thư mục sổ và thư mục sao lưu phải tách riêng, không cái nào nằm trong cái nào.")
    if (data / "du-lieu.db").exists():
        raise Wrong(f"{data} đang có sổ của bản chạy trên máy cá nhân. Chọn một thư mục khác cho bản web.")
    hosts = frozenset(h.strip().lower() for h in (env.get(ENV + "TEN_MIEN") or "").split(",") if h.strip())
    if not hosts:
        raise Wrong(f"Thiếu {ENV}TEN_MIEN: tên miền người dùng gõ để vào, ví dụ so.vidu.vn.")
    bad = next((h for h in hosts if not HOST.fullmatch(h)), None)
    if bad:
        raise Wrong(f"{ENV}TEN_MIEN chỉ ghi tên miền, không kèm https:// hay dấu gạch chéo: {bad}")
    try:
        proxies = tuple(ipaddress.ip_network(x.strip()) for x in (env.get(ENV + "PROXY") or "").split(",") if x.strip())
    except ValueError:
        raise Wrong(f"{ENV}PROXY phải là địa chỉ IP hoặc dải địa chỉ, ví dụ 172.29.41.0/28.")
    if any(p.prefixlen < 8 for p in proxies):
        raise Wrong(f"{ENV}PROXY rộng quá: chỉ ghi đúng địa chỉ của máy đứng trước.")
    address, _, port = (env.get(ENV + "DIA_CHI") or "127.0.0.1:8000").strip().rpartition(":")
    if not port.isdigit() or not 0 <= int(port) <= 65535 or not address:
        raise Wrong(f"{ENV}DIA_CHI phải có dạng địa chỉ:cổng, ví dụ 127.0.0.1:8000.")
    out = Conf(data, saves, _secrets(env), hosts, proxies, address.strip("[]"), int(port))
    if not out.plain and not proxies:
        raise Wrong(f"Thiếu {ENV}PROXY. Ngoài lúc thử trên chính máy này, bản web chỉ chạy phía sau một máy giữ HTTPS, xem docs/trien-khai.md.")
    return out
