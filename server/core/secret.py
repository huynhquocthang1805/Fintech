"""Cất khóa API. Trên Windows khóa được mã hóa bằng DPAPI, chỉ tài khoản Windows của bạn mở được."""
from __future__ import annotations

import base64
import sys


def _dpapi(data, seal):
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("n", wintypes.DWORD), ("p", ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(data, len(data))
    src, out = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), Blob()
    f = ctypes.windll.crypt32.CryptProtectData if seal else ctypes.windll.crypt32.CryptUnprotectData
    if not f(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(out)):   # 1: không hiện cửa sổ hỏi
        raise OSError("DPAPI")
    try:
        return ctypes.string_at(out.p, out.n)
    finally:
        free = ctypes.windll.kernel32.LocalFree
        free.argtypes = [ctypes.c_void_p]
        free(ctypes.cast(out.p, ctypes.c_void_p))


def seal(text):
    raw = text.encode("utf-8")
    if sys.platform == "win32":
        return "dpapi:" + base64.b64encode(_dpapi(raw, True)).decode()
    return "plain:" + base64.b64encode(raw).decode()


def unseal(stored):
    if not stored:
        return ""
    kind, _, body = stored.partition(":")
    raw = base64.b64decode(body)
    try:
        return (_dpapi(raw, False) if kind == "dpapi" else raw).decode("utf-8")
    except (OSError, AttributeError):
        return ""   # chép sổ sang máy khác thì khóa không mở được, phải nhập lại
