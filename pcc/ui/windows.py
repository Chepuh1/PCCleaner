"""Окна «Белый список» и «Особые файлы»."""

import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog
from tkinter import messagebox

from pcc.engine.categories import CATEGORIES
from pcc.engine.protect import is_protected_path, is_self_path
from pcc.engine.scan import remove_file
from pcc.engine.special import iter_special_files
from pcc.engine.whitelist import get_whitelist, is_whitelisted, set_whitelist
from pcc.i18n import T
from pcc.ui import theme as th
from pcc.ui.theme import FONT, S
from pcc.ui.widgets import CheckList, EllipsisLabel, FlatButton, Toggle, WrapLabel
from pcc.ui.winstyle import decorate_window
from pcc.utils import fmt_size


# ───────────────────────── Окно белого списка ─────────────────────────
class WhitelistWindow(tk.Toplevel):
    """Файлы и папки, которые программа никогда не удаляет."""

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title(T("Белый список"))
        self.configure(bg=th.BG)
        w = min(S(820), self.winfo_screenwidth() - 60)
        h = min(S(560), self.winfo_screenheight() - 100)
        self.geometry(f"{w}x{h}")
        self.minsize(S(640), S(420))
        self.transient(app)
        self.var_path = tk.StringVar()
        self._build()
        decorate_window(self)
        self.protocol("WM_DELETE_WINDOW", self._close)
        self._reload()

    def _build(self):
        pad = S(22)
        head = tk.Frame(self, bg=th.BG)
        head.pack(fill="x", padx=pad, pady=(S(18), S(6)))
        tk.Label(head, text=T("🛡  Белый список"), bg=th.BG, fg=th.TEXT,
                 font=(FONT, 18, "bold")).pack(anchor="w")
        WrapLabel(head, bg=th.BG, fg=th.MUTED, font=(FONT, 10),
                 text=T("Файлы и папки из этого списка исключаются из сканирования и очистки. "
                      "Папка защищает всё содержимое. Скрытые файлы можно добавить, вставив "
                      "путь в поле ниже или отметив их в окне «Особые файлы».")
                 ).pack(fill="x", pady=(S(2), 0))

        bottom = tk.Frame(self, bg=th.BG)
        bottom.pack(side="bottom", fill="x", padx=pad, pady=(S(8), S(18)))
        btns = tk.Frame(bottom, bg=th.BG)
        btns.pack(fill="x", pady=(S(10), 0))
        FlatButton(btns, T("Убрать отмеченные"), self.remove_selected, bg=th.RED, hover=th.RED_HOVER,
                   size=10, padx=16, pady=9).pack(side="right")
        for text, cmd in ((T("+ Файлы"), self.add_files), (T("+ Папка"), self.add_folder)):
            FlatButton(btns, text, cmd, bg=th.CARD_HOVER, hover=th.CARD_HOVER2, fg=th.TEXT,
                       size=10, padx=14, pady=9).pack(side="left", padx=(0, S(8)))

        row = tk.Frame(bottom, bg=th.CARD)
        row.pack(fill="x")
        tk.Label(row, text=T("Путь:"), bg=th.CARD, fg=th.MUTED, font=(FONT, 10)).pack(
            side="left", padx=(S(14), S(8)), pady=S(8))
        entry = tk.Entry(row, textvariable=self.var_path, bg=th.CARD_HOVER, fg=th.TEXT,
                         insertbackground=th.TEXT, relief="flat", font=(FONT, 10))
        entry.pack(side="left", fill="x", expand=True, ipady=S(5), pady=S(8))
        entry.bind("<Return>", lambda e: self.add_typed())
        FlatButton(row, T("Добавить"), self.add_typed, size=10, padx=14, pady=6).pack(
            side="left", padx=S(10))

        self.ct = CheckList(self, row_h=50, right_w=80)
        self.ct.pack(fill="both", expand=True, padx=pad)

    def _reload(self):
        self.ct.clear()
        for p in get_whitelist():
            self.ct.add(os.path.basename(p.rstrip("\\/")) or p, sub=p,
                        right=T("Папка") if os.path.isdir(p) else T("Файл"), payload=p, mid=True)

    def _add(self, paths):
        paths = [os.path.normpath(p) for p in paths if p]
        if not paths:
            return
        set_whitelist(get_whitelist() + paths)
        self._reload()
        self.app.on_whitelist_changed()

    def add_files(self):
        files = filedialog.askopenfilenames(parent=self, title=T("Файлы для белого списка"))
        self._add(list(files))

    def add_folder(self):
        d = filedialog.askdirectory(parent=self, title=T("Папка для белого списка"))
        self._add([d] if d else [])

    def add_typed(self):
        p = self.var_path.get().strip().strip('"')
        if not p:
            return
        if not os.path.exists(p):
            messagebox.showwarning(T("Белый список"), T("Такого пути не существует."), parent=self)
            return
        self.var_path.set("")
        self._add([p])

    def remove_selected(self):
        sel = [it["payload"] for it in self.ct.checked_items()]
        if not sel:
            messagebox.showinfo(T("Белый список"), T("Отметьте строки в списке."), parent=self)
            return
        keep = [p for p in get_whitelist() if p not in sel]
        set_whitelist(keep)
        self._reload()
        self.app.on_whitelist_changed()

    def _close(self):
        self.app.wl_window = None
        self.destroy()


# ───────────────────────── Окно выбора особых файлов ─────────────────────────
class FilePicker(tk.Toplevel):
    """Список скрытых, системных, read-only и защищённых файлов с ручным выбором."""

    MAX_ITEMS = 5000

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title(T("Особые файлы — выбор для удаления"))
        self.configure(bg=th.BG)
        w = min(S(1000), self.winfo_screenwidth() - 60)
        h = min(S(660), self.winfo_screenheight() - 100)
        self.geometry(f"{w}x{h}")
        self.minsize(S(780), S(500))
        self.transient(app)

        self.q = queue.Queue()
        self.extra_dirs = []
        self.stop = False
        self.scanning = False
        self.deleting = False
        self.var_force = tk.BooleanVar(value=app.admin)

        self._build()
        decorate_window(self)
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.after(60, self._poll)
        self.rescan()

    def _build(self):
        pad = S(22)
        head = tk.Frame(self, bg=th.BG)
        head.pack(fill="x", padx=pad, pady=(S(18), S(6)))
        tk.Label(head, text=T("📂  Особые файлы"), bg=th.BG, fg=th.TEXT,
                 font=(FONT, 18, "bold")).pack(anchor="w")
        WrapLabel(head, bg=th.BG, fg=th.MUTED, font=(FONT, 10),
                 text=T("Скрытые, системные, «только чтение» и защищённые файлы в папках очистки. "
                      "Нажмите на строку, чтобы отметить файл; заголовок столбца сортирует список. "
                      "Файлы Windows, Program Files и загрузчика сюда не попадают.")
                 ).pack(fill="x", pady=(S(2), 0))
        self.info = EllipsisLabel(head, text="", bg=th.BG, fg=th.ACCENT, font=(FONT, 10, "bold"))
        self.info.pack(fill="x", pady=(S(6), 0))

        bottom = tk.Frame(self, bg=th.BG)
        bottom.pack(side="bottom", fill="x", padx=pad, pady=(S(8), S(18)))
        btns = tk.Frame(bottom, bg=th.BG)
        btns.pack(fill="x", pady=(S(10), 0))
        FlatButton(btns, T("Удалить выбранные"), self.delete_selected, bg=th.RED, hover=th.RED_HOVER,
                   size=10, padx=16, pady=9).pack(side="right")
        FlatButton(btns, T("🛡 В белый список"), self.to_whitelist, bg=th.CARD_HOVER,
                   hover=th.CARD_HOVER2, fg=th.TEXT, size=10, padx=14, pady=9).pack(
            side="right", padx=(0, S(8)))
        for text, cmd in ((T("Выбрать всё"), lambda: self.ct.select_all()),
                          (T("Снять выбор"), lambda: self.ct.select_none()),
                          (T("+ Добавить папку"), self.add_dir), (T("Обновить"), self.rescan)):
            FlatButton(btns, text, cmd, bg=th.CARD_HOVER, hover=th.CARD_HOVER2, fg=th.TEXT,
                       size=10, padx=14, pady=9).pack(side="left", padx=(0, S(8)))

        opt = tk.Frame(bottom, bg=th.CARD)
        opt.pack(fill="x")
        Toggle(opt, self.var_force, bg=th.CARD, enabled=self.app.admin).pack(
            side="left", padx=(S(14), S(10)), pady=S(8))
        box = tk.Frame(opt, bg=th.CARD)
        box.pack(side="left", fill="x", expand=True)
        EllipsisLabel(box, text=T("Получать разрешение системы при отказе в доступе"), bg=th.CARD,
                      fg=th.TEXT if self.app.admin else th.MUTED,
                      font=(FONT, 10, "bold")).pack(fill="x")
        EllipsisLabel(box, bg=th.CARD, fg=th.MUTED, font=(FONT, 9),
                      text=T("Изменяется владелец файла и выдаются права администраторам")
                      if self.app.admin else T("Требуется запуск от администратора")).pack(fill="x")

        self.ct = CheckList(self, on_change=self._update_info, row_h=54, right_w=190)
        self.ct.pack(fill="both", expand=True, padx=pad)

    def _update_info(self):
        items = self.ct.items
        size = sum(items[i]["payload"][1] for i in self.ct.checked if i in items)
        text = T('Найдено: {0}').format(len(items))
        if len(items) >= self.MAX_ITEMS:
            text += T(' (показаны первые {0})').format(self.MAX_ITEMS)
        text += T('   •   Отмечено: {0} ({1})').format(len(self.ct.checked), fmt_size(size))
        if self.scanning:
            text = T("Поиск…   ") + text
        self.info.config(text=text)

    # ---------- поиск ----------
    def _folders(self):
        folders = []
        for cat in CATEGORIES.values():
            if cat.get("special") or cat.get("match"):
                continue
            if cat.get("admin") and not self.app.admin:
                continue
            folders.extend(cat["paths"])
        folders.extend(self.extra_dirs)
        return list(dict.fromkeys(folders))

    def add_dir(self):
        d = filedialog.askdirectory(parent=self, title=T("Папка для поиска особых файлов"))
        if not d:
            return
        d = os.path.normpath(d)
        if is_protected_path(d, is_dir=True):
            messagebox.showwarning(
                T("Папка защищена"),
                T("Эта папка относится к Windows, Program Files или загрузчику.\n"
                "Удаление файлов в ней может сломать систему, поэтому она недоступна."),
                parent=self)
            return
        if d not in self.extra_dirs:
            self.extra_dirs.append(d)
        self.rescan()

    def rescan(self):
        if self.scanning or self.deleting:
            return
        self.scanning = True
        self.ct.clear()
        self._update_info()
        threading.Thread(target=self._scan_worker, args=(self._folders(),),
                         daemon=True).start()

    def _scan_worker(self, folders):
        for path, size, kinds in iter_special_files(folders, self.MAX_ITEMS, lambda: self.stop):
            self.q.put(("item", path, size, kinds))
        self.q.put(("done",))

    # ---------- действия ----------
    def _chosen(self):
        items = self.ct.items
        return [(i, items[i]["payload"][0], items[i]["payload"][1])
                for i in self.ct.checked if i in items]

    def to_whitelist(self):
        chosen = self._chosen()
        if not chosen:
            messagebox.showinfo(T("Особые файлы"), T("Ничего не отмечено."), parent=self)
            return
        set_whitelist(get_whitelist() + [p for _i, p, _s in chosen])
        self.ct.remove([i for i, _p, _s in chosen])
        self._update_info()
        self.app.on_whitelist_changed()

    def delete_selected(self):
        if self.scanning or self.deleting:
            return
        chosen = self._chosen()
        if not chosen:
            messagebox.showinfo(T("Особые файлы"), T("Ничего не отмечено."), parent=self)
            return
        total = sum(c[2] for c in chosen)
        force = self.var_force.get() and self.app.admin
        text = (T('Удалить отмеченные файлы: {0} шт. (≈ {1})?\n\nЭто действие необратимо — файлы не попадут в корзину.').format(len(chosen), fmt_size(total)))
        if force:
            text += (T("\n\nПри отказе в доступе для файла будет изменён владелец "
                     "и выданы права администраторам."))
        if not messagebox.askyesno(T("Подтверждение"), text, parent=self, icon="warning"):
            return
        self.deleting = True
        self.info.config(text=T("Удаление…"))
        threading.Thread(target=self._delete_worker, args=(chosen, force), daemon=True).start()

    def _delete_worker(self, chosen, force):
        budget = {"n": 300}
        done, freed, skipped = [], 0, 0
        for iid, path, size in chosen:
            if is_protected_path(path) or is_self_path(path) or is_whitelisted(path):
                skipped += 1
                continue
            if remove_file(path, force, budget):
                done.append(iid)
                freed += size
            else:
                skipped += 1
        self.q.put(("deleted", done, freed, skipped))

    # ---------- сообщения из потоков ----------
    def _poll(self):
        if self.stop:
            return
        try:
            for _ in range(300):
                msg = self.q.get_nowait()
                if msg[0] == "item":
                    _, path, size, kinds = msg
                    self.ct.add(os.path.basename(path), sub=os.path.dirname(path),
                                right=fmt_size(size), tag=", ".join(kinds),
                                payload=(path, size), keys={"size": size}, mid=True)
                elif msg[0] == "done":
                    self.scanning = False
                    self.ct.sort_by("size", True)  # самые крупные — сверху
                    self._update_info()
                elif msg[0] == "deleted":
                    _, done, freed, skipped = msg
                    self.ct.remove(done)
                    self.deleting = False
                    self._update_info()
                    text = T('Удалено файлов: {0}, освобождено {1}.').format(len(done), fmt_size(freed))
                    if skipped:
                        text += T('\nНе удалось удалить: {0} (заняты или нет доступа).').format(skipped)
                    messagebox.showinfo(T("Особые файлы"), text, parent=self)
                    if not self.app.busy:
                        self.app.start_scan()
        except queue.Empty:
            pass
        if self.scanning:
            self._update_info()
        self.after(60, self._poll)

    def _close(self):
        self.stop = True
        self.app.picker = None
        self.destroy()
