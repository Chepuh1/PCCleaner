"""Категории очистки: что и где чистим."""

import os
import tempfile

from pcc.config import WIN


# ───────────────────────── Что чистим ─────────────────────────
LOCAL = os.environ.get("LOCALAPPDATA", "")


def _p(*parts):
    return os.path.join(*parts)


# Названия и описания — по-русски; перевод через T() при показе (язык меняется на лету).
CATEGORIES = {
    "user_temp": {
        "title": "Временные файлы пользователя",
        "desc": "Папка %TEMP% — мусор от программ и установщиков",
        "paths": [tempfile.gettempdir()],
    },
    "win_temp": {
        "title": "Временные файлы Windows",
        "desc": r"C:\Windows\Temp",
        "paths": [_p(WIN, "Temp")],
        "admin": True,
    },
    "prefetch": {
        "title": "Prefetch",
        "desc": "Кэш ускорения запуска программ — очистка замедлит их запуск",
        "paths": [_p(WIN, "Prefetch")],
        "admin": True,
        # Windows сама ограничивает размер Prefetch, а после очистки программы
        # запускаются медленнее, пока кэш не наберётся заново. Поэтому — только вручную.
        "default_off": True,
    },
    "thumbs": {
        "title": "Кэш миниатюр и значков",
        "desc": "thumbcache / iconcache проводника",
        "paths": [_p(LOCAL, "Microsoft", "Windows", "Explorer")],
        "match": lambda n: n.lower().startswith(("thumbcache", "iconcache")),
        "hidden_ok": True,
    },
    "crash": {
        "title": "Дампы сбоев",
        "desc": "Файлы отчётов об ошибках приложений",
        "paths": [_p(LOCAL, "CrashDumps")],
    },
    "chrome": {
        "title": "Кэш Google Chrome",
        "desc": "Закройте браузер перед очисткой",
        "paths": [
            _p(LOCAL, "Google", "Chrome", "User Data", "Default", "Cache"),
            _p(LOCAL, "Google", "Chrome", "User Data", "Default", "Code Cache"),
        ],
    },
    "edge": {
        "title": "Кэш Microsoft Edge",
        "desc": "Закройте браузер перед очисткой",
        "paths": [
            _p(LOCAL, "Microsoft", "Edge", "User Data", "Default", "Cache"),
            _p(LOCAL, "Microsoft", "Edge", "User Data", "Default", "Code Cache"),
        ],
    },
    "recycle": {
        "title": "Корзина",
        "desc": "Удалённые файлы будут стёрты безвозвратно",
        "paths": [],
        "special": "recycle",
    },
}
