"""Быстрый обход папок, сканирование категорий и параллельное удаление."""

import concurrent.futures as cf
import os
import threading

from pcc.engine.fileattrs import (
    ATTR_HIDDEN, ATTR_REPARSE, ATTR_SYSTEM, grant_access, set_attrs_normal,
)
from pcc.engine.protect import _SELF_DIR, is_self_path
from pcc.engine.recycle import recycle_empty, recycle_info
from pcc.engine.whitelist import is_whitelisted


# ───────────────────────── Быстрый обход, сканирование и удаление ─────────────────────────
WORKERS = max(2, min(8, os.cpu_count() or 4))
_BUDGET_LOCK = threading.Lock()


def walk_files(base, include_hidden=False, stop=None):
    """Быстрый обход папки: (путь, размер, атрибуты). Атрибуты берутся из scandir —
    без лишних обращений к диску. Ссылки, junction и белый список пропускаются."""
    if is_whitelisted(base):
        return
    stack = [base]
    while stack:
        if stop and stop():
            return
        cur = stack.pop()
        try:
            it = os.scandir(cur)
        except OSError:
            continue
        with it:
            for e in it:
                try:
                    st = e.stat(follow_symlinks=False)
                    attrs = getattr(st, "st_file_attributes", 0)
                    if attrs & ATTR_REPARSE:
                        continue
                    if not include_hidden and attrs & (ATTR_HIDDEN | ATTR_SYSTEM):
                        continue
                    path = e.path
                    if is_whitelisted(path):
                        continue
                    if e.is_dir(follow_symlinks=False):
                        if _SELF_DIR and is_self_path(path):
                            continue
                        stack.append(path)
                    else:
                        yield path, st.st_size, attrs
                except OSError:
                    continue


def category_files(cat, include_hidden):
    """Файлы категории: (путь, размер)."""
    include = include_hidden or cat.get("hidden_ok", False)
    match = cat.get("match")
    for base in cat["paths"]:
        if not os.path.isdir(base):
            continue
        for path, size, _attrs in walk_files(os.path.abspath(base), include):
            if match and not match(os.path.basename(path)):
                continue
            yield path, size


def scan_category(cat, include_hidden=False):
    """Возвращает (размер, число файлов)."""
    if cat.get("special") == "recycle":
        return recycle_info()
    total = count = 0
    for _path, size in category_files(cat, include_hidden):
        total += size
        count += 1
    return total, count


def remove_file(path, force=False, budget=None):
    """Удаляет файл. Снимает атрибуты, при необходимости берёт доступ."""
    if is_whitelisted(path):
        return False
    err = None
    try:
        os.remove(path)
        return True
    except FileNotFoundError:
        return True
    except OSError as e:
        err = getattr(e, "winerror", None)
    if err in (32, 33):  # файл занят другой программой
        return False

    set_attrs_normal(path)  # снимаем «только чтение / скрытый / системный»
    try:
        os.remove(path)
        return True
    except FileNotFoundError:
        return True
    except OSError as e:
        err = getattr(e, "winerror", None)

    if force and err == 5 and budget is not None:
        with _BUDGET_LOCK:
            allowed = budget["n"] > 0
            if allowed:
                budget["n"] -= 1
        if allowed:
            grant_access(path)  # «отказано в доступе» → нужны разрешения системы
            set_attrs_normal(path)
            try:
                os.remove(path)
                return True
            except OSError:
                pass
    return False


def prune_empty(path):
    """Удаляет пустые вложенные папки (ссылки, junction и белый список не трогаем)."""
    try:
        entries = list(os.scandir(path))
    except OSError:
        return
    for e in entries:
        try:
            if not e.is_dir(follow_symlinks=False):
                continue
            if getattr(e.stat(follow_symlinks=False), "st_file_attributes", 0) & ATTR_REPARSE:
                continue
        except OSError:
            continue
        if is_whitelisted(e.path):
            continue
        prune_empty(e.path)
        try:
            os.rmdir(e.path)
        except OSError:
            pass


def clean_category(cat, include_hidden=False, force=False, budget=None, progress=None):
    """Возвращает (освобождено байт, удалено, пропущено). Удаление идёт параллельно."""
    if cat.get("special") == "recycle":
        size, count = recycle_info()
        recycle_empty()
        return size, count, 0

    files = list(category_files(cat, include_hidden))
    total = len(files)
    freed = removed = skipped = 0

    def work(item):
        return item[1], remove_file(item[0], force, budget)

    if total:
        with cf.ThreadPoolExecutor(max_workers=WORKERS) as ex:
            for start in range(0, total, 400):
                batch = files[start:start + 400]
                for size, ok in ex.map(work, batch):
                    if ok:
                        freed += size
                        removed += 1
                    else:
                        skipped += 1
                if progress:
                    progress(min(1.0, (start + len(batch)) / total))

    if not cat.get("match"):
        for base in cat["paths"]:
            if os.path.isdir(base) and not is_whitelisted(base):
                prune_empty(base)
    if progress:
        progress(1.0)
    return freed, removed, skipped
