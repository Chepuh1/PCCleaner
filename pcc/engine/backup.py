"""Резервное копирование файлов и настроек в zip-архив."""

import json
import os
import re
import time
import zipfile

from pcc.config import WIN
from pcc.engine.categories import LOCAL
from pcc.engine.fileattrs import ATTR_REPARSE
from pcc.engine.protect import _norm, _under
from pcc.i18n import T
from pcc.state import STATE_DIR, load_state, save_state


# ───────────────────────── Резервное копирование (бэкап в .zip) ─────────────────────────
BACKUP_DEFAULT_DIR = os.path.join(os.path.expanduser("~"), "PCCleaner Backups")
BACKUP_DEFAULT_NAME = "backup_{date}_{time}"
BACKUP_MANIFEST = "_backup_info.json"
BACKUP_CHUNK = 1024 * 1024

# Папки с кэшем и «пересобираемым» содержимым — по умолчанию в архив не попадают.
BACKUP_SKIP_DIRS = frozenset(x.lower() for x in (
    "Cache", "Cache_Data", "Code Cache", "GPUCache", "CachedData", "CachedExtensionVSIXs",
    "ShaderCache", "DawnCache", "GrShaderCache", "Service Worker", "Crashpad", "logs",
    "workspaceStorage", "node_modules", "__pycache__", ".venv", "venv", ".venv64",
    ".gradle", ".mypy_cache", ".pytest_cache", ".tox", "$RECYCLE.BIN",
    "System Volume Information",
))
# Уже сжатые форматы: повторное сжатие почти ничего не даёт, только тратит время.
BACKUP_STORED_EXT = frozenset((
    ".zip", ".7z", ".rar", ".gz", ".bz2", ".xz", ".zst", ".cab", ".jar", ".apk", ".whl",
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".avif",
    ".mp3", ".aac", ".ogg", ".opus", ".flac", ".m4a",
    ".mp4", ".mkv", ".avi", ".mov", ".webm",
    ".docx", ".xlsx", ".pptx", ".odt", ".ods", ".pdf", ".epub",
))
_BAD_NAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED_NAMES = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)),
                   *(f"lpt{i}" for i in range(1, 10))}


def backup_presets():
    """Типовые конфиги, которые есть на этом ПК: (название, путь)."""
    home = os.path.expanduser("~")
    appdata = os.environ.get("APPDATA", "")
    docs = os.path.join(home, "Documents")
    cand = [
        (T("Настройки PCCleaner"), STATE_DIR),
        ("Git: .gitconfig", os.path.join(home, ".gitconfig")),
        (T("PowerShell: профиль"), os.path.join(docs, "WindowsPowerShell")),
        (T("PowerShell 7: профиль"), os.path.join(docs, "PowerShell")),
        (T("VS Code: настройки"), os.path.join(appdata, "Code", "User")),
        (T("Windows Terminal: настройки"),
         os.path.join(LOCAL, "Packages", "Microsoft.WindowsTerminal_8wekyb3d8bbwe", "LocalState")),
        (T("Файл hosts"), os.path.join(WIN, "System32", "drivers", "etc", "hosts")),
    ]
    return [(t, os.path.normpath(p)) for t, p in cand if p and os.path.exists(p)]


def backup_settings():
    st = load_state().get("backup") or {}
    if "sources" not in st:  # первый запуск — предлагаем типовые конфиги
        st["sources"] = [{"path": p, "on": True} for _t, p in backup_presets()]
    st.setdefault("dest", BACKUP_DEFAULT_DIR)
    st.setdefault("name", BACKUP_DEFAULT_NAME)
    st.setdefault("skip_cache", True)
    st.setdefault("strong", False)
    return st


def save_backup_settings(bk):
    st = load_state()
    st["backup"] = bk
    save_state(st)


def backup_name(template, when=None):
    """Имя архива из шаблона: {date}, {time}, {pc} подставляются, запрещённые символы
    Windows убираются, «.zip» добавляется. Пустая строка — имя некорректно."""
    when = time.localtime(when)
    pc = os.environ.get("COMPUTERNAME") or os.environ.get("HOSTNAME") or "PC"
    name = (template or "").strip()
    for key, val in (("{date}", time.strftime("%Y-%m-%d", when)),
                     ("{time}", time.strftime("%H-%M-%S", when)),
                     ("{pc}", pc)):
        name = name.replace(key, val)
    if name.lower().endswith(".zip"):
        name = name[:-4]
    name = _BAD_NAME_CHARS.sub("_", name).strip(" .")
    if not name:
        return ""
    if name.split(".")[0].lower() in _RESERVED_NAMES:
        name = "_" + name
    return name[:150] + ".zip"


def unique_path(path):
    """file.zip → «file (2).zip», если такой файл уже есть."""
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    n = 2
    while os.path.exists(f"{base} ({n}){ext}"):
        n += 1
    return f"{base} ({n}){ext}"


def _arc_roots(sources):
    """Имя верхней папки в архиве для каждого источника (без повторов)."""
    used, out = set(), []
    for src in sources:
        base = os.path.basename(src.rstrip("\\/")) or src[:1] or "disk"
        base = _BAD_NAME_CHARS.sub("_", base)
        name, n = base, 2
        while name.lower() in used:
            name = f"{base} ({n})"
            n += 1
        used.add(name.lower())
        out.append(name)
    return out


def iter_backup_files(src, skip_cache=True, exclude=(), stop=None, errors=None):
    """Файлы источника: (путь, путь_внутри_источника, размер). Скрытые файлы входят
    (конфиги часто скрыты), ссылки/junction и папка с самими бэкапами — нет."""
    if os.path.isfile(src):
        try:
            yield src, "", os.path.getsize(src)  # одиночный файл лежит в корне архива
        except OSError:
            pass
        return
    stack = [src]
    while stack:
        if stop and stop():
            return
        cur = stack.pop()
        try:
            it = os.scandir(cur)
        except OSError as e:
            if errors is not None:  # нет доступа к папке — сообщим пользователю
                errors.append((cur, e.strerror or str(e)))
            continue
        with it:
            for e in it:
                try:
                    st = e.stat(follow_symlinks=False)
                    if getattr(st, "st_file_attributes", 0) & ATTR_REPARSE or e.is_symlink():
                        continue
                    if e.is_dir(follow_symlinks=False):
                        if skip_cache and e.name.lower() in BACKUP_SKIP_DIRS:
                            continue
                        if exclude and _norm(e.path) in exclude:
                            continue
                        stack.append(e.path)
                    elif e.is_file(follow_symlinks=False):
                        yield e.path, os.path.relpath(e.path, src), st.st_size
                except (OSError, ValueError):
                    continue


def source_size(src, skip_cache=True, exclude=(), stop=None):
    total = count = 0
    for _p, _r, size in iter_backup_files(src, skip_cache, exclude, stop):
        total += size
        count += 1
    return total, count


def create_backup(sources, dest_dir, name, skip_cache=True, strong=False,
                  stop=None, progress=None):
    """Архивирует файлы и папки в dest_dir/name. Пишет во временный «.part» и
    переименовывает в конце — оборванный бэкап не выглядит готовым.
    progress(pct, text) вызывается не чаще ~10 раз в секунду."""
    t0 = time.time()
    os.makedirs(dest_dir, exist_ok=True)
    final = os.path.join(dest_dir, name)
    part = final + ".part"
    dest_n = _norm(dest_dir)
    exclude = {dest_n}
    stop = stop or (lambda: False)
    report = progress or (lambda _p, _t: None)

    # 1) список файлов — нужен для честного прогресса
    report(0.0, T("Собираю список файлов…"))
    files, roots, skipped = [], _arc_roots(sources), []
    for src, root in zip(sources, roots):
        for path, rel, size in iter_backup_files(src, skip_cache, exclude, stop, skipped):
            if _under(_norm(path), dest_n):  # сами бэкапы (и .part) в архив не берём
                continue
            arc = root + "/" + rel.replace("\\", "/") if rel else root
            files.append((path, arc, size))
    if stop():
        return {"cancelled": True}
    total = sum(f[2] for f in files) or 1

    # 2) архивация
    level = 9 if strong else 1  # 1 — быстро, 9 — компактнее, но в разы медленнее
    done = 0
    written = 0
    last = 0.0
    zf = None
    try:
        zf = zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, allowZip64=True)
        for path, arc, size in files:
            if stop():
                break
            now = time.time()
            if now - last > 0.1:
                last = now
                report(done / total * 100, T('Архивирую: {0}').format(arc))
            try:
                src_f = open(path, "rb")
            except OSError as e:
                skipped.append((path, e.strerror or str(e)))
                done += size
                continue
            with src_f:
                zi = zipfile.ZipInfo.from_file(path, arc, strict_timestamps=False)
                stored = os.path.splitext(path)[1].lower() in BACKUP_STORED_EXT
                zi.compress_type = zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED
                for attr in ("compress_level", "_compresslevel"):  # Python 3.13+ / до 3.13
                    try:
                        setattr(zi, attr, None if stored else level)
                    except AttributeError:
                        pass
                try:
                    with zf.open(zi, "w", force_zip64=size > 0x7FFFFFFF) as dst:
                        while True:
                            chunk = src_f.read(BACKUP_CHUNK)
                            if not chunk:
                                break
                            dst.write(chunk)
                            done += len(chunk)
                            if stop():
                                break
                            now = time.time()
                            if now - last > 0.1:
                                last = now
                                report(min(done / total * 100, 99.9), T('Архивирую: {0}').format(arc))
                except OSError as e:  # файл заблокирован на чтение посреди копирования
                    skipped.append((path, e.strerror or str(e)))
                    continue
            written += 1
        if not stop():
            info = {
                "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                "computer": os.environ.get("COMPUTERNAME", ""),
                "files": written,
                "sources": {r: s for r, s in zip(roots, sources)},
                "skipped": [p for p, _e in skipped],
            }
            zf.writestr(BACKUP_MANIFEST, json.dumps(info, ensure_ascii=False, indent=2))
        zf.close()
        zf = None
        if stop():
            os.remove(part)
            return {"cancelled": True}
        os.replace(part, final)
    except BaseException:
        if zf is not None:
            try:
                zf.close()
            except Exception:
                pass
        try:
            os.remove(part)
        except OSError:
            pass
        raise
    return {"path": final, "files": written, "size": sum(f[2] for f in files),
            "zip_size": os.path.getsize(final), "skipped": skipped,
            "elapsed": time.time() - t0}
