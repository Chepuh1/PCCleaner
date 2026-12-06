"""Автозагрузка: программы, которые Windows запускает при входе в систему.

Источники — те же, что в Диспетчере задач, и немного больше:
  • реестр Run: текущий пользователь (HKCU), все пользователи (HKLM) и 32-битные
    программы (WOW6432Node — Диспетчер задач их тоже учитывает, но не все утилиты);
  • папки «Автозагрузка» пользователя и общая;
  • задачи автозапуска приложений Microsoft Store (StartupTask).

Отключение — как в Диспетчере задач: запись не удаляется, Windows просто не запускает её
(ключи StartupApproved; у приложений Store — значение State). Всё обратимо, и Диспетчер
задач показывает то же состояние."""

import ctypes
import os
import struct
import sys
import time
from ctypes import wintypes

from pcc.compat import winreg
from pcc.config import FROZEN, IS_WIN, WIN
from pcc.launch import pythonw_exe
from pcc.log import get_log
from pcc.system.programs import pretty_package_name, split_command
from pcc.utils import clean_text

log = get_log(__name__)

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN32 = r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved"
STORE_TASKS = (r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion"
               r"\AppModel\SystemAppData")
APPX_REPO = (r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion"
             r"\AppModel\Repository\Packages")
SELF_NAME = "PCCleaner"  # имя нашей записи в HKCU\…\Run

# Состояние задачи автозапуска Store: 0 — выключена (ни разу не включали), 1 — выключена
# пользователем, 2 — включена, 3 — выключена политикой, 4 — включена политикой.
STORE_ON, STORE_OFF_USER = 2, 1
STORE_POLICY = (3, 4)


def _hives():
    return {"HKCU": winreg.HKEY_CURRENT_USER, "HKLM": winreg.HKEY_LOCAL_MACHINE}


def _run_sources():
    """(код, куст, ключ Run, подраздел StartupApproved, нужен администратор)."""
    return [("run_user", "HKCU", RUN, "Run", False),
            ("run_machine", "HKLM", RUN, "Run", True),
            ("run_machine32", "HKLM", RUN32, "Run32", True)]


def _folder_sources():
    appdata = os.environ.get("APPDATA", "")
    progdata = os.environ.get("ProgramData", r"C:\ProgramData")
    tail = os.path.join("Microsoft", "Windows", "Start Menu", "Programs", "Startup")
    return [("folder_user", os.path.join(appdata, tail), "HKCU", False),
            ("folder_common", os.path.join(progdata, tail), "HKLM", True)]


# ───────────────────────── StartupApproved: включено или нет ─────────────────────────
# Значение REG_BINARY из 12 байт: первый байт чётный (02, 06) — включено, нечётный
# (03, 07) — отключено; байты 4–11 — время отключения (FILETIME). Нет значения — включено.

def approved_enabled(data):
    return not data or not (data[0] & 1)


def approved_value(enabled, now=None):
    if enabled:
        return b"\x02" + b"\x00" * 11
    ft = int(((time.time() if now is None else now) + 11644473600) * 10_000_000)
    return b"\x03\x00\x00\x00" + struct.pack("<Q", ft)


def _read_approved(hive, sub):
    out = {}
    try:
        with winreg.OpenKey(_hives()[hive], APPROVED + "\\" + sub) as k:
            i = 0
            while True:
                try:
                    name, data, _t = winreg.EnumValue(k, i)
                except OSError:
                    break
                i += 1
                if isinstance(data, (bytes, bytearray)):
                    out[name.lower()] = bytes(data)
    except OSError:
        pass
    return out


def _write_approved(hive, sub, name, enabled):
    with winreg.CreateKeyEx(_hives()[hive], APPROVED + "\\" + sub, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, name, 0, winreg.REG_BINARY, approved_value(enabled))


# ───────────────────────── Сведения о файле ─────────────────────────
_VERSION_CACHE = {}


def file_version_strings(path):
    """{'CompanyName': …, 'FileDescription': …} из ресурсов exe (как в «Свойствах» файла)."""
    if not IS_WIN or not path:
        return {}
    key = os.path.normcase(path)
    if key in _VERSION_CACHE:
        return _VERSION_CACHE[key]
    out = {}
    try:
        ver = ctypes.WinDLL("version")
        size = ver.GetFileVersionInfoSizeW(path, None)
        if size:
            buf = ctypes.create_string_buffer(size)
            if ver.GetFileVersionInfoW(path, 0, size, buf):
                ptr, ln = ctypes.c_void_p(), wintypes.UINT()
                langs = []
                if ver.VerQueryValueW(buf, r"\VarFileInfo\Translation", ctypes.byref(ptr),
                                      ctypes.byref(ln)) and ln.value >= 4:
                    raw = ctypes.string_at(ptr, ln.value)
                    langs = [struct.unpack_from("<HH", raw, i) for i in range(0, len(raw) - 3, 4)]
                langs += [(0x0409, 0x04B0), (0x0409, 0x04E4), (0x0419, 0x04B0)]
                for field in ("CompanyName", "FileDescription", "ProductName"):
                    for lang, cp in langs:
                        q = rf"\StringFileInfo\{lang:04x}{cp:04x}\{field}"
                        if ver.VerQueryValueW(buf, q, ctypes.byref(ptr), ctypes.byref(ln)) \
                                and ln.value > 1:
                            val = clean_text(ctypes.wstring_at(ptr, ln.value - 1))
                            if val:
                                out[field] = val
                                break
    except (OSError, ValueError):
        log.debug("Сведения о версии не прочитаны: %s", path, exc_info=True)
    _VERSION_CACHE[key] = out
    return out


def parse_lnk(data, lnk_dir=""):
    """Ярлык .lnk (формат MS-SHLLINK) → (путь к программе, параметры). Без COM."""
    try:
        if len(data) < 0x4C or struct.unpack_from("<I", data, 0)[0] != 0x4C:
            return "", ""
        flags = struct.unpack_from("<I", data, 0x14)[0]
        unicode = bool(flags & 0x80)
        pos = 0x4C
        if flags & 0x01:  # LinkTargetIDList
            pos += 2 + struct.unpack_from("<H", data, pos)[0]
        target = ""
        if flags & 0x02:  # LinkInfo
            info = pos
            size, hdr, lflags, _vol, base_off, _net, suffix_off = struct.unpack_from("<7I", data, info)

            def cstr(off, wide):
                if wide:
                    end = off
                    while data[end:end + 2] != b"\x00\x00":
                        end += 2
                    return data[off:end].decode("utf-16-le", "replace")
                end = data.index(b"\x00", off)
                return data[off:end].decode("mbcs" if IS_WIN else "latin-1", "replace")

            if lflags & 0x01:
                if hdr >= 0x24:
                    ub, us = struct.unpack_from("<2I", data, info + 28)
                    target = cstr(info + ub, True) + (cstr(info + us, True) if us else "")
                else:
                    target = cstr(info + base_off, False) + cstr(info + suffix_off, False)
            pos += size
        strings = []
        for bit in (0x04, 0x08, 0x10, 0x20):  # имя, относительный путь, папка, параметры
            if flags & bit:
                n = struct.unpack_from("<H", data, pos)[0]
                pos += 2
                ln = n * 2 if unicode else n
                raw = data[pos:pos + ln]
                strings.append(raw.decode("utf-16-le" if unicode else "mbcs" if IS_WIN else "latin-1",
                                          "replace"))
                pos += ln
            else:
                strings.append("")
        _name, rel, _wd, args = strings
        if not target and rel:
            target = os.path.normpath(os.path.join(lnk_dir, rel))
        return target, args
    except (struct.error, ValueError, IndexError):
        return "", ""


def _describe(item):
    """Дополняет запись: путь к exe, есть ли файл, издатель, понятное название."""
    exe = os.path.expandvars(item.get("exe") or "")
    if exe and not os.path.isabs(exe):
        for d in [os.path.join(WIN, "System32"), WIN]:
            cand = os.path.join(d, exe if exe.lower().endswith(".exe") else exe + ".exe")
            if os.path.isfile(cand):
                exe = cand
                break
    item["exe"] = exe
    item["exists"] = bool(exe) and os.path.isfile(exe)
    info = file_version_strings(exe) if item["exists"] else {}
    item["publisher"] = info.get("CompanyName", "")
    desc = info.get("FileDescription") or info.get("ProductName") or ""
    # Название: описание из exe понятнее имени записи («com.squirrel.Teams» → «Microsoft Teams»),
    # но короткое имя записи часто лучше бессодержательного описания («Launcher»).
    entry = item["entry"]
    good = (3 < len(desc) <= 40 and not desc.endswith(".")  # не фраза-описание
            and desc.lower() not in ("launcher", "application", "app"))
    if good:
        item["name"] = desc
    else:
        item["name"] = os.path.splitext(entry)[0] if item["source"].startswith("folder") else entry
    win = os.path.normcase(WIN) + os.sep
    item["system"] = item["exists"] and os.path.normcase(exe).startswith(win)
    return item


# ───────────────────────── Список ─────────────────────────
def list_startup_items(store_names=None):
    """Все элементы автозагрузки. store_names: {семейство пакета: (название, папка, издатель)} —
    сведения о приложениях Store (необязательно)."""
    if not IS_WIN or winreg is None:
        return []
    items = []
    hives = _hives()
    for code, hive, path, sub, admin in _run_sources():
        approved = _read_approved(hive, sub)
        try:
            with winreg.OpenKey(hives[hive], path) as k:
                i = 0
                while True:
                    try:
                        name, cmd, _t = winreg.EnumValue(k, i)
                    except OSError:
                        break
                    i += 1
                    if not name or not isinstance(cmd, str):
                        continue
                    if code == "run_user" and name == SELF_NAME:
                        continue  # наша запись — у неё свой переключатель
                    exe, args = split_command(cmd)
                    items.append(_describe({
                        "key": f"{code}:{name}", "source": code, "entry": name, "command": cmd,
                        "exe": exe, "args": args, "admin": admin,
                        "enabled": approved_enabled(approved.get(name.lower())),
                        "approved": (hive, sub, name), "store": None, "location": "",
                    }))
        except OSError:
            continue
    for code, folder, hive, admin in _folder_sources():
        approved = _read_approved(hive, "StartupFolder")
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        for fn in names:
            full = os.path.join(folder, fn)
            if fn.lower() == "desktop.ini" or not os.path.isfile(full):
                continue
            exe, args = full, ""
            if fn.lower().endswith(".lnk"):
                try:
                    with open(full, "rb") as f:
                        exe, args = parse_lnk(f.read(), folder)
                except OSError:
                    exe, args = "", ""
            items.append(_describe({
                "key": f"{code}:{fn}", "source": code, "entry": fn, "command": full,
                "exe": exe, "args": args, "admin": admin,
                "enabled": approved_enabled(approved.get(fn.lower())),
                "approved": (hive, "StartupFolder", fn), "store": None, "location": folder,
            }))
    items += _store_tasks(store_names or {})
    items.sort(key=lambda it: (not it["enabled"], it["name"].lower()))
    return items


def _installed_families():
    fams = set()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, APPX_REPO) as k:
            i = 0
            while True:
                try:
                    full = winreg.EnumKey(k, i)
                except OSError:
                    break
                i += 1
                parts = full.split("_")
                if len(parts) == 5:
                    fams.add(f"{parts[0]}_{parts[4]}".lower())
    except OSError:
        pass
    return fams


def _store_tasks(store_names):
    out = []
    installed = _installed_families()
    try:
        root = winreg.OpenKey(winreg.HKEY_CURRENT_USER, STORE_TASKS)
    except OSError:
        return out
    with root:
        i = 0
        while True:
            try:
                pfn = winreg.EnumKey(root, i)
            except OSError:
                break
            i += 1
            if pfn.lower() not in installed:
                continue  # приложение удалено, запись осталась
            try:
                pk = winreg.OpenKey(root, pfn)
            except OSError:
                continue
            with pk:
                j = 0
                while True:
                    try:
                        task = winreg.EnumKey(pk, j)
                    except OSError:
                        break
                    j += 1
                    try:
                        with winreg.OpenKey(pk, task) as tk_:
                            state = int(winreg.QueryValueEx(tk_, "State")[0])
                    except (OSError, ValueError):
                        continue  # не задача автозапуска
                    name, location, publisher = (tuple(store_names.get(pfn.lower(), ())) +
                                                 ("", "", ""))[:3]
                    out.append({
                        "key": f"store:{pfn}\\{task}", "source": "store", "entry": task,
                        "name": name or pretty_package_name(pfn.split("_")[0]),
                        "command": f"{pfn}!{task}", "exe": "", "args": "", "exists": True,
                        "admin": False, "enabled": state in (STORE_ON, 4),
                        "policy": state in STORE_POLICY, "publisher": publisher, "system": False,
                        "approved": None, "store": (pfn, task), "location": location,
                    })
    return out


# ───────────────────────── Включение и отключение ─────────────────────────
def set_startup_enabled(item, enabled):
    """True — получилось. HKLM и общая папка — только с правами администратора."""
    try:
        if item.get("store"):
            if item.get("policy"):
                return False  # задано политикой организации
            pfn, task = item["store"]
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"{STORE_TASKS}\{pfn}\{task}", 0,
                                winreg.KEY_SET_VALUE) as k:
                winreg.SetValueEx(k, "State", 0, winreg.REG_DWORD,
                                  STORE_ON if enabled else STORE_OFF_USER)
        else:
            hive, sub, name = item["approved"]
            _write_approved(hive, sub, name, enabled)
        item["enabled"] = bool(enabled)
        log.info("Автозагрузка: «%s» %s", item.get("name"), "включена" if enabled else "отключена")
        return True
    except PermissionError:
        return False
    except OSError:
        log.warning("Не удалось изменить автозагрузку «%s»", item.get("name"), exc_info=True)
        return False


# ───────────────────────── Автозапуск самого PCCleaner ─────────────────────────
def self_command():
    """Команда запуска PCCleaner свёрнутым: .exe или pythonw + cleaner.py."""
    if FROZEN:
        return f'"{sys.executable}" --minimized'
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return f'"{pythonw_exe()}" "{os.path.join(root, "cleaner.py")}" --minimized'


def get_self_autostart():
    if not IS_WIN or winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as k:
            winreg.QueryValueEx(k, SELF_NAME)
    except OSError:
        return False
    return approved_enabled(_read_approved("HKCU", "Run").get(SELF_NAME.lower()))


def set_self_autostart(on):
    try:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_SET_VALUE) as k:
            if on:
                winreg.SetValueEx(k, SELF_NAME, 0, winreg.REG_SZ, self_command())
            else:
                try:
                    winreg.DeleteValue(k, SELF_NAME)
                except FileNotFoundError:
                    pass
        if on:  # если раньше отключали в Диспетчере задач — снимаем отметку
            _write_approved("HKCU", "Run", SELF_NAME, True)
        return True
    except OSError:
        log.warning("Не удалось изменить автозапуск PCCleaner", exc_info=True)
        return False


def refresh_self_autostart():
    """Программу перенесли в другую папку — обновляем путь в автозапуске."""
    if not get_self_autostart():
        return
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as k:
            cur = winreg.QueryValueEx(k, SELF_NAME)[0]
    except OSError:
        return
    if cur != self_command():
        set_self_autostart(True)
