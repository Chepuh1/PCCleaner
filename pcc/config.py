"""Общие настройки: платформа, режим запуска, название и версия программы."""

import os
import sys


WIN = os.environ.get("SystemRoot", r"C:\Windows")


IS_WIN = sys.platform == "win32"
NO_WINDOW = 0x08000000 if IS_WIN else 0
FROZEN = bool(getattr(sys, "frozen", False))  # запущено как .exe

# Закрывать PyCharm после запуска (только если программу запустили из PyCharm).
# Окно закрывается «мягко», как крестиком. Поставьте True, чтобы включить.
AUTO_CLOSE_IDE = False

APP_NAME = "PCCleaner"  # название программы — одинаковое на всех языках
APP_VERSION = "0.11.1"
# Контакты для обратной связи (раздел «О приложении»): (подпись, ник/адрес, ссылка).
SOCIAL_LINKS = [
    ("✈  Telegram", "@vitaliydyadya", "https://t.me/vitaliydyadya"),
    ("📷  Instagram", "@cheeb15", "https://www.instagram.com/cheeb15/"),
    ("✉  E-mail", "dimaborovkov68@gmail.com", "mailto:dimaborovkov68@gmail.com"),
    ("</>  GitHub", "Chepuh1/PCCleaner", "https://github.com/Chepuh1/PCCleaner"),
]
