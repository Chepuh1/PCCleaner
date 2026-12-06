"""Темы оформления, цвета, шрифты и масштаб под DPI.

Цвета переназначаются при смене темы, поэтому в других модулях они читаются через модуль: th.BG, th.TEXT…"""

import ctypes
import json
import os

from pcc.config import IS_WIN
from pcc.engine.categories import CATEGORIES
from pcc.utils import blend


# ───────────────────────── Темы оформления, цвета и шрифты ─────────────────────────
# Порядок цветов в палитре:
#   фон, карточка, наведение, наведение-2, текст, приглушённый текст,
#   акцент, акцент-наведение, зелёный, зелёный-наведение, жёлтый, красный, красный-наведение,
#   текст на акцентных кнопках, недоступный элемент, ползунок выкл., дорожка выкл.,
#   рамка флажка, выделение в таблице, отмеченная строка, пункт меню, разделитель строк,
#   и 4 доп. цвета диаграммы (розовый, бирюзовый, фиолетовый, оранжевый).
_PALETTE_KEYS = ("bg", "card", "card_hover", "card_hover2", "text", "muted",
                 "accent", "accent_hover", "green", "green_hover", "amber", "red", "red_hover",
                 "on_accent", "disabled", "knob_off", "track_off",
                 "check_outline", "selected", "row_checked", "menu_on", "separator",
                 "pink", "cyan", "violet", "orange")


def _palette(title, dark, *colors):
    assert len(colors) == len(_PALETTE_KEYS)
    return dict(zip(_PALETTE_KEYS, colors), title=title, dark=dark)


THEMES = {
    "classic": _palette(
        "Стандартная", True,
        "#12141c", "#1c1f2b", "#2a2f42", "#383e57", "#e8eaf2", "#8b90a5",
        "#6c8cff", "#8aa3ff", "#4ade80", "#6ee7a0", "#fbbf24", "#f87171", "#fca5a5",
        "#0b0d14", "#2a2e3f", "#555a70", "#3a3f55",
        "#4a5070", "#2f3650", "#26304f", "#232a44", "#232738",
        "#f472b6", "#22d3ee", "#a78bfa", "#fb923c"),
    "graphene": _palette(
        "Графит", True,
        "#171717", "#212121", "#2e2e2e", "#3c3c3c", "#ececec", "#a0a0a0",
        "#7cacf8", "#a3c4fa", "#81c995", "#a8dab5", "#fdd663", "#f28b82", "#f6aea9",
        "#0f0f0f", "#2b2b2b", "#6b6b6b", "#3d3d3d",
        "#5c5c5c", "#2c3a4f", "#243246", "#263345", "#2a2a2a",
        "#ff8bcb", "#78d9ec", "#c58af9", "#fcad70"),
    "nord": _palette(
        "Nord", True,
        "#242933", "#2e3440", "#3b4252", "#434c5e", "#eceff4", "#8f99ad",
        "#88c0d0", "#a3d3e0", "#a3be8c", "#b8d0a4", "#ebcb8b", "#bf616a", "#d08a91",
        "#1d222b", "#353b48", "#616e88", "#434c5e",
        "#4c566a", "#3b4a5c", "#334050", "#354152", "#363d4a",
        "#b48ead", "#8fbcbb", "#81a1c1", "#d08770"),
    "light": _palette(
        "Светлая", False,
        "#eef0f5", "#ffffff", "#e6e9f2", "#d7dbe8", "#1c2030", "#6a7086",
        "#4c6ef5", "#6b86f7", "#22a55a", "#3cbf73", "#d98a06", "#e5484d", "#f07a7e",
        "#ffffff", "#e3e6ee", "#ffffff", "#c9cfdd",
        "#aab1c4", "#dfe6ff", "#e4eaff", "#e8edff", "#eceef4",
        "#e2479b", "#0ea5c6", "#8b5cf6", "#f97316"),
    "amber": _palette(
        "Графит и янтарь", True,
        "#141312", "#1f1d1b", "#2c2926", "#3a3632", "#f2ede6", "#a39a8f",
        "#ff9f43", "#ffb76b", "#7bd88f", "#9be3a9", "#ffd166", "#ff6b6b", "#ff9b9b",
        "#1a1209", "#2a2724", "#6f675e", "#3f3a35",
        "#5a534b", "#3a2f22", "#33291d", "#352a1e", "#2a2724",
        "#ff7eb6", "#5ccfe6", "#c3a6ff", "#f4a261"),
}


def _saved_theme():
    """Тема из настроек. Читается до всего остального: цвета нужны уже при загрузке модуля."""
    try:
        path = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")),
                            "PCCleaner", "state.json")
        with open(path, "r", encoding="utf-8") as f:
            name = json.load(f).get("theme")
        return name if name in THEMES else "classic"
    except Exception:
        return "classic"


def apply_theme(name):
    """Делает тему текущей: переписывает глобальные цвета. Уже созданные виджеты не
    меняются — после смены темы интерфейс перестраивается (CleanerApp.rebuild_ui)."""
    global THEME, THEME_DARK, BG, CARD, CARD_HOVER, CARD_HOVER2, TEXT, MUTED, ACCENT, \
        ACCENT_HOVER, GREEN, GREEN_HOVER, AMBER, RED, RED_HOVER, DARK, DISABLED, KNOB_OFF, \
        TRACK_OFF, CHECK_OUTLINE, SELECTED, ROW_CHECKED, MENU_ON, SEPARATOR, CHART_COLORS, \
        COLORS, BORDER_ACTIVE, BORDER_INACTIVE
    THEME = name if name in THEMES else "classic"
    p = THEMES[THEME]
    THEME_DARK = p["dark"]          # тёмный заголовок окна Windows
    BG, CARD, CARD_HOVER, CARD_HOVER2 = p["bg"], p["card"], p["card_hover"], p["card_hover2"]
    TEXT, MUTED, ACCENT, ACCENT_HOVER = p["text"], p["muted"], p["accent"], p["accent_hover"]
    GREEN, GREEN_HOVER, AMBER = p["green"], p["green_hover"], p["amber"]
    RED, RED_HOVER = p["red"], p["red_hover"]
    DARK = p["on_accent"]           # текст на акцентных (цветных) кнопках
    DISABLED, KNOB_OFF, TRACK_OFF = p["disabled"], p["knob_off"], p["track_off"]
    CHECK_OUTLINE, SELECTED, ROW_CHECKED = p["check_outline"], p["selected"], p["row_checked"]
    MENU_ON, SEPARATOR = p["menu_on"], p["separator"]
    CHART_COLORS = [ACCENT, GREEN, AMBER, p["pink"], p["cyan"], p["violet"], p["orange"], RED]
    BORDER_ACTIVE, BORDER_INACTIVE = ACCENT, CARD_HOVER  # рамка активного/неактивного окна
    COLORS = dict(zip(CATEGORIES, CHART_COLORS))


apply_theme(_saved_theme())
FONT = "Segoe UI"
FONT_SEMI = "Segoe UI Semibold"  # уточняется при запуске, если шрифта нет

UI_SCALE = 1.0


def S(n):
    """Масштабирование пикселей под DPI экрана (чёткость на 4K и ноутбуках)."""
    return int(round(n * UI_SCALE))


def enable_hidpi():
    """Включаем поддержку высокого DPI — текст перестаёт быть размытым."""
    if not IS_WIN:
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def load_color(p):
    """Цвет индикатора: зелёный → жёлтый → красный."""
    if p < 60:
        return blend(GREEN, AMBER, p / 60)
    return blend(AMBER, RED, (p - 60) / 40)
