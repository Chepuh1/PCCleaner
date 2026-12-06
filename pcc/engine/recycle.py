"""Корзина: размер и очистка."""

import ctypes


# ───────────────────────── Корзина ─────────────────────────
class _RBInfo(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_ulong),
        ("i64Size", ctypes.c_longlong),
        ("i64NumItems", ctypes.c_longlong),
    ]


def recycle_info():
    try:
        info = _RBInfo()
        info.cbSize = ctypes.sizeof(_RBInfo)
        ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info))
        return info.i64Size, info.i64NumItems
    except Exception:
        return 0, 0


def recycle_empty():
    try:
        ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x7)
    except Exception:
        pass
