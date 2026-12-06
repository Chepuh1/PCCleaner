"""Значки программ: из exe/dll, из манифеста Microsoft Store или буква на плашке."""

import ctypes
import os
import re
import xml.etree.ElementTree as ET
import zlib
from ctypes import wintypes

from pcc.compat import HAS_PIL, Image, ImageChops, ImageDraw, ImageFont, RESAMPLE
from pcc.config import IS_WIN, WIN
from pcc.system.programs import split_command
from pcc.ui import theme as th


# ───────────────────────── Значки программ ─────────────────────────
class _BIH(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
                ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
                ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                ("biClrImportant", wintypes.DWORD)]


_GDI_API = None


def _gdi_api():
    """Настраивает функции GDI один раз (потокобезопасно для наших нужд)."""
    global _GDI_API
    if _GDI_API is None:
        g = ctypes.WinDLL("gdi32", use_last_error=True)
        u = ctypes.WinDLL("user32", use_last_error=True)
        sh = ctypes.WinDLL("shell32", use_last_error=True)
        g.CreateCompatibleDC.argtypes = [wintypes.HDC]
        g.CreateCompatibleDC.restype = wintypes.HDC
        g.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.c_void_p, wintypes.UINT,
                                       ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE,
                                       wintypes.DWORD]
        g.CreateDIBSection.restype = wintypes.HBITMAP
        g.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        g.SelectObject.restype = wintypes.HGDIOBJ
        g.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        g.DeleteDC.argtypes = [wintypes.HDC]
        u.DrawIconEx.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.HICON,
                                 ctypes.c_int, ctypes.c_int, wintypes.UINT, wintypes.HBRUSH,
                                 wintypes.UINT]
        u.DrawIconEx.restype = wintypes.BOOL
        u.DestroyIcon.argtypes = [wintypes.HICON]
        u.GetSystemMetrics.argtypes = [ctypes.c_int]
        sh.ExtractIconExW.argtypes = [wintypes.LPCWSTR, ctypes.c_int,
                                      ctypes.POINTER(wintypes.HICON),
                                      ctypes.POINTER(wintypes.HICON), wintypes.UINT]
        sh.ExtractIconExW.restype = wintypes.UINT
        _GDI_API = (g, u, sh)
    return _GDI_API


def _hicon_to_image(hicon, size):
    """Значок Windows → картинка RGBA с честной прозрачностью.
    Значок рисуется на чёрном и на белом фоне; по разнице вычисляется альфа-канал."""
    g, u, _sh = _gdi_api()
    hdc = g.CreateCompatibleDC(None)
    if not hdc:
        return None
    bmi = _BIH()
    bmi.biSize = ctypes.sizeof(_BIH)
    bmi.biWidth, bmi.biHeight = size, -size  # отрицательная высота — строки сверху вниз
    bmi.biPlanes, bmi.biBitCount, bmi.biCompression = 1, 32, 0
    bits = ctypes.c_void_p()
    hbmp = g.CreateDIBSection(hdc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
    if not hbmp or not bits.value:
        g.DeleteDC(hdc)
        return None
    old = g.SelectObject(hdc, hbmp)
    n = size * size * 4
    try:
        ctypes.memset(bits.value, 0x00, n)
        u.DrawIconEx(hdc, 0, 0, hicon, size, size, 0, None, 3)  # DI_NORMAL
        black = ctypes.string_at(bits.value, n)
        ctypes.memset(bits.value, 0xFF, n)
        u.DrawIconEx(hdc, 0, 0, hicon, size, size, 0, None, 3)
        white = ctypes.string_at(bits.value, n)
    finally:
        g.SelectObject(hdc, old)
        g.DeleteObject(hbmp)
        g.DeleteDC(hdc)
    return compose_alpha(black, white, size)


def compose_alpha(black, white, size):
    """Альфа-канал по двум отрисовкам значка (на чёрном и белом фоне, пиксели BGRA).

    alpha = 255 − среднее(белый − чёрный) по трём каналам; цвет = чёрный · 255 / alpha.
    Всё делают операции Pillow на C — раньше это был цикл на Python по каждому пикселю."""
    b = Image.frombuffer("RGBA", (size, size), black, "raw", "BGRA", 0, 1).convert("RGB")
    w = Image.frombuffer("RGBA", (size, size), white, "raw", "BGRA", 0, 1).convert("RGB")
    third = 1.0 / 3.0
    alpha = ImageChops.invert(ImageChops.subtract(w, b).convert("L", (third, third, third, 0)))
    # «RGBa» — цвет, уже умноженный на альфу; при переводе в RGBA Pillow делит его обратно
    return Image.merge("RGBa", (*b.split(), alpha)).convert("RGBA")


def parse_icon_ref(ref):
    """'"C:\\a\\b.exe",2' → ('C:\\a\\b.exe', 2)."""
    ref = os.path.expandvars(str(ref).strip())
    m = re.match(r'^\s*"([^"]+)"\s*(?:,\s*(-?\d+))?\s*$', ref)
    if not m:
        m = re.match(r'^(.*?)(?:,\s*(-?\d+))?\s*$', ref)
    path = m.group(1).strip().strip('"')
    return path, int(m.group(2)) if m.group(2) else 0


def extract_icon_image(path, index, size):
    """Значок из exe/dll/ico нужного размера или None."""
    if not HAS_PIL or not path or not os.path.isfile(path):
        return None
    try:
        if path.lower().endswith(".ico"):
            return Image.open(path).convert("RGBA").resize((size, size), RESAMPLE)
        if not IS_WIN:
            return None
        _g, u, sh = _gdi_api()
        large, small = wintypes.HICON(), wintypes.HICON()
        n = sh.ExtractIconExW(path, index, ctypes.byref(large), ctypes.byref(small), 1)
        try:
            if n in (0, 0xFFFFFFFF) or not large:
                return None
            big = max(size, u.GetSystemMetrics(11) or 32)  # SM_CXICON
            img = _hicon_to_image(large, big)
            return img.resize((size, size), RESAMPLE) if img else None
        finally:
            for h in (large, small):
                if h:
                    u.DestroyIcon(h)
    except Exception:
        return None


def store_icon_image(location, size):
    """Логотип приложения Microsoft Store из его манифеста или None."""
    if not HAS_PIL or not location or not os.path.isdir(location):
        return None
    try:
        root = ET.parse(os.path.join(location, "AppxManifest.xml")).getroot()
        logo = None
        for el in root.iter():
            if el.tag.endswith("VisualElements"):
                logo = el.get("Square44x44Logo") or el.get("Square150x150Logo")
                break
        if not logo:
            return None
        parts = logo.replace("\\", "/").split("/")  # в манифесте бывают оба разделителя
        folder = os.path.join(location, *parts[:-1])
        base, ext = os.path.splitext(parts[-1])
        names = [f for f in os.listdir(folder)
                 if f.lower().startswith(base.lower()) and f.lower().endswith(ext.lower())
                 and "contrast" not in f.lower()]
        if not names:
            return None
        for hint in ("targetsize-48", "targetsize-32", "targetsize-64", "scale-200",
                     "scale-100", "targetsize-24"):
            found = [f for f in names if hint in f.lower()]
            if found:
                names = found
                break
        names.sort(key=lambda f: "altform" in f.lower())  # обычный вариант — раньше
        img = Image.open(os.path.join(folder, names[0])).convert("RGBA")
        return img.resize((size, size), RESAMPLE)
    except Exception:
        return None


AVATAR_COLORS = ["#6c8cff", "#4ade80", "#fbbf24", "#f472b6", "#22d3ee", "#a78bfa",
                 "#fb923c", "#f87171"]


def avatar_image(name, size):
    """Запасной значок: первая буква названия на цветной плашке (цвет зависит от названия)."""
    ss = 4
    s = size * ss
    col = AVATAR_COLORS[zlib.crc32(name.encode("utf-8", "ignore")) % len(AVATAR_COLORS)]
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, s - 1, s - 1], radius=s * 0.28, fill=col)
    letter = next((ch for ch in name if ch.isalnum()), "?").upper()
    font = None
    for fname in ("segoeuib.ttf", "segoeui.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"):
        try:
            font = ImageFont.truetype(os.path.join(WIN, "Fonts", fname) if IS_WIN else fname,
                                      int(s * 0.58))
            break
        except OSError:
            continue
    if font is None:
        font = ImageFont.load_default()
    box = d.textbbox((0, 0), letter, font=font)
    d.text(((s - (box[2] - box[0])) / 2 - box[0], (s - (box[3] - box[1])) / 2 - box[1]),
           letter, font=font, fill=th.DARK)
    return img.resize((size, size), RESAMPLE)


def make_app_icon(item, size, cache):
    """Значок программы: из файла, из манифеста Store или буква на плашке."""
    img = None
    if item["kind"] == "store":
        img = store_icon_image(item.get("location"), size)
    else:
        refs = []
        if item.get("icon"):
            refs.append(parse_icon_ref(item["icon"]))
        exe = split_command(item["cmd"])[0]
        if exe and "msiexec" not in exe.lower():
            refs.append((os.path.expandvars(exe), 0))
        for path, idx in refs:
            key = (path.lower(), idx)
            if key not in cache:
                cache[key] = extract_icon_image(path, idx, size)
            img = cache[key]
            if img is not None:
                break
    return img if img is not None else avatar_image(item["name"], size)
