"""Đưa mã đặt lại mật khẩu tới người dùng. Hiện chưa có dịch vụ email nên mã hiện ra một lần cho quản trị viên tự chuyển.

Khi có email thì viết một lớp khác cùng hàm send, gửi mã thẳng tới hộp thư rồi trả về {"sent": True}. Quản trị viên khi đó không còn thấy mã.
"""
from __future__ import annotations


class ByHand:
    def send(self, person, code):
        """person: tài khoản cần đặt lại. Trả về những gì trang quản trị được hiện."""
        return {"code": code}
