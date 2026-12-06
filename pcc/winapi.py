"""Общий доступ к WinAPI (kernel32, psapi) и запуск системных утилит без окна."""

import ctypes
import os
import subprocess
from ctypes import wintypes

from pcc.config import IS_WIN, NO_WINDOW


INVALID_HANDLE = ctypes.c_void_p(-1).value

_k32 = _psapi = None  # не Windows: функции, где они нужны, сначала проверяют IS_WIN
if IS_WIN:
    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _H, _D, _B = wintypes.HANDLE, wintypes.DWORD, wintypes.BOOL
    _k32.GetFileAttributesW.argtypes = [wintypes.LPCWSTR]
    _k32.GetFileAttributesW.restype = _D
    _k32.SetFileAttributesW.argtypes = [wintypes.LPCWSTR, _D]
    _k32.SetFileAttributesW.restype = _B
    _k32.CreateFileW.argtypes = [wintypes.LPCWSTR, _D, _D, ctypes.c_void_p, _D, _D, _H]
    _k32.CreateFileW.restype = _H
    _k32.CloseHandle.argtypes = [_H]
    _k32.OpenProcess.argtypes = [_D, _B, _D]
    _k32.OpenProcess.restype = _H
    _k32.GetCurrentProcess.restype = _H
    _k32.QueryFullProcessImageNameW.argtypes = [_H, _D, wintypes.LPWSTR,
                                                ctypes.POINTER(_D)]
    _k32.ProcessIdToSessionId.argtypes = [_D, ctypes.POINTER(_D)]
    _k32.CreateToolhelp32Snapshot.argtypes = [_D, _D]
    _k32.CreateToolhelp32Snapshot.restype = _H
    _k32.Process32FirstW.argtypes = [_H, ctypes.c_void_p]
    _k32.Process32FirstW.restype = _B
    _k32.Process32NextW.argtypes = [_H, ctypes.c_void_p]
    _k32.Process32NextW.restype = _B
    _k32.GlobalMemoryStatusEx.argtypes = [ctypes.c_void_p]
    _k32.GlobalMemoryStatusEx.restype = _B
    _k32.GetSystemTimes.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    _k32.GetSystemTimes.restype = _B
    _k32.WaitForSingleObject.argtypes = [_H, _D]
    _k32.WaitForSingleObject.restype = _D
    _psapi = ctypes.WinDLL("psapi", use_last_error=True)
    _psapi.EmptyWorkingSet.argtypes = [_H]
    _psapi.EmptyWorkingSet.restype = _B


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def sys_dir():
    """Папка System32. 32-битный процесс на 64-битной Windows → Sysnative."""
    root = os.environ.get("SystemRoot", r"C:\Windows")
    if IS_WIN and ctypes.sizeof(ctypes.c_void_p) == 4:
        p = os.path.join(root, "Sysnative")
        if os.path.exists(p):
            return p
    return os.path.join(root, "System32")


def sys_tool(name):
    return os.path.join(sys_dir(), name + ".exe")


def run_hidden(cmd, timeout=25, encoding=None):
    try:
        kw = dict(capture_output=True, text=True, errors="ignore",
                  timeout=timeout, creationflags=NO_WINDOW)
        if encoding:
            kw["encoding"] = encoding
        return subprocess.run(cmd, **kw)
    except Exception:
        return None
