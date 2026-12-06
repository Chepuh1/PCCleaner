"""Оформление окон Windows: тёмный заголовок, рамка, скруглённые углы."""

import ctypes
import functools
import math
from ctypes import wintypes

from pcc.compat import HAS_PIL, Image, ImageChops, ImageDraw, ImageTk, RESAMPLE
from pcc.config import IS_WIN
from pcc.ui import theme as th
from pcc.utils import hex_to_rgb


# ───────────────────────── Оформление окон Windows (рамка, заголовок, углы) ─────────────────────────
DWMWA_DARK = 20            # тёмный заголовок (Windows 10 2004+ / 11)
DWMWA_DARK_OLD = 19        # то же на ранних сборках Windows 10
DWMWA_CORNERS = 33         # скругление углов (Windows 11)
DWMWA_BORDER_COLOR = 34    # цвет рамки окна (Windows 11)
DWMWA_CAPTION_COLOR = 35   # цвет полосы заголовка (Windows 11)
DWMWA_TEXT_COLOR = 36      # цвет текста заголовка (Windows 11)
CORNER_ROUND, CORNER_SMALL = 2, 3
_NEAREST = getattr(getattr(Image, "Resampling", Image), "NEAREST", 0) if HAS_PIL else 0
_TRANSPOSE = getattr(getattr(Image, "Transpose", Image), "TRANSPOSE", 5) if HAS_PIL else 5


def _colorref(hex_color):
    r, g, b = hex_to_rgb(hex_color)
    return r | (g << 8) | (b << 16)


def window_handle(win):
    """HWND настоящего окна верхнего уровня (у Tk winfo_id — внутреннее окно)."""
    win.update_idletasks()
    return ctypes.windll.user32.GetAncestor(win.winfo_id(), 2) or win.winfo_id()  # GA_ROOT


def _dwm_set(hwnd, attr, value):
    v = ctypes.c_int(value)
    try:
        return ctypes.windll.dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(hwnd), attr, ctypes.byref(v), ctypes.sizeof(v)) == 0
    except Exception:
        return False


_THEME_DEFAULT = object()  # «взять цвет текущей темы»


def style_window(win, caption=_THEME_DEFAULT, border=_THEME_DEFAULT, text=_THEME_DEFAULT,
                 corners=CORNER_ROUND, dark=None):
    """Стиль окна в тон программе: тёмный заголовок цвета фона, цветная рамка, скруглённые
    углы. Работает в Windows 11; в Windows 10 — только тёмный заголовок. True — если
    Windows 11 приняла настройки (углы и рамка будут нарисованы системой)."""
    if not IS_WIN:
        return False
    try:
        hwnd = window_handle(win)
    except Exception:
        return False
    if dark is None:
        dark = th.THEME_DARK  # у светлой темы — светлый заголовок с тёмными кнопками окна
    caption = th.BG if caption is _THEME_DEFAULT else caption
    border = th.BORDER_ACTIVE if border is _THEME_DEFAULT else border
    text = th.TEXT if text is _THEME_DEFAULT else text
    if not _dwm_set(hwnd, DWMWA_DARK, 1 if dark else 0):
        _dwm_set(hwnd, DWMWA_DARK_OLD, 1 if dark else 0)
    ok = _dwm_set(hwnd, DWMWA_CORNERS, corners)
    if caption:
        _dwm_set(hwnd, DWMWA_CAPTION_COLOR, _colorref(caption))
        _dwm_set(hwnd, DWMWA_TEXT_COLOR, _colorref(text))
    if border:
        _dwm_set(hwnd, DWMWA_BORDER_COLOR, _colorref(border))
    return ok


def set_window_border(win, color):
    if IS_WIN:
        try:
            _dwm_set(window_handle(win), DWMWA_BORDER_COLOR, _colorref(color))
        except Exception:
            pass


def decorate_window(win):
    """Стиль окна + рамка, которая подсвечивается акцентом, когда окно активно."""
    style_window(win)
    win.bind("<Activate>", lambda e: e.widget is win and set_window_border(win, th.BORDER_ACTIVE),
             add="+")
    win.bind("<Deactivate>",
             lambda e: e.widget is win and set_window_border(win, th.BORDER_INACTIVE), add="+")


@functools.lru_cache(maxsize=1)
def _app_icon_master():
    """Значок программы в 1024 px — рисуется один раз, остальные размеры — его уменьшение."""
    n = 1024
    # диагональный градиент t = (x + y) / 2n: сумма двух линейных рамп и таблица цветов —
    # операции Pillow на C (раньше — цикл по миллиону пикселей на Python, ~1 с при запуске)
    ramp = bytes(int(i * 255 / (2 * n - 1)) for i in range(n))
    h = Image.frombytes("L", (n, 1), ramp).resize((n, n), _NEAREST)
    t = ImageChops.add(h, h.transpose(_TRANSPOSE))
    top, bottom = hex_to_rgb("#7c9bff"), hex_to_rgb("#a35cff")
    grad = Image.merge("RGB", [t.point([int(top[i] + (bottom[i] - top[i]) * v / 255)
                                        for v in range(256)]) for i in range(3)])
    mask = Image.new("L", (n, n), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, n - 1, n - 1], radius=n * 0.24, fill=255)
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    img.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(img)

    def star(cx, cy, r, k=0.22):
        pts = []
        for i in range(8):
            ang = math.pi / 4 * i - math.pi / 2
            rr = r if i % 2 == 0 else r * k
            pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
        d.polygon(pts, fill=(255, 255, 255, 255))

    star(n * 0.46, n * 0.52, n * 0.30)
    star(n * 0.74, n * 0.27, n * 0.12)
    return img


def app_icon_image(size):
    """Значок программы: скруглённый квадрат с градиентом и белой «искрой» чистоты."""
    return _app_icon_master().resize((size, size), RESAMPLE)


def set_app_icon(root):
    """Свой значок вместо пёрышка Tk — в заголовке, на панели задач и в Alt+Tab."""
    if IS_WIN:
        try:  # чтобы на панели задач был наш значок, а не значок python.exe
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PCCleaner.App")
        except Exception:
            pass
    if not HAS_PIL:
        return
    try:
        root._icons = [ImageTk.PhotoImage(app_icon_image(sz)) for sz in (16, 32, 48, 256)]
        root.iconphoto(True, *root._icons)
    except Exception:
        pass
