"""Mã hóa khóa AI của người dùng bằng khóa bí mật của máy chủ (AES-256-GCM).

Thư viện chuẩn của Python không có mã hóa kèm xác thực nên phần này dùng gói cryptography, chỉ cài trên máy chủ.
Mỗi bản mã gắn chặt với người dùng, dịch vụ và địa chỉ: chép sang tài khoản khác hay đổi địa chỉ gửi tới thì không mở được.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def _part(secret, use):
    """Khóa con cho từng việc, để không việc nào dùng chung khóa với việc khác."""
    return hmac.new(secret.encode(), b"T-Trading/" + use, hashlib.sha256).digest()


class Safe:
    def __init__(self, secrets):
        self.keys = {_part(s, b"nhan").hex()[:8]: AESGCM(_part(s, b"khoa-ai")) for s in secrets}      # nhãn khóa: để biết bản mã nào dùng khóa nào
        self.first, self._net = next(iter(self.keys)), _part(secrets[0], b"mang")

    def seal(self, text, *where):
        nonce = os.urandom(12)
        body = self.keys[self.first].encrypt(nonce, text.encode("utf-8"), "\n".join(where).encode("utf-8"))
        return f"v1.{self.first}.{base64.urlsafe_b64encode(nonce + body).decode()}"

    def unseal(self, stored, *where):
        """Không mở được thì trả về chuỗi rỗng, người dùng nhập lại khóa."""
        try:
            kind, name, body = (stored or "").split(".")
            raw = base64.urlsafe_b64decode(body)
            return self.keys[name].decrypt(raw[:12], raw[12:], "\n".join(where).encode("utf-8")).decode("utf-8") if kind == "v1" else ""
        except (ValueError, KeyError, InvalidTag):
            return ""

    def old(self, stored):
        """Bản mã này còn dùng khóa cũ."""
        return bool(stored) and stored.split(".")[1:2] != [self.first]

    def net(self, text):
        """Dấu của một mạng, để nhận ra mạng quen mà không lưu địa chỉ."""
        return hmac.new(self._net, text.encode(), hashlib.sha256).hexdigest()[:24]
