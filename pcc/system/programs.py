"""Установленные программы и приложения Microsoft Store, их удаление."""

import ctypes
import json
import os
import re
from ctypes import wintypes

from pcc.compat import winreg
from pcc.config import IS_WIN
from pcc.i18n import T
from pcc.log import get_log
from pcc.utils import clean_text
from pcc.winapi import _k32, run_hidden, sys_dir

log = get_log(__name__)


# ───────────────────────── Установленные программы ─────────────────────────
UNINSTALL_PATH = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"

# Компоненты, без которых ломаются программы и Windows: удаление заблокировано.
PROTECTED_PROGRAMS = re.compile(
    r"Microsoft Visual C\+\+|Microsoft \.NET|\.NET (Core|Runtime|Desktop|SDK|Host)|"
    r"Windows (Driver|SDK|Software Development Kit)|WebView2|Microsoft Edge|"
    r"NVIDIA (Graphics|HD Audio|PhysX|Driver)|AMD (Software|Chipset|Radeon)|"
    r"Intel\(R\) (Chipset|Management|Graphics|Serial)|Realtek|DirectX|Visual Studio Installer",
    re.I)
UPDATE_NAMES = re.compile(r"^(Update for|Security Update|Hotfix)\b|\bKB\d{6,}\b", re.I)
PROTECTED_STORE_PREFIXES = (
    "microsoft.windows", "windows.", "microsoftwindows.", "microsoft.net", "microsoft.vclibs",
    "microsoft.ui.", "microsoft.desktopappinstaller", "microsoft.sechealthui",
    "microsoft.store", "microsoft.aad", "microsoft.accountscontrol", "microsoft.lockapp",
    "microsoft.win32webviewhost", "microsoft.directx", "ncsiuwpapp", "microsoft.microsoftedge",
)
_REG_VALUES = ("DisplayName", "DisplayVersion", "Publisher", "UninstallString",
               "QuietUninstallString", "EstimatedSize", "SystemComponent", "ParentKeyName",
               "ReleaseType", "NoRemove", "DisplayIcon", "InstallLocation")


def _read_reg_values(hive, path, view):
    out = {}
    try:
        with winreg.OpenKey(hive, path, 0, winreg.KEY_READ | view) as k:
            for name in _REG_VALUES:
                try:
                    out[name] = winreg.QueryValueEx(k, name)[0]
                except OSError:
                    pass
    except OSError:
        pass
    return out


def iter_installed_programs():
    """Программы и игры из реестра (как в «Установке и удалении программ»)."""
    if winreg is None:
        return
    sources = [("HKLM", winreg.HKEY_LOCAL_MACHINE, 0x100),   # 64-битный раздел
               ("HKLM", winreg.HKEY_LOCAL_MACHINE, 0x200),   # 32-битный раздел
               ("HKCU", winreg.HKEY_CURRENT_USER, 0x100)]
    seen = set()
    for hname, hive, view in sources:
        try:
            root = winreg.OpenKey(hive, UNINSTALL_PATH, 0, winreg.KEY_READ | view)
        except OSError:
            continue
        with root:
            for i in range(winreg.QueryInfoKey(root)[0]):
                try:
                    sub = winreg.EnumKey(root, i)
                except OSError:
                    continue
                v = _read_reg_values(hive, UNINSTALL_PATH + "\\" + sub, view)
                name = clean_text(v.get("DisplayName", ""))
                cmd = str(v.get("UninstallString", "")).strip()
                if not name or not cmd:
                    continue
                if v.get("SystemComponent") == 1 or v.get("ParentKeyName"):
                    continue
                if UPDATE_NAMES.search(name) or v.get("ReleaseType") in (
                        "Update", "Hotfix", "Security Update", "ServicePack"):
                    continue
                version = clean_text(v.get("DisplayVersion", ""))
                key = (name.lower(), version)
                if key in seen:
                    continue
                seen.add(key)
                try:
                    size = int(v.get("EstimatedSize", 0)) * 1024
                except (TypeError, ValueError):
                    size = 0
                yield {
                    "kind": "reg", "name": name, "version": version,
                    "publisher": clean_text(v.get("Publisher", "")), "size": size,
                    "icon": str(v.get("DisplayIcon", "")).strip(),
                    "location": str(v.get("InstallLocation", "")).strip(),
                    "cmd": cmd, "quiet_cmd": str(v.get("QuietUninstallString", "")).strip(),
                    "protected": bool(v.get("NoRemove") == 1 or PROTECTED_PROGRAMS.search(name)),
                    "hive": hname, "hive_const": hive, "view": view, "sub": sub,
                }


def reg_entry_exists(item):
    try:
        winreg.CloseKey(winreg.OpenKey(item["hive_const"], UNINSTALL_PATH + "\\" + item["sub"],
                                       0, winreg.KEY_READ | item["view"]))
        return True
    except OSError:
        return False


def pretty_package_name(name):
    """'AdvancedMicroDevicesInc-2.AMDRadeonSoftware' → 'AMD Radeon Software'."""
    if re.match(r"^[0-9a-f]{8}-[0-9a-f]{4}-", name, re.I):
        return T("Приложение Microsoft Store")  # у пакета нет читаемого имени
    tail = name.split(".", 1)[1] if "." in name else name
    tail = re.sub(r"[-_]+", " ", tail)
    tail = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", tail)
    return clean_text(tail) or name


def store_publisher(raw):
    """'CN="Anthropic, PBC", O=...' → 'Anthropic, PBC'. Хэш-подобные значения отбрасываются."""
    raw = str(raw or "")
    for field in ("CN", "O"):
        m = re.search(field + r'=(?:"([^"]+)"|([^,]+))', raw)
        if m:
            val = clean_text(m.group(1) or m.group(2)).strip('"')
            if val and not re.match(r"^[0-9a-f]{8}-[0-9a-f]{4}-", val, re.I):
                return val
    return ""


# Установленные для текущего пользователя пакеты (то же, что видит Get-AppxPackage).
APPX_REPO = (r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion"
             r"\AppModel\Repository\Packages")
_MANIFEST_HEAD = 32768  # Framework и PublisherDisplayName — в начале манифеста


def _shlwapi():
    f = ctypes.WinDLL("shlwapi").SHLoadIndirectString
    f.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.UINT, ctypes.c_void_p]
    f.restype = ctypes.c_long
    return f


def _res_string(load, full, name, raw):
    """Строка ресурса пакета («ms-resource:AppStoreName», «@{…}») → текст на языке Windows."""
    raw = str(raw or "").strip()
    if not raw:
        return ""
    if raw.startswith("@"):
        cands = [raw]
    elif raw.lower().startswith("ms-resource:"):
        rest = raw[len("ms-resource:"):]
        if rest.startswith("//"):
            uris = ["ms-resource:" + rest]
        elif rest.startswith("/"):
            uris = [f"ms-resource://{name}{rest}"]
        else:  # короткая форма: обычно в карте Resources, иногда — в корне
            uris = [f"ms-resource://{name}/Resources/{rest}", f"ms-resource://{name}/{rest}"]
        cands = ["@{" + full + "?" + u + "}" for u in uris]
    else:
        return clean_text(raw)
    buf = ctypes.create_unicode_buffer(1024)
    for c in cands:
        if load(c, buf, 1024, None) == 0 and buf.value and not buf.value.startswith("ms-resource:"):
            return clean_text(buf.value)
    return ""


def list_store_apps():
    """Приложения Microsoft Store, которые можно удалить. Читаются из реестра и манифестов
    пакетов — в разы быстрее PowerShell; если не получилось, запасной путь — PowerShell."""
    if not IS_WIN or winreg is None:
        return []
    try:
        apps = _store_apps_from_registry()
    except OSError:
        log.warning("Список приложений Store из реестра не прочитан", exc_info=True)
        apps = None
    if apps:
        return apps
    log.info("Список приложений Store: запасной путь через PowerShell")
    return _store_apps_powershell()


def _store_apps_from_registry():
    load = _shlwapi()
    win_dir = os.path.normcase(os.environ.get("SystemRoot", r"C:\Windows")) + os.sep
    apps = []
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, APPX_REPO) as repo:
        i = 0
        while True:
            try:
                full = winreg.EnumKey(repo, i)
            except OSError:
                break
            i += 1
            parts = full.split("_")  # Имя_Версия_Архитектура_Ресурс_Издатель
            if len(parts) != 5 or parts[3]:
                continue  # пакеты ресурсов (язык, масштаб) — не приложения
            name, version = parts[0], parts[1]
            try:
                with winreg.OpenKey(repo, full) as pk:
                    root = _reg_str(pk, "PackageRootFolder")
                    raw_name = _reg_str(pk, "DisplayName")
                    app_names = []
                    j = 0
                    while True:
                        try:
                            sub = winreg.EnumKey(pk, j)
                        except OSError:
                            break
                        j += 1
                        try:
                            with winreg.OpenKey(pk, sub) as ak:
                                app_names.append(_reg_str(ak, "DisplayName"))
                        except OSError:
                            pass
            except OSError:
                continue
            if not root or os.path.normcase(root).startswith(win_dir):
                continue  # компоненты Windows (SystemApps и т. п.)
            try:
                with open(os.path.join(root, "AppxManifest.xml"), "r", encoding="utf-8",
                          errors="ignore") as f:
                    head = f.read(_MANIFEST_HEAD)
            except OSError:
                head = None  # манифеста в папке пакета нет — см. «external» ниже
            external = head is None
            head = head or ""
            if re.search(r"<Framework>\s*true\s*</Framework>", head, re.I):
                continue  # библиотеки (VCLibs, .NET Native, UI.Xaml) — их тянут другие пакеты
            title = ""
            for raw in app_names + [raw_name]:  # название из меню «Пуск», затем пакета
                title = _res_string(load, full, name, raw)
                if title:
                    break
            m = re.search(r"<PublisherDisplayName>([^<]+)</PublisherDisplayName>", head)
            publisher = _res_string(load, full, name, m.group(1)) if m else ""
            if not publisher:
                m = re.search(r"<Identity\b[^>]*\bPublisher\s*=\s*\"([^\"]+)\"", head)
                publisher = store_publisher(m.group(1).replace("&quot;", '"')) if m else ""
            # Нет манифеста в папке пакета — это часть обычной программы (WinRAR, OneDrive,
            # Malwarebytes, лаунчер игры): её файлами управляет сама программа, и удаляется
            # она своим деинсталлятором из общего списка. Показываем с замком.
            apps.append({
                "kind": "store", "name": title or pretty_package_name(name),
                "version": version, "publisher": publisher, "size": 0, "full": full,
                "family": f"{name}_{parts[4]}", "location": root,
                "protected": external or name.lower().startswith(PROTECTED_STORE_PREFIXES),
            })
    return apps


def _reg_str(key, value):
    try:
        return str(winreg.QueryValueEx(key, value)[0])
    except OSError:
        return ""


def _store_apps_powershell():
    """Запасной путь: Get-StartApps и Get-AppxPackage через PowerShell (1–3 секунды)."""
    ps = ("$apps = @(Get-StartApps | Select-Object Name,AppID); "
          "$pk = @(Get-AppxPackage | Where-Object { -not $_.NonRemovable -and -not $_.IsFramework "
          "-and $_.SignatureKind -ne 'System' } | "
          "Select-Object Name,PackageFullName,PackageFamilyName,Version,Publisher,InstallLocation); "
          "ConvertTo-Json -Compress -Depth 4 -InputObject @{apps=$apps; pk=$pk}")
    exe = os.path.join(sys_dir(), "WindowsPowerShell", "v1.0", "powershell.exe")
    r = run_hidden([exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                    "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + ps],
                   timeout=120, encoding="utf-8")
    if not r or not r.stdout.strip():
        return []
    try:
        data = json.loads(r.stdout)
    except ValueError:
        return []
    start_names = {}  # семейство пакета → название из меню «Пуск»
    for a in data.get("apps") or []:
        appid = str(a.get("AppID", ""))
        if "!" in appid:
            start_names.setdefault(appid.split("!")[0].lower(), clean_text(a.get("Name", "")))
    pk = data.get("pk") or []
    if isinstance(pk, dict):
        pk = [pk]
    apps = []
    for d in pk:
        raw_name = str(d.get("Name", ""))
        full = str(d.get("PackageFullName", ""))
        if not raw_name or not full:
            continue
        family = str(d.get("PackageFamilyName", "")).lower()
        apps.append({
            "kind": "store",
            "name": start_names.get(family) or pretty_package_name(raw_name),
            "version": clean_text(d.get("Version", "")),
            "publisher": store_publisher(d.get("Publisher", "")), "size": 0, "full": full,
            "location": str(d.get("InstallLocation") or ""),
            "protected": raw_name.lower().startswith(PROTECTED_STORE_PREFIXES),
        })
    return apps


def remove_store_app(full_name):
    exe = os.path.join(sys_dir(), "WindowsPowerShell", "v1.0", "powershell.exe")
    r = run_hidden([exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                    "-Command", f"Remove-AppxPackage -Package '{full_name}'"], timeout=600)
    return bool(r and r.returncode == 0)


def split_command(cmd):
    """Делит командную строку на (программа, параметры)."""
    cmd = cmd.strip()
    if cmd.startswith('"'):
        end = cmd.find('"', 1)
        if end > 0:
            return cmd[1:end], cmd[end + 1:].strip()
    m = re.search(r"\.(exe|bat|cmd|msi)\b", cmd, re.I)
    if m:
        return cmd[:m.end()].strip(), cmd[m.end():].strip()
    return cmd, ""


class _SEI(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong), ("hwnd", wintypes.HWND),
                ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR),
                ("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR),
                ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE),
                ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR),
                ("hkeyClass", wintypes.HKEY), ("dwHotKey", wintypes.DWORD),
                ("hIconOrMonitor", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]


def shell_run_wait(file, params, elevate=False, timeout_ms=1800000):
    """Запускает программу (при необходимости с запросом UAC) и ждёт завершения."""
    shell = ctypes.WinDLL("shell32", use_last_error=True)
    shell.ShellExecuteExW.argtypes = [ctypes.POINTER(_SEI)]
    shell.ShellExecuteExW.restype = wintypes.BOOL
    sei = _SEI()
    sei.cbSize = ctypes.sizeof(sei)
    sei.fMask = 0x40  # SEE_MASK_NOCLOSEPROCESS
    sei.lpVerb = "runas" if elevate else None
    sei.lpFile = file
    sei.lpParameters = params or None
    sei.nShow = 1
    if not shell.ShellExecuteExW(ctypes.byref(sei)):
        return False
    if sei.hProcess:
        _k32.WaitForSingleObject(sei.hProcess, timeout_ms)
        _k32.CloseHandle(sei.hProcess)
    return True


def uninstall_program(item, quiet, admin):
    """Запускает штатный деинсталлятор программы. True — запущен."""
    cmd = item["cmd"]
    if quiet and item.get("quiet_cmd"):
        cmd = item["quiet_cmd"]
    if "msiexec" in cmd.lower():
        cmd = re.sub(r"(?i)/i(?=\s*\{)", "/X", cmd)  # «установить» → «удалить»
        if quiet and "/q" not in cmd.lower():
            cmd += " /qn /norestart"
    file, params = split_command(cmd)
    return shell_run_wait(file, params, elevate=(item["hive"] == "HKLM" and not admin))
