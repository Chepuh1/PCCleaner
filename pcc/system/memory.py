"""Процессы и очистка оперативной памяти (рабочие наборы)."""

import ctypes
import os
import time
from ctypes import wintypes

from pcc.config import IS_WIN, WIN
from pcc.engine.protect import _norm, _under
from pcc.system.monitor import memory_status
from pcc.winapi import INVALID_HANDLE, _k32, _psapi


# ───────────────────────── Очистка оперативной памяти ─────────────────────────
class _PE32(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]


# Критические процессы: их рабочий набор не трогаем никогда.
CRITICAL_PROCESSES = {
    "system", "system idle process", "registry", "memory compression", "secure system",
    "smss.exe", "csrss.exe", "wininit.exe", "winlogon.exe", "services.exe", "lsass.exe",
    "lsaiso.exe", "svchost.exe", "fontdrvhost.exe", "dwm.exe", "explorer.exe", "sihost.exe",
    "ctfmon.exe", "taskhostw.exe", "runtimebroker.exe", "shellexperiencehost.exe",
    "startmenuexperiencehost.exe", "searchhost.exe", "searchapp.exe", "searchindexer.exe",
    "textinputhost.exe", "audiodg.exe", "spoolsv.exe", "wudfhost.exe", "conhost.exe",
    "dllhost.exe", "taskmgr.exe", "msmpeng.exe", "nissrv.exe", "securityhealthservice.exe",
    "securityhealthsystray.exe", "mpdefendercoreservice.exe", "vmmem", "vmmemwsl",
    "easyanticheat.exe", "easyanticheat_eos.exe", "beservice.exe", "battleye.exe",
    "vgc.exe", "vgtray.exe", "faceitclient.exe", "ricochet.exe",
}


def list_processes():
    """[(pid, имя)] всех процессов."""
    if not IS_WIN:
        return []
    snap = _k32.CreateToolhelp32Snapshot(0x2, 0)
    if snap is None or snap == INVALID_HANDLE:
        return []
    out = []
    try:
        pe = _PE32()
        pe.dwSize = ctypes.sizeof(pe)
        ok = _k32.Process32FirstW(snap, ctypes.byref(pe))
        while ok:
            out.append((pe.th32ProcessID, pe.szExeFile))
            ok = _k32.Process32NextW(snap, ctypes.byref(pe))
    finally:
        _k32.CloseHandle(snap)
    return out


def process_image_path(h):
    buf = ctypes.create_unicode_buffer(1024)
    size = wintypes.DWORD(1024)
    if _k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
        return buf.value
    return ""


def enable_privilege(name):
    """Включает привилегию в токене процесса (нужны права администратора)."""
    try:
        adv = ctypes.WinDLL("advapi32", use_last_error=True)

        class LUID(ctypes.Structure):
            _fields_ = [("lo", wintypes.DWORD), ("hi", wintypes.LONG)]

        class LUID_ATTR(ctypes.Structure):
            _fields_ = [("Luid", LUID), ("Attributes", wintypes.DWORD)]

        class TOKEN_PRIV(ctypes.Structure):
            _fields_ = [("Count", wintypes.DWORD), ("Privileges", LUID_ATTR * 1)]

        adv.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                         ctypes.POINTER(wintypes.HANDLE)]
        adv.LookupPrivilegeValueW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR,
                                              ctypes.POINTER(LUID)]
        adv.AdjustTokenPrivileges.argtypes = [wintypes.HANDLE, wintypes.BOOL,
                                              ctypes.POINTER(TOKEN_PRIV), wintypes.DWORD,
                                              ctypes.c_void_p, ctypes.c_void_p]
        token = wintypes.HANDLE()
        if not adv.OpenProcessToken(_k32.GetCurrentProcess(), 0x28, ctypes.byref(token)):
            return False
        try:
            luid = LUID()
            if not adv.LookupPrivilegeValueW(None, name, ctypes.byref(luid)):
                return False
            tp = TOKEN_PRIV()
            tp.Count = 1
            tp.Privileges[0].Luid = luid
            tp.Privileges[0].Attributes = 2  # SE_PRIVILEGE_ENABLED
            ctypes.set_last_error(0)
            ok = adv.AdjustTokenPrivileges(token, False, ctypes.byref(tp), 0, None, None)
            return bool(ok) and ctypes.get_last_error() != 1300  # ERROR_NOT_ALL_ASSIGNED
        finally:
            _k32.CloseHandle(token)
    except Exception:
        return False


def purge_standby_list():
    """Сброс списка ожидания (кэш памяти Windows). Только администратор."""
    try:
        if not enable_privilege("SeProfileSingleProcessPrivilege"):
            return False
        cmd = ctypes.c_int(4)  # MemoryPurgeStandbyList
        status = ctypes.WinDLL("ntdll").NtSetSystemInformation(
            80, ctypes.byref(cmd), ctypes.sizeof(cmd))  # SystemMemoryListInformation
        return status == 0
    except Exception:
        return False


def clean_working_set(deep=False):
    """Освобождает рабочие наборы пользовательских процессов (память уходит в кэш Windows).
    Не затрагиваются: критические процессы, службы (сессия 0), чужие сессии, компоненты Windows,
    антивирус, античиты и сама программа."""
    res = {"trimmed": 0, "protected": 0, "denied": 0, "freed": 0, "deep": None}
    if not IS_WIN:
        return res
    before = memory_status()[2]
    me = os.getpid()
    my_sess = wintypes.DWORD(0)
    _k32.ProcessIdToSessionId(me, ctypes.byref(my_sess))
    win_dir = _norm(WIN)

    for pid, name in list_processes():
        if pid <= 4 or pid == me or name.lower() in CRITICAL_PROCESSES:
            res["protected"] += 1
            continue
        sess = wintypes.DWORD(0)
        if not _k32.ProcessIdToSessionId(pid, ctypes.byref(sess)) or sess.value != my_sess.value:
            res["protected"] += 1  # службы и процессы других сессий
            continue
        h = _k32.OpenProcess(0x0100 | 0x0400, False, pid)  # SET_QUOTA | QUERY_INFORMATION
        if not h:
            res["denied"] += 1
            continue
        try:
            path = process_image_path(h)
            if path and _under(_norm(path), win_dir):
                res["protected"] += 1  # компонент Windows
                continue
            if _psapi.EmptyWorkingSet(h):
                res["trimmed"] += 1
            else:
                res["denied"] += 1
        finally:
            _k32.CloseHandle(h)

    if deep:
        res["deep"] = purge_standby_list()
    time.sleep(0.5)
    res["freed"] = max(0, memory_status()[2] - before)
    return res
