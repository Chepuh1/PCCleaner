"""Подвкладка «Бэкап»: выбор файлов и папок, создание zip-архива."""

import os
import shutil
import subprocess
import threading
import tkinter as tk
from tkinter import filedialog
from tkinter import messagebox

from pcc.config import IS_WIN, NO_WINDOW
from pcc.engine.backup import (
    BACKUP_DEFAULT_DIR, BACKUP_DEFAULT_NAME, backup_name, backup_presets, backup_settings,
    create_backup, save_backup_settings, source_size, unique_path,
)
from pcc.engine.categories import CATEGORIES
from pcc.engine.protect import _norm, _under
from pcc.engine.whitelist import is_whitelisted
from pcc.i18n import T
from pcc.log import get_log
from pcc.ui import theme as th
from pcc.ui.theme import FONT, S
from pcc.ui.widgets import CheckList, EllipsisLabel, FlatButton, SmoothProgress
from pcc.utils import fmt_size

log = get_log(__name__)


class BackupPage:
    """Подвкладка «Бэкап»: выбор файлов и папок, создание zip-архива.
    Примесь к CleanerApp: методы работают с его атрибутами через self."""

    # ======================= Страница «Бэкап» =======================
    def _labeled_entry(self, parent, caption, var, buttons=()):
        row = tk.Frame(parent, bg=th.CARD)
        row.pack(fill="x", padx=S(14), pady=(S(8), 0))
        tk.Label(row, text=caption, bg=th.CARD, fg=th.MUTED, width=14, anchor="w",
                 font=(FONT, 10)).pack(side="left")
        for text, cmd in reversed(buttons):
            FlatButton(row, text, cmd, bg=th.CARD_HOVER, hover=th.CARD_HOVER2, fg=th.TEXT,
                       size=9, padx=12, pady=6).pack(side="right", padx=(S(6), 0))
        ent = tk.Entry(row, textvariable=var, bg=th.CARD_HOVER, fg=th.TEXT, insertbackground=th.TEXT,
                       relief="flat", font=(FONT, 10), highlightthickness=0)
        ent.pack(side="left", fill="x", expand=True, ipady=S(5))
        return ent

    def _build_backup(self, parent):
        page = tk.Frame(parent, bg=th.BG)
        pad = S(28)
        self.bk = backup_settings()
        self.bk_busy = False
        self.bk_stop = threading.Event()
        self.bk_thread = None
        self.bk_gen = 0          # номер пересчёта размеров: старые потоки игнорируются
        self.bk_sizes = {}       # путь -> (размер, файлов)
        self.bk_last = None      # путь последнего созданного архива

        top = tk.Frame(page, bg=th.BG)
        top.pack(fill="x", padx=pad, pady=(S(6), S(8)))
        tk.Label(top, text=T("Резервная копия файлов и настроек"), bg=th.BG, fg=th.TEXT,
                 font=(FONT, 13, "bold")).pack(side="left")

        bar = tk.Frame(page, bg=th.BG)
        bar.pack(fill="x", padx=pad, pady=(0, S(8)))
        for text, cmd in ((T("+ Файлы"), self.bk_add_files), (T("+ Папка"), self.bk_add_folder),
                          (T("+ Типовые конфиги"), self.bk_add_presets)):
            FlatButton(bar, text, cmd, bg=th.CARD_HOVER, hover=th.CARD_HOVER2, fg=th.TEXT,
                       size=9, padx=12, pady=6).pack(side="left", padx=(0, S(8)))
        FlatButton(bar, T("Убрать отмеченные"), self.bk_remove_checked, bg=th.CARD, hover=th.CARD_HOVER,
                   fg=th.MUTED, size=9, padx=12, pady=6).pack(side="right")

        # нижняя часть пакуется раньше списка — всегда видна
        bottom = tk.Frame(page, bg=th.BG)
        bottom.pack(side="bottom", fill="x", padx=pad, pady=(S(8), S(14)))

        brow = tk.Frame(bottom, bg=th.BG)
        brow.pack(side="bottom", fill="x", pady=(S(10), 0))
        self.btn_backup = FlatButton(brow, T("💾  Создать бэкап"), self.bk_button, bg=th.GREEN,
                                     hover=th.GREEN_HOVER, size=10, padx=18, pady=9)
        self.btn_backup.pack(side="right")
        self.btn_bk_open = FlatButton(brow, T("📂  Открыть папку"), self.bk_open_dest,
                                      bg=th.CARD_HOVER, hover=th.CARD_HOVER2, fg=th.TEXT, size=10,
                                      padx=16, pady=9)
        self.btn_bk_open.pack(side="right", padx=(0, S(8)))
        self.bk_info = EllipsisLabel(brow, text="", bg=th.BG, fg=th.ACCENT, font=(FONT, 10, "bold"))
        self.bk_info.pack(side="left", fill="x", expand=True, padx=(0, S(12)))

        prog = tk.Frame(bottom, bg=th.BG)
        prog.pack(side="bottom", fill="x", pady=(S(10), 0))
        self.bk_progress = SmoothProgress(prog)
        self.bk_progress.pack(fill="x")
        self.bk_status = EllipsisLabel(prog, text=T("Отметьте, что сохранить, и нажмите "
                                                  "«Создать бэкап»"), bg=th.BG, fg=th.MUTED,
                                       font=(FONT, 10))
        self.bk_status.pack(fill="x", pady=(S(6), 0))

        card = tk.Frame(bottom, bg=th.CARD)
        card.pack(side="bottom", fill="x")
        self.var_bk_dest = tk.StringVar(value=self.bk["dest"])
        self.var_bk_name = tk.StringVar(value=self.bk["name"])
        self._labeled_entry(card, T("Папка бэкапов"), self.var_bk_dest,
                            ((T("Обзор"), self.bk_browse),))
        self._labeled_entry(card, T("Имя архива"), self.var_bk_name,
                            ((T("По умолчанию"), self.bk_default_name),))
        self.bk_preview = EllipsisLabel(card, text="", bg=th.CARD, fg=th.MUTED, font=(FONT, 9))
        self.bk_preview.pack(fill="x", padx=S(14), pady=(S(4), S(4)))
        self.var_bk_skip = tk.BooleanVar(value=bool(self.bk["skip_cache"]))
        self.var_bk_strong = tk.BooleanVar(value=bool(self.bk["strong"]))
        self._option(card, T("Пропускать кэш и служебные папки"),
                     T("Cache, node_modules, __pycache__, .venv, logs и т. п. — бэкап быстрее "
                     "и меньше"), self.var_bk_skip, True, self.bk_options_changed)
        self._option(card, T("Сильное сжатие"),
                     T("Архив меньше, но создаётся в несколько раз дольше"),
                     self.var_bk_strong, True, self.bk_options_changed)
        tk.Frame(card, bg=th.CARD, height=S(6)).pack(fill="x")

        self.bk_list = CheckList(page, on_change=self.bk_checked_changed, row_h=50, right_w=110)
        self.bk_list.pack(fill="both", expand=True, padx=pad)

        self.var_bk_name.trace_add("write", lambda *a: self.bk_fields_changed())
        self.var_bk_dest.trace_add("write", lambda *a: self.bk_fields_changed())
        self._bk_save_job = None
        self.bk_reload()
        self._bk_tick()
        return page

    # ---------- список источников ----------
    def bk_reload(self):
        self.bk_list.clear()
        titles = {os.path.normcase(p): t for t, p in backup_presets()}
        for src in self.bk["sources"]:
            p = src["path"]
            exists = os.path.exists(p)
            name = titles.get(os.path.normcase(p)) or os.path.basename(p.rstrip("\\/")) or p
            iid = self.bk_list.add(name, sub=p, right=self._bk_size_text(p),
                                   tag=(T("Папка") if os.path.isdir(p) else T("Файл"))
                                   if exists else T("не найден"),
                                   payload=src, mid=True)
            if src.get("on", True) and exists:
                self.bk_list.set_checked(iid, True)
        self.bk_list._schedule()
        self.bk_recount()

    def _bk_size_text(self, path):
        if not os.path.exists(path):
            return "—"
        val = self.bk_sizes.get(path)
        return fmt_size(val[0]) if val else "…"

    def bk_recount(self):
        """Пересчитать размеры источников в фоне."""
        self.bk_gen += 1
        self.bk_sizes.clear()
        for it in self.bk_list.items.values():
            it["right"] = self._bk_size_text(it["payload"]["path"])
        self.bk_list._schedule()
        self._bk_update_info()
        paths = [s["path"] for s in self.bk["sources"] if os.path.exists(s["path"])]
        dest = self._bk_dest()
        exclude = {_norm(dest)} if dest else set()
        threading.Thread(target=self._bk_size_worker,
                         args=(paths, self.var_bk_skip.get(), exclude, self.bk_gen),
                         daemon=True).start()

    def _bk_size_worker(self, paths, skip, exclude, gen):
        for p in paths:
            if gen != self.bk_gen:
                return
            size, count = source_size(p, skip, exclude, stop=lambda: gen != self.bk_gen)
            self.q.put(("bk_size", gen, p, size, count))

    def _bk_set_sources(self, sources):
        self.bk["sources"] = sources
        self._bk_save()
        self.bk_reload()

    def _bk_dest(self):
        """Папка бэкапов из поля ввода: без кавычек, %ПЕРЕМЕННЫЕ% раскрыты. "" — не задана."""
        d = self.var_bk_dest.get().strip().strip('"').strip()
        return os.path.normpath(os.path.expandvars(d)) if d else ""

    def _bk_add(self, paths):
        known = {os.path.normcase(s["path"]) for s in self.bk["sources"]}
        dest = _norm(self._bk_dest() or BACKUP_DEFAULT_DIR)
        new, inside = [], []
        for p in paths:
            if not p:
                continue
            p = os.path.normpath(p)
            if os.path.normcase(p) in known:
                continue
            if _under(_norm(p), dest):
                inside.append(p)
                continue
            known.add(os.path.normcase(p))
            new.append({"path": p, "on": True})
        if inside:
            messagebox.showwarning(T("Бэкап"), T("Нельзя добавить папку с бэкапами саму в себя:\n")
                                   + "\n".join(inside[:5]))
        if new:
            self._bk_set_sources(self.bk["sources"] + new)

    def bk_add_files(self):
        if not self.bk_busy:
            self._bk_add(list(filedialog.askopenfilenames(title=T("Файлы для бэкапа"))))

    def bk_add_folder(self):
        if not self.bk_busy:
            d = filedialog.askdirectory(title=T("Папка для бэкапа"), mustexist=True)
            self._bk_add([d] if d else [])

    def bk_add_presets(self):
        if self.bk_busy:
            return
        before = len(self.bk["sources"])
        self._bk_add([p for _t, p in backup_presets()])
        if len(self.bk["sources"]) == before:
            messagebox.showinfo(T("Бэкап"), T("Все найденные типовые конфиги уже в списке."))

    def bk_remove_checked(self):
        if self.bk_busy:
            return
        sel = {id(it["payload"]) for it in self.bk_list.checked_items()}
        if not sel:
            messagebox.showinfo(T("Бэкап"), T("Отметьте строки, которые нужно убрать из списка."))
            return
        if not messagebox.askyesno(T("Бэкап"), T('Убрать из списка отмеченные пункты ({0})?\n\nСами файлы на диске не удаляются.').format(len(sel))):
            return
        self._bk_set_sources([s for s in self.bk["sources"] if id(s) not in sel])

    def bk_checked_changed(self):
        checked = {id(it["payload"]) for it in self.bk_list.checked_items()}
        for s in self.bk["sources"]:
            s["on"] = id(s) in checked
        self._bk_save()
        self._bk_update_info()

    def _bk_update_info(self):
        items = self.bk_list.checked_items()
        size = count = 0
        pending = False
        for it in items:
            val = self.bk_sizes.get(it["payload"]["path"])
            if val:
                size += val[0]
                count += val[1]
            else:
                pending = True
        text = T('Выбрано: {0} из {1}').format(len(items), len(self.bk_list.items))
        if items:
            text += T('   •   {0}{1}, файлов: {2}').format('≥ ' if pending else '', fmt_size(size), count)
        self.bk_info.config(text=text)

    # ---------- папка, имя, параметры ----------
    def bk_browse(self):
        if self.bk_busy:
            return
        cur = self._bk_dest()
        d = filedialog.askdirectory(title=T("Куда сохранять бэкапы"),
                                    initialdir=cur if os.path.isdir(cur) else None)
        if d:
            self.var_bk_dest.set(os.path.normpath(d))

    def bk_default_name(self):
        self.var_bk_name.set(BACKUP_DEFAULT_NAME)

    def bk_fields_changed(self):
        self._bk_preview()
        if self._bk_save_job:
            self.after_cancel(self._bk_save_job)
        self._bk_save_job = self.after(600, self._bk_fields_commit)

    def _bk_fields_commit(self):
        self._bk_save_job = None
        dest = self.var_bk_dest.get().strip()
        changed = dest != self.bk.get("dest")
        self.bk["dest"] = dest
        self.bk["name"] = self.var_bk_name.get()
        self._bk_save()
        if changed:
            self.bk_recount()

    def bk_options_changed(self):
        self.bk["skip_cache"] = self.var_bk_skip.get()
        self.bk["strong"] = self.var_bk_strong.get()
        self._bk_save()
        self.bk_recount()

    def _bk_save(self):
        save_backup_settings(self.bk)

    def _bk_preview(self):
        name = backup_name(self.var_bk_name.get())
        if name:
            self.bk_preview.config(text=T('Будет создан: {0}    •    в имени можно использовать {{date}}, {{time}}, {{pc}}').format(name), fg=th.MUTED)
        else:
            self.bk_preview.config(text=T("Введите имя архива"), fg=th.RED)

    def _bk_tick(self):
        """Раз в секунду обновляем предпросмотр имени — в нём может быть {time}."""
        if not self.winfo_exists():
            return
        if self.page == "backup" and not self.bk_busy:
            self._bk_preview()
        self.after(1000, self._bk_tick)

    def bk_open_dest(self):
        target = self.bk_last if self.bk_last and os.path.exists(self.bk_last) else None
        dest = self._bk_dest() or BACKUP_DEFAULT_DIR
        try:
            if target and IS_WIN:
                subprocess.Popen(["explorer", "/select,", target], creationflags=NO_WINDOW)
                return
            os.makedirs(dest, exist_ok=True)
            if IS_WIN:
                os.startfile(dest)
            else:
                subprocess.Popen(["xdg-open", dest])
        except OSError as e:
            messagebox.showerror(T("Бэкап"), T('Не удалось открыть папку:\n{0}').format(e))

    # ---------- создание архива ----------
    def bk_button(self):
        if self.bk_busy:
            self.bk_stop.set()
            self.btn_backup.set_enabled(False)
            self.bk_status.config(text=T("Отменяю…"), fg=th.AMBER)
            return
        self.start_backup()

    def start_backup(self):
        checked = {id(it["payload"]) for it in self.bk_list.checked_items()}
        sources = [s["path"] for s in self.bk["sources"]
                   if id(s) in checked and os.path.exists(s["path"])]
        if not sources:
            messagebox.showinfo(T("Бэкап"), T("Отметьте в списке хотя бы один существующий "
                                         "файл или папку."))
            return
        dest = self._bk_dest()
        if not dest or not os.path.isabs(dest):
            messagebox.showwarning(T("Бэкап"), T("Укажите полный путь к папке для бэкапов, "
                                            "например D:\\Backups."))
            return
        name = backup_name(self.var_bk_name.get())
        if not name:
            messagebox.showwarning(T("Бэкап"), T("Введите имя архива."))
            return
        try:
            os.makedirs(dest, exist_ok=True)
        except OSError as e:
            messagebox.showerror(T("Бэкап"), T('Не удалось создать папку:\n{0}\n\n{1}').format(dest, e))
            return
        dn = _norm(dest)
        clean_roots = [_norm(p) for c in CATEGORIES.values() for p in c["paths"]]
        if any(_under(dn, r) for r in clean_roots) and not is_whitelisted(dest):
            if not messagebox.askyesno(
                    T("Бэкап"), T("Папка бэкапов находится внутри временных файлов, которые "
                             "удаляет вкладка «Очистка».\nБэкапы могут быть стёрты при "
                             "очистке. Всё равно сохранить сюда?")):
                return
        path = os.path.join(dest, name)
        if os.path.exists(path):
            ans = messagebox.askyesnocancel(
                T("Бэкап"), T('Файл «{0}» уже есть в этой папке.\n\nДа — заменить\nНет — сохранить под новым именем\nОтмена — ничего не делать').format(name))
            if ans is None:
                return
            if ans is False:
                name = os.path.basename(unique_path(path))
        try:
            known = sum(self.bk_sizes.get(p, (0, 0))[0] for p in sources)
            free = shutil.disk_usage(dest).free
            if known > free and not messagebox.askyesno(
                    T("Бэкап"), T('На диске свободно {0}, а выбрано {1}.\nАрхив может не поместиться. Продолжить?').format(fmt_size(free), fmt_size(known))):
                return
        except OSError:
            pass

        self.bk_busy = True
        self.bk_stop.clear()
        self.btn_backup.config(text=T("✖  Отменить"))
        self.btn_backup.set_style(th.RED, th.RED_HOVER, th.DARK)
        self.bk_progress.config(value=0)
        self.bk_status.config(text=T("Подготовка…"), fg=th.MUTED)
        self.bk_thread = threading.Thread(
            target=self._bk_worker,
            args=(sources, dest, name, self.var_bk_skip.get(), self.var_bk_strong.get()),
            daemon=True)
        self.bk_thread.start()

    def _bk_worker(self, sources, dest, name, skip, strong):
        def progress(pct, text):
            self.q.put(("bk_progress", pct, text))
        try:
            res = create_backup(sources, dest, name, skip, strong,
                                stop=self.bk_stop.is_set, progress=progress)
        except Exception as e:
            log.exception("Бэкап не создан")
            res = {"error": str(e)}
        self.q.put(("bk_done", res))

    def _bk_finish(self, res):
        self.bk_busy = False
        self.btn_backup.set_enabled(True)
        self.btn_backup.config(text=T("💾  Создать бэкап"))
        self.btn_backup.set_style(th.GREEN, th.GREEN_HOVER, th.DARK)
        if res.get("cancelled"):
            self.bk_progress.config(value=0)
            self.bk_status.config(text=T("Бэкап отменён — незаконченный архив удалён"), fg=th.AMBER)
            return
        if "error" in res:
            self.bk_progress.config(value=0)
            self.bk_status.config(text=T('Ошибка: {0}').format(res['error']), fg=th.RED)
            messagebox.showerror(T("Бэкап"), T('Не удалось создать архив:\n\n{0}').format(res['error']))
            return
        self.bk_last = res["path"]
        self.bk_progress.config(value=100)
        text = (T('Готово: {0}  •  файлов: {1}  •  {2} → {3}  •  {4:.1f} с').format(os.path.basename(res['path']), res['files'], fmt_size(res['size']), fmt_size(res['zip_size']), res['elapsed']))
        skipped = res["skipped"]
        if skipped:
            text += T('  •  пропущено: {0}').format(len(skipped))
        self.bk_status.config(text=text, fg=th.GREEN if not skipped else th.AMBER)
        if skipped:
            lines = [f"• {p}  ({err})" for p, err in skipped[:12]]
            if len(skipped) > 12:
                lines.append(T('… и ещё {0}').format(len(skipped) - 12))
            messagebox.showwarning(
                T("Бэкап"), T('Архив создан, но часть файлов и папок ({0}) прочитать не удалось — они заняты другой программой или нет доступа:\n\n').format(len(skipped)) + "\n".join(lines))
