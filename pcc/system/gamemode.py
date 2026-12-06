"""Игровой режим: схема питания, Game Mode, визуальные эффекты — с откатом."""

import ctypes
import re
import threading
from ctypes import wintypes

from pcc.compat import winreg
from pcc.config import IS_WIN
from pcc.i18n import T
from pcc.state import load_state, save_state
from pcc.winapi import run_hidden, sys_tool


# ───────────────────────── Игровой режим ─────────────────────────

GUID_RE = re.compile(r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}")
ULTIMATE_GUID = "e9a42b02-d5df-448d-aa00-03f14749eb61"  # Максимальная производительность
HIGH_GUID = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"      # Высокая производительность

# (раздел, ключ, параметр, значение)
REG_TWEAKS = [
    ("HKCU", r"Software\Microsoft\GameBar", "AutoGameModeEnabled", 1),
    ("HKCU", r"Software\Microsoft\GameBar", "AllowAutoGameMode", 1),
    ("HKCU", r"System\GameConfigStore", "GameDVR_Enabled", 0),
    ("HKCU", r"Software\Microsoft\Windows\CurrentVersion\GameDVR", "AppCaptureEnabled", 0),
    ("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "EnableTransparency", 0),
    ("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects", "VisualFXSetting", 2),
    ("HKLM", r"SYSTEM\CurrentControlSet\Control\Power\PowerThrottling", "PowerThrottlingOff", 1),
]


def get_active_scheme():
    r = run_hidden([sys_tool("powercfg"), "/getactivescheme"])
    m = GUID_RE.search(r.stdout) if r else None
    return m.group(0) if m else None


def ensure_perf_scheme(state):
    """Находит или создаёт схему питания «максимальная производительность»."""
    saved = state.get("perf_scheme")
    r = run_hidden([sys_tool("powercfg"), "/list"])
    listing = (r.stdout if r else "").lower()
    if saved and saved.lower() in listing:
        return saved
    for src in (ULTIMATE_GUID, HIGH_GUID):
        r = run_hidden([sys_tool("powercfg"), "-duplicatescheme", src])
        m = GUID_RE.search(r.stdout) if r and r.returncode == 0 else None
        if m:
            guid = m.group(0)
            run_hidden([sys_tool("powercfg"), "/changename", guid, "PCCleaner Max Performance"])
            return guid
    return None


def _spi():
    f = ctypes.windll.user32.SystemParametersInfoW
    f.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
    f.restype = wintypes.BOOL
    return f


def get_client_anim():
    try:
        v = wintypes.BOOL()
        ok = _spi()(0x1042, 0, ctypes.byref(v), 0)  # SPI_GETCLIENTAREAANIMATION
        return bool(v.value) if ok else None
    except Exception:
        return None


def set_client_anim(on):
    try:
        _spi()(0x1043, 0, ctypes.c_void_p(1 if on else 0), 3)  # SPI_SETCLIENTAREAANIMATION
    except Exception:
        pass


# Группы настроек игрового режима — их можно включать по отдельности в профиле игры.
TWEAK_KEYS = ("power", "gamebar", "visual", "throttle")
DEFAULT_TWEAKS = {k: True for k in TWEAK_KEYS}
_TWEAK_GROUP = {
    "AutoGameModeEnabled": "gamebar", "AllowAutoGameMode": "gamebar",
    "GameDVR_Enabled": "gamebar", "AppCaptureEnabled": "gamebar",
    "EnableTransparency": "visual", "VisualFXSetting": "visual",
    "PowerThrottlingOff": "throttle",
}
# Одно включение/выключение за раз: кнопка и автовключение работают из разных потоков.
GAME_LOCK = threading.RLock()


def reg_apply(admin, groups=None):
    saved, skipped = [], 0
    hives = {"HKCU": winreg.HKEY_CURRENT_USER, "HKLM": winreg.HKEY_LOCAL_MACHINE}
    for hive, path, name, value in REG_TWEAKS:
        if groups is not None and _TWEAK_GROUP.get(name) not in groups:
            continue
        if hive == "HKLM" and not admin:
            skipped += 1
            continue
        try:
            with winreg.CreateKeyEx(hives[hive], path, 0,
                                    winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
                try:
                    old, typ = winreg.QueryValueEx(k, name)
                except FileNotFoundError:
                    old, typ = None, None
                winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, value)
            saved.append([hive, path, name, old, typ])
        except OSError:
            skipped += 1
    return saved, skipped


def reg_restore(saved):
    hives = {"HKCU": winreg.HKEY_CURRENT_USER, "HKLM": winreg.HKEY_LOCAL_MACHINE}
    for hive, path, name, old, typ in saved:
        try:
            with winreg.OpenKey(hives[hive], path, 0, winreg.KEY_SET_VALUE) as k:
                if old is None:
                    try:
                        winreg.DeleteValue(k, name)
                    except FileNotFoundError:
                        pass
                else:
                    winreg.SetValueEx(k, name, 0, typ, old)
        except OSError:
            pass


def game_mode_on(admin, tweaks=None, auto=None):
    """Включает игровой режим. tweaks — какие группы настроек менять (по умолчанию все),
    auto — путь к exe игры, если режим включён автоматически (тогда он сам выключится,
    когда игра закроется)."""
    if not IS_WIN or winreg is None:
        return False, [T("Игровой режим доступен только в Windows.")]
    tw = dict(DEFAULT_TWEAKS)
    tw.update({k: bool(v) for k, v in (tweaks or {}).items() if k in tw})
    with GAME_LOCK:
        state = load_state()
        if state.get("game"):
            return True, [T("Игровой режим уже включён.")]

        lines = []
        saved = {"scheme": get_active_scheme(), "anim": None, "reg": [],
                 "tweaks": tw, "auto": auto}

        guid = state.get("perf_scheme")
        if tw["power"]:
            guid = ensure_perf_scheme(state)
            if guid:
                r = run_hidden([sys_tool("powercfg"), "/setactive", guid])
                if r and r.returncode == 0:
                    lines.append(T("✔ Схема питания: максимальная производительность"))
                else:
                    lines.append(T("✖ Не удалось переключить схему питания"))
            else:
                lines.append(T("✖ Схема максимальной производительности недоступна на этом ПК"))

        groups = {g for g in ("gamebar", "visual", "throttle") if tw[g]}
        reg_saved, _skipped = reg_apply(admin, groups)
        saved["reg"] = reg_saved
        names = {x[2] for x in reg_saved}
        if names & {"GameDVR_Enabled", "AppCaptureEnabled"}:
            lines.append(T("✔ Игровой режим Windows включён, фоновая запись игр отключена"))
        if names & {"EnableTransparency", "VisualFXSetting"}:
            lines.append(T("✔ Прозрачность и эффекты переведены в режим производительности"))
        if tw["throttle"]:
            if admin and "PowerThrottlingOff" in names:
                lines.append(T("✔ Отключено энергосбережение процессов (Power Throttling)"))
            elif not admin:
                lines.append(T("• Power Throttling не изменён — нужны права администратора"))

        if tw["visual"]:
            saved["anim"] = get_client_anim()
            set_client_anim(False)
            lines.append(T("✔ Анимации окон отключены"))
            lines.append("")
            lines.append(T("Часть визуальных эффектов применится после перезахода в Windows."))

        state["perf_scheme"] = guid
        state["game"] = saved
        save_state(state)
        return True, lines


def game_mode_off():
    if not IS_WIN or winreg is None:
        return False, [T("Игровой режим доступен только в Windows.")]
    with GAME_LOCK:
        state = load_state()
        saved = state.get("game")
        if not saved:
            return True, [T("Игровой режим не был включён.")]

        if saved.get("tweaks", {}).get("power", True):  # старые записи — без «tweaks»
            prev = saved.get("scheme")
            ok = False
            if prev:
                r = run_hidden([sys_tool("powercfg"), "/setactive", prev])
                ok = bool(r and r.returncode == 0)
            if not ok:
                run_hidden([sys_tool("powercfg"), "/setactive", "SCHEME_BALANCED"])
        reg_restore(saved.get("reg", []))
        if saved.get("anim") is not None:
            set_client_anim(saved["anim"])

        state.pop("game", None)
        save_state(state)
        return True, [T("✔ Схема питания, реестр и анимации возвращены как было.")]


def game_mode_state():
    """Сохранённое состояние игрового режима (или None, если он выключен)."""
    return load_state().get("game")
