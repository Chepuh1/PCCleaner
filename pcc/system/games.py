"""Профили игр, поиск игр и выбор видеокарты для exe."""

import ctypes
import os
import re
from ctypes import wintypes

from pcc.compat import winreg
from pcc.config import IS_WIN, WIN
from pcc.engine.protect import _norm, _under
from pcc.state import load_state, save_state
from pcc.system.gamemode import DEFAULT_TWEAKS, GAME_LOCK
from pcc.system.memory import CRITICAL_PROCESSES, list_processes, process_image_path
from pcc.winapi import _k32


# ───────────────────────── Профили игр ─────────────────────────
# Хранятся в state.json → "games": {"auto": bool, "profiles": [...]}. Профиль:
#   exe — полный путь; name — название; auto — включать игровой режим при запуске;
#   tweaks — какие группы настроек менять; gpu — None (не трогать) / 0 / 1 / 2;
#   gpu_orig — как было в реестре до PCCleaner (возвращается при удалении профиля).

def get_games_cfg():
    g = load_state().get("games") or {}
    profiles = []
    for p in g.get("profiles") or []:
        if isinstance(p, dict) and p.get("exe"):
            p = dict(p)
            p.setdefault("name", guess_game_name(p["exe"]))
            p.setdefault("auto", True)
            tw = dict(DEFAULT_TWEAKS)
            tw.update(p.get("tweaks") or {})
            p["tweaks"] = tw
            p.setdefault("gpu", None)
            profiles.append(p)
    return {"auto": bool(g.get("auto", False)), "profiles": profiles}


def save_games_cfg(cfg):
    with GAME_LOCK:  # state.json пишут и поток автовключения, и интерфейс
        state = load_state()
        state["games"] = {"auto": bool(cfg.get("auto")), "profiles": cfg.get("profiles", [])}
        save_state(state)


_GENERIC_DIRS = {"bin", "bin64", "bin32", "win64", "win32", "x64", "x86", "binaries", "game",
                 "games", "retail", "release", "shipping", "client", "app", "launcher"}


def guess_game_name(path):
    """Название игры по пути к exe: папка Steam/Epic или осмысленная родительская папка."""
    p = os.path.normpath(path)
    if "\\.minecraft\\" in p.lower():
        return "Minecraft (Java)"
    m = re.search(r"\\steamapps\\common\\([^\\]+)", p, re.I) or \
        re.search(r"\\Epic Games\\([^\\]+)", p, re.I)
    if m:
        return m.group(1)
    stem = os.path.splitext(os.path.basename(p))[0]
    parts = p.split("\\")[:-1]
    for d in reversed(parts):
        dl = d.lower()
        if dl in _GENERIC_DIRS or dl.endswith(":") or dl in ("program files", "program files (x86)"):
            continue
        # «Stalker2-Win64-Shipping.exe» в «…\Stalker2\Binaries\Win64» → «Stalker2»
        return d
    return stem


def find_known_games():
    """Игры, которые Windows уже распознала (Xbox Game Bar и настройки графики):
    [(путь, название)] только для существующих exe."""
    if not IS_WIN or winreg is None:
        return []
    found = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"System\GameConfigStore\Children") as k:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(k, i)
                except OSError:
                    break
                i += 1
                try:
                    with winreg.OpenKey(k, sub) as sk:
                        exe = winreg.QueryValueEx(sk, "MatchedExeFullPath")[0]
                        found.append(str(exe))
                except OSError:
                    continue
    except OSError:
        pass
    for exe, raw in _gpu_values().items():
        if "appstatus" in raw.lower() or "gpupreference" in raw.lower():
            found.append(exe)
    out, seen, win_dir = [], set(), _norm(WIN)
    for exe in found:
        if not exe.lower().endswith(".exe") or not os.path.isfile(exe):
            continue
        key = _norm(exe)
        if key in seen or _under(key, win_dir):
            continue
        seen.add(key)
        out.append((os.path.normpath(exe), guess_game_name(exe)))
    out.sort(key=lambda x: x[1].lower())
    return out


def running_programs():
    """Запущенные пользовательские программы текущей сессии: [(путь, название)]."""
    if not IS_WIN:
        return []
    me = os.getpid()
    my_sess = wintypes.DWORD(0)
    _k32.ProcessIdToSessionId(me, ctypes.byref(my_sess))
    win_dir = _norm(WIN)
    out, seen = [], set()
    for pid, name in list_processes():
        if pid <= 4 or pid == me or name.lower() in CRITICAL_PROCESSES:
            continue
        sess = wintypes.DWORD(0)
        if not _k32.ProcessIdToSessionId(pid, ctypes.byref(sess)) or sess.value != my_sess.value:
            continue
        path = process_path(pid)
        if not path or not path.lower().endswith(".exe"):
            continue
        key = _norm(path)
        if key in seen or _under(key, win_dir):
            continue
        seen.add(key)
        out.append((path, guess_game_name(path)))
    out.sort(key=lambda x: x[1].lower())
    return out


def process_path(pid):
    """Полный путь к exe процесса ('' — нет доступа, например у защищённых античитом)."""
    h = _k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        return process_image_path(h)
    finally:
        _k32.CloseHandle(h)


# ───────────────────────── Видеокарта для игры ─────────────────────────
# Та же настройка, что «Параметры → Дисплей → Графика»: Windows хранит её для каждого exe
# в HKCU\Software\Microsoft\DirectX\UserGpuPreferences строкой вида «GpuPreference=2;».
# В той же строке Windows держит служебные пары (AppStatus=…) — их сохраняем.
GPU_PREF_KEY = r"Software\Microsoft\DirectX\UserGpuPreferences"
GPU_AUTO, GPU_SAVING, GPU_POWER = 0, 1, 2


def _gpu_values():
    out = {}
    if not IS_WIN or winreg is None:
        return out
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, GPU_PREF_KEY) as k:
            i = 0
            while True:
                try:
                    name, val, _t = winreg.EnumValue(k, i)
                except OSError:
                    break
                i += 1
                out[name] = str(val)
    except OSError:
        pass
    return out


def _gpu_read_raw(exe):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, GPU_PREF_KEY) as k:
            return str(winreg.QueryValueEx(k, exe)[0])
    except OSError:
        return None


def _gpu_write_raw(exe, raw):
    try:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, GPU_PREF_KEY, 0,
                                winreg.KEY_SET_VALUE) as k:
            if raw:
                winreg.SetValueEx(k, exe, 0, winreg.REG_SZ, raw)
            else:
                try:
                    winreg.DeleteValue(k, exe)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False


def _gpu_pairs(raw):
    pairs = []
    for part in (raw or "").split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            if k.strip():
                pairs.append([k.strip(), v.strip()])
    return pairs


def get_gpu_pref(exe):
    """0 — решает Windows, 1 — энергосбережение, 2 — высокая производительность, None — не задано."""
    for k, v in _gpu_pairs(_gpu_read_raw(exe)):
        if k.lower() == "gpupreference":
            try:
                return int(v)
            except ValueError:
                return None
    return None


def set_gpu_pref(exe, pref):
    """Задаёт видеокарту для exe (None — убрать настройку), остальные пары не трогает."""
    pairs = [p for p in _gpu_pairs(_gpu_read_raw(exe)) if p[0].lower() != "gpupreference"]
    if pref is not None:
        pairs.append(["GpuPreference", str(int(pref))])
    raw = "".join(f"{k}={v};" for k, v in pairs)
    return _gpu_write_raw(exe, raw or None)
