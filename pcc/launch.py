"""Запуск: отрыв от консоли и PyCharm, перезапуск без прав администратора."""

import ctypes
import os
import subprocess
import sys
import tempfile
from ctypes import wintypes

from pcc.config import FROZEN, IS_WIN, NO_WINDOW, WIN


# ───────────────────────── Запуск: отрываемся от консоли и IDE ─────────────────────────
def launched_from_pycharm():
    return bool(os.environ.get("PYCHARM_HOSTED"))


def pythonw_exe():
    exe = sys.executable
    if os.path.basename(exe).lower() == "python.exe":
        w = os.path.join(os.path.dirname(exe), "pythonw.exe")
        if os.path.exists(w):
            return w
    return exe


def self_command():
    """(программа, параметры) для повторного запуска самого себя."""
    if FROZEN:
        # Без этого новая копия .exe (PyInstaller --onefile) наследует временную папку
        # _MEI… текущей копии, а та удаляет её при выходе — новая падает с ошибкой
        # «cannot import name '_imagingtk'». Переменная велит распаковаться заново.
        os.environ["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        return sys.executable, "--detached"
    return pythonw_exe(), f'"{os.path.abspath(sys.argv[0])}" --detached'


def struct_bits():
    return ctypes.sizeof(ctypes.c_void_p) * 8


def launch_unelevated():
    """Запускает копию программы БЕЗ прав администратора. Просим Проводник открыть
    программу: он работает с обычными правами, и новая копия получает его права
    (и его переменные окружения — папка _MEI… у неё будет своя)."""
    explorer = os.path.join(WIN, "explorer.exe")
    if FROZEN:
        target = sys.executable
    else:  # запуск из исходников: Проводник не умеет передавать параметры — через .cmd
        target = os.path.join(tempfile.gettempdir(), "pccleaner_relaunch.cmd")
        with open(target, "w", encoding="utf-8") as f:
            f.write("@echo off\r\nchcp 65001 >nul\r\n"
                    f'start "" "{pythonw_exe()}" "{os.path.abspath(sys.argv[0])}" --detached\r\n')
    subprocess.Popen([explorer, target], creationflags=NO_WINDOW, close_fds=True)


def relaunch_detached():
    """Запускает копию без консоли и отдельно от PyCharm. True — если получилось."""
    exe, _ = self_command()
    script = os.path.abspath(sys.argv[0])
    args = [a for a in sys.argv[1:] if a != "--detached"] + ["--detached"]
    flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    for extra in (0x01000000, 0):    # сначала с отрывом от job-объекта PyCharm, потом без
        try:
            subprocess.Popen([exe, script] + args, creationflags=flags | extra,
                             close_fds=True, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             cwd=os.path.dirname(script) or None)
            return True
        except OSError:
            continue
    return False


def close_ide_windows():
    """Мягко закрывает окна PyCharm (сообщение WM_CLOSE — как крестик в углу окна)."""
    if not IS_WIN:
        return 0
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    H = wintypes.HWND
    user32.IsWindowVisible.argtypes = [H]
    user32.GetWindowThreadProcessId.argtypes = [H, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindow.argtypes = [H, wintypes.UINT]
    user32.GetWindow.restype = H
    user32.PostMessageW.argtypes = [H, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                               wintypes.LPWSTR,
                                               ctypes.POINTER(wintypes.DWORD)]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, H, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [enum_proc, wintypes.LPARAM]

    def process_name(pid):
        h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(1024)
            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                return os.path.basename(buf.value).lower()
        finally:
            k32.CloseHandle(h)
        return ""

    closed = []

    def callback(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, 4):  # GW_OWNER
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if process_name(pid.value).startswith("pycharm"):
                user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
                closed.append(hwnd)
        return True

    cb = enum_proc(callback)
    user32.EnumWindows(cb, 0)
    return len(closed)
