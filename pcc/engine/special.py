"""Особые файлы: поиск скрытых, системных и защищённых файлов для ручного выбора."""

import ctypes
import os

from pcc.config import IS_WIN
from pcc.engine.fileattrs import ATTR_HIDDEN, ATTR_READONLY, ATTR_SYSTEM, get_attrs
from pcc.engine.protect import is_protected_path
from pcc.engine.scan import walk_files
from pcc.i18n import T
from pcc.winapi import INVALID_HANDLE, _k32


# ───────────────────────── Особые файлы (ручной выбор) ─────────────────────────
def can_delete_status(path):
    """None — файл можно удалить; иначе код ошибки Windows (5 — нет прав, 32 — занят)."""
    if not IS_WIN:
        return None if os.access(path, os.W_OK) else 5
    # открываем с правом DELETE и общим доступом: так проверяются и права, и блокировка
    h = _k32.CreateFileW(path, 0x00010000, 7, None, 3, 0x00200000, None)
    if h is None or h == INVALID_HANDLE:
        return ctypes.get_last_error()
    _k32.CloseHandle(h)
    return None


def special_kinds(path, attrs=None):
    """Список причин, почему файл «особый». Пустой список — обычный файл."""
    a = get_attrs(path) if attrs is None else attrs
    kinds = []
    if a:
        if a & ATTR_HIDDEN:
            kinds.append(T("Скрытый"))
        if a & ATTR_SYSTEM:
            kinds.append(T("Системный"))
        if a & ATTR_READONLY:
            kinds.append(T("Только чтение"))
    err = can_delete_status(path)
    if err == 5 and not (a and a & ATTR_READONLY):
        kinds.append(T("Нужно разрешение"))
    if err in (32, 33) and kinds:
        kinds.append(T("занят"))
    return kinds


def iter_special_files(folders, limit=5000, stop=None):
    """Находит скрытые, системные, read-only и защищённые файлы: (путь, размер, причины)."""
    found = 0
    for base in folders:
        if not os.path.isdir(base) or is_protected_path(base, is_dir=True):
            continue
        for path, size, attrs in walk_files(os.path.abspath(base), True, stop):
            kinds = special_kinds(path, attrs)
            if not kinds:
                continue
            yield path, size, kinds
            found += 1
            if found >= limit:
                return
