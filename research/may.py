"""Giữ cho máy còn dùng được: chỉ bắt đầu việc nặng khi Windows còn đủ bộ nhớ để cấp.

    python research/may.py            in số GB còn cấp được
    python research/may.py 2.5        chờ tới khi còn 2,5 GB cho việc sắp chạy cộng 3 GB để dành, quá lâu thì thoát mã 1
"""
import ctypes
import sys
import time

SPARE = 3.0      # GB luôn chừa lại cho các chương trình khác trên máy


class _Status(ctypes.Structure):
    _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(k, ctypes.c_ulonglong) for k in ("ram", "ram_free", "commit", "commit_free", "virtual", "virtual_free", "extended")]


def free():
    """GB bộ nhớ Windows còn cấp được (RAM cộng file hoán đổi). Hệ khác thì coi như không giới hạn."""
    if sys.platform != "win32":
        return float("inf")
    s = _Status(size=ctypes.sizeof(_Status))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
    return s.commit_free / 2 ** 30


def peak():
    """GB bộ nhớ riêng lớn nhất mà tiến trình này từng xin."""
    if sys.platform != "win32":
        return float("nan")
    class C(ctypes.Structure):
        _fields_ = [("size", ctypes.c_ulong), ("faults", ctypes.c_ulong)] + [(k, ctypes.c_size_t) for k in ("ws_peak", "ws", "a", "b", "c", "d", "commit", "commit_peak")]
    c, k = C(size=ctypes.sizeof(C)), ctypes.windll.kernel32
    k.GetCurrentProcess.restype = ctypes.c_void_p
    ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(k.GetCurrentProcess()), ctypes.byref(c), c.size)
    return c.commit_peak / 2 ** 30


def room(need, wait=3600, every=20):
    """Chờ tới khi còn ít nhất need cộng phần để dành. Trả về False nếu chờ quá lâu."""
    end, told = time.time() + wait, False
    while free() < need + SPARE:
        if time.time() > end:
            return False
        if not told:
            print(f"chờ bộ nhớ: còn {free():.1f} GB, cần {need + SPARE:.1f} GB", flush=True)
            told = True
        time.sleep(every)
    return True


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"còn cấp được {free():.1f} GB")
    if len(sys.argv) > 1:
        sys.exit(0 if room(float(sys.argv[1])) else 1)
