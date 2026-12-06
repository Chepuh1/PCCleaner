"""Атрибуты файлов (скрытый, системный, только чтение) и захват прав."""

from pcc.config import IS_WIN
from pcc.winapi import _k32, run_hidden, sys_tool


# ───────────────────────── Права и атрибуты файлов ─────────────────────────
ATTR_READONLY = 0x1
ATTR_HIDDEN = 0x2
ATTR_SYSTEM = 0x4
ATTR_NORMAL = 0x80
ATTR_REPARSE = 0x400  # ссылки и junction — внутрь не заходим


def get_attrs(path):
    if not IS_WIN:
        return None
    a = _k32.GetFileAttributesW(path)
    return None if a == 0xFFFFFFFF else a


def set_attrs_normal(path):
    if IS_WIN:
        try:
            _k32.SetFileAttributesW(path, ATTR_NORMAL)
        except Exception:
            pass


def grant_access(path):
    """Берём файл во владение группы «Администраторы» и выдаём полный доступ."""
    run_hidden([sys_tool("takeown"), "/f", path, "/a"])
    run_hidden([sys_tool("icacls"), path, "/grant", "*S-1-5-32-544:F"])
