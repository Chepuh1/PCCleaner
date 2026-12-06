"""Белый список: файлы и папки, которые программа никогда не удаляет."""

import os

from pcc.state import load_state, save_state


_WL_EXACT = frozenset()
_WL_PREFIX = ()


def _apply_whitelist(paths):
    global _WL_EXACT, _WL_PREFIX
    norm = [os.path.normcase(os.path.abspath(p)) for p in paths]
    _WL_EXACT = frozenset(norm)
    _WL_PREFIX = tuple(x.rstrip("\\/") + os.sep for x in norm)


def get_whitelist():
    return list(load_state().get("whitelist", []))


def set_whitelist(paths):
    paths = list(dict.fromkeys(os.path.normpath(p) for p in paths))
    st = load_state()
    st["whitelist"] = paths
    save_state(st)
    _apply_whitelist(paths)


def is_whitelisted(path):
    """True — файл или папка в белом списке (или лежит внутри папки из списка)."""
    if not _WL_EXACT:
        return False
    k = os.path.normcase(path)
    return k in _WL_EXACT or k.startswith(_WL_PREFIX)


_apply_whitelist(get_whitelist())
