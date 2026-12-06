"""Видеокарты (WDDM) и аппаратное планирование GPU."""

import ctypes
from ctypes import wintypes

from pcc.compat import winreg
from pcc.config import IS_WIN
from pcc.i18n import T
from pcc.utils import clean_text


# ───────────────────────── Видеокарты и аппаратное планирование GPU ─────────────────────────
class _LUID(ctypes.Structure):
    _fields_ = [("lo", wintypes.DWORD), ("hi", wintypes.LONG)]


class _KmtAdapterInfo(ctypes.Structure):
    _fields_ = [("hAdapter", wintypes.UINT), ("luid", _LUID), ("NumOfSources", wintypes.ULONG),
                ("bPrecise", wintypes.BOOL)]


class _KmtEnum2(ctypes.Structure):
    _fields_ = [("NumAdapters", wintypes.ULONG), ("pAdapters", ctypes.POINTER(_KmtAdapterInfo))]


class _KmtQuery(ctypes.Structure):
    _fields_ = [("hAdapter", wintypes.UINT), ("Type", ctypes.c_int),
                ("pData", ctypes.c_void_p), ("Size", wintypes.UINT)]


class _KmtRegInfo(ctypes.Structure):
    _fields_ = [("AdapterString", ctypes.c_wchar * 260), ("BiosString", ctypes.c_wchar * 260),
                ("DacType", ctypes.c_wchar * 260), ("ChipType", ctypes.c_wchar * 260)]


_KMT_REGINFO, _KMT_ADAPTERTYPE, _KMT_WDDM27_CAPS = 8, 15, 70


def gpu_adapters():
    """Видеокарты по данным драйвера (WDDM): название, встроенная/дискретная в ноутбуке
    с двумя GPU, поддержка и состояние аппаратного планирования. Без программного рендера."""
    if not IS_WIN:
        return []
    try:
        gdi = ctypes.WinDLL("gdi32")
        e = _KmtEnum2(0, None)
        if gdi.D3DKMTEnumAdapters2(ctypes.byref(e)) != 0 or not e.NumAdapters:
            return []
        arr = (_KmtAdapterInfo * e.NumAdapters)()
        e.pAdapters = arr
        if gdi.D3DKMTEnumAdapters2(ctypes.byref(e)) != 0:
            return []
    except (OSError, AttributeError):
        return []

    def query(h, typ, obj):
        q = _KmtQuery(h, typ, ctypes.cast(ctypes.byref(obj), ctypes.c_void_p), ctypes.sizeof(obj))
        return gdi.D3DKMTQueryAdapterInfo(ctypes.byref(q)) == 0

    out = []
    for a in arr[:e.NumAdapters]:
        try:
            atype = wintypes.UINT(0)
            if not query(a.hAdapter, _KMT_ADAPTERTYPE, atype):
                continue
            t = atype.value
            if t & 0x4 or not t & 0x1:  # программный адаптер или без рендеринга
                continue
            info = _KmtRegInfo()
            name = info.AdapterString.strip() if query(a.hAdapter, _KMT_REGINFO, info) else ""
            caps = wintypes.UINT(0)
            c = caps.value if query(a.hAdapter, _KMT_WDDM27_CAPS, caps) else 0
            out.append({"name": clean_text(name) or T("Видеокарта"),
                        "discrete": bool(t & 0x10), "integrated": bool(t & 0x20),
                        "hags_supported": bool(c & 0x1), "hags_enabled": bool(c & 0x2)})
        finally:
            h = wintypes.UINT(a.hAdapter)
            gdi.D3DKMTCloseAdapter(ctypes.byref(h))
    return out


def gpu_roles(adapters=None):
    """(энергосберегающая, высокопроизводительная) — названия видеокарт или None."""
    ads = gpu_adapters() if adapters is None else adapters
    saving = next((a["name"] for a in ads if a["integrated"]), None)
    power = next((a["name"] for a in ads if a["discrete"]), None)
    if len(ads) == 1:
        saving = power = ads[0]["name"]
    return saving, power


HAGS_KEY = r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers"


def get_hags_state(adapters=None):
    """Аппаратное планирование GPU: поддержка, текущее состояние и что будет после
    перезагрузки (HwSchMode: 2 — вкл, 1 — выкл, нет значения — по умолчанию драйвера)."""
    ads = gpu_adapters() if adapters is None else adapters
    sup = [a for a in ads if a["hags_supported"]]
    enabled = any(a["hags_enabled"] for a in sup)
    reg = None
    if IS_WIN and winreg is not None:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, HAGS_KEY) as k:
                reg = int(winreg.QueryValueEx(k, "HwSchMode")[0])
        except (OSError, ValueError):
            reg = None
    wanted = (reg == 2) if reg in (1, 2) else enabled
    return {"supported": bool(sup), "names": [a["name"] for a in sup], "enabled": enabled,
            "wanted": wanted, "pending": bool(sup) and wanted != enabled}


def set_hags(on):
    """Включает/выключает аппаратное планирование (после перезагрузки). Нужны права администратора."""
    try:
        with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, HAGS_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, "HwSchMode", 0, winreg.REG_DWORD, 2 if on else 1)
        return True
    except OSError:
        return False
