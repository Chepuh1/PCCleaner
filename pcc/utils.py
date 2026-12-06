"""Небольшие вспомогательные функции: цвета, сглаживание анимаций, форматирование."""

import math
import re

from pcc.i18n import T


# ───────────────────────── Вспомогательные функции ─────────────────────────
def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def blend(c1, c2, t):
    """Смешивает два цвета (t от 0 до 1)."""
    t = max(0.0, min(1.0, t))
    a, b = hex_to_rgb(c1), hex_to_rgb(c2)
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def approach(cur, target, dt, rate=12.0, eps=0.5):
    """Плавное приближение значения к цели (не зависит от частоты кадров)."""
    if abs(target - cur) <= eps:
        return target
    return cur + (target - cur) * (1.0 - math.exp(-rate * max(dt, 0.001)))


def fmt_size(n: float) -> str:
    for unit in (T("Б"), T("КБ"), T("МБ"), T("ГБ"), T("ТБ")):
        if n < 1024 or unit == T("ТБ"):
            return f"{n:.0f} {unit}" if unit == T("Б") else f"{n:.1f} {unit}"
        n /= 1024


def fmt_gb(n):
    return T('{0:.1f} ГБ').format(n / 1024 ** 3)


_CTRL_CHARS = re.compile(r"[\x00-\x1f\x7f-\x9f]+")


def clean_text(s):
    """Приводит строку к безопасному для вывода виду: без управляющих символов,
    лишних пробелов и символов вне BMP (их Tk может не отобразить)."""
    s = _CTRL_CHARS.sub(" ", str(s))
    s = "".join(ch for ch in s if ord(ch) <= 0xFFFF)
    return re.sub(r"\s{2,}", " ", s).strip()
