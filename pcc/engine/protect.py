"""Защита системы: пути, которые нельзя трогать никогда."""

import ntpath as _np
import os
import sys

from pcc.config import FROZEN, WIN


# ───────────────────────── Защита системы ─────────────────────────


def _norm(p):
    return _np.normcase(_np.abspath(p))


def _under(p, root):
    return p == root or p.startswith(root.rstrip("\\") + "\\")


_PF = os.environ.get("ProgramFiles", r"C:\Program Files")
_PF86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
PROTECTED_ROOTS = [_norm(x) for x in dict.fromkeys([WIN, _PF, _PF86])]
SAFE_SYSTEM_SUBDIRS = [_norm(_np.join(WIN, "Temp")), _norm(_np.join(WIN, "Prefetch"))]
PROTECTED_TOP = {"boot", "efi", "recovery", "system volume information", "$recycle.bin"}
_MEI = getattr(sys, "_MEIPASS", None) if FROZEN else None
_SELF_DIR = _norm(_MEI) if _MEI else None


def is_protected_path(path, is_dir=False):
    """True — путь нельзя трогать: Windows, Program Files, загрузчик, корень диска."""
    p = _norm(path)
    if any(_under(p, ok) for ok in SAFE_SYSTEM_SUBDIRS):
        return False
    if any(_under(p, root) for root in PROTECTED_ROOTS):
        return True
    _drive, tail = _np.splitdrive(p)
    parts = [x for x in tail.split("\\") if x]
    if not parts:
        return True  # корень диска
    if parts[0] in PROTECTED_TOP:
        return True
    if not is_dir and len(parts) == 1:
        return True  # файл прямо в корне диска (pagefile.sys, hiberfil.sys…)
    return False


def is_self_path(path):
    """Распакованные файлы самого .exe (PyInstaller) удалять нельзя — программа сломается."""
    return bool(_SELF_DIR) and _under(_norm(path), _SELF_DIR)
