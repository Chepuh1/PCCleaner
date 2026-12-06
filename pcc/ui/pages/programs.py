"""Подвкладка «Программы»: список установленных программ, значки, поиск, сортировка и удаление."""

import threading
import tkinter as tk
from tkinter import messagebox

from pcc.i18n import T
from pcc.log import get_log
from pcc.system.programs import (
    iter_installed_programs, list_store_apps, reg_entry_exists, remove_store_app,
    uninstall_program,
)
from pcc.ui import theme as th
from pcc.ui.icons import make_app_icon
from pcc.ui.theme import FONT, S
from pcc.ui.widgets import CheckList, EllipsisLabel, FlatButton
from pcc.utils import fmt_size

log = get_log(__name__)


class ProgramsPage:
    """Подвкладка «Программы»: список установленных программ, значки, поиск, сортировка и удаление.
    Примесь к CleanerApp: методы работают с его атрибутами через self."""

    # ======================= Страница «Программы» =======================
    def _make_search(self, parent, placeholder):
        """Поле поиска с подсказкой внутри. Значение попадает в self.var_search."""
        box = tk.Frame(parent, bg=th.CARD)
        ent = tk.Entry(box, width=26, bg=th.CARD, fg=th.MUTED, insertbackground=th.TEXT,
                       relief="flat", font=(FONT, 10), highlightthickness=0)
        ent.pack(side="left", ipady=S(6), padx=S(12))
        state = {"ph": True}
        ent.insert(0, placeholder)

        def focus_in(_e):
            if state["ph"]:
                ent.delete(0, "end")
                ent.config(fg=th.TEXT)
                state["ph"] = False

        def focus_out(_e):
            if not ent.get():
                ent.insert(0, placeholder)
                ent.config(fg=th.MUTED)
                state["ph"] = True
                self.var_search.set("")

        def key(_e):
            if not state["ph"]:
                self.var_search.set(ent.get())

        ent.bind("<FocusIn>", focus_in)
        ent.bind("<FocusOut>", focus_out)
        ent.bind("<KeyRelease>", key)
        return box

    def _build_apps(self, parent):
        page = tk.Frame(parent, bg=th.BG)
        pad = S(28)
        self.icon_px = S(26)
        self.apps_gen = 0      # номер загрузки списка: старые потоки значков сами останавливаются
        self.apps_iids = []
        self.apps_sort = "name"
        self.var_search = tk.StringVar()
        self.var_search.trace_add("write", lambda *a: self._apps_filter())

        top = tk.Frame(page, bg=th.BG)
        top.pack(fill="x", padx=pad, pady=(S(6), S(8)))
        tk.Label(top, text=T("Установленные программы, игры и приложения"), bg=th.BG, fg=th.TEXT,
                 font=(FONT, 13, "bold")).pack(side="left")
        FlatButton(top, T("Обновить"), self.load_apps, bg=th.CARD_HOVER, hover=th.CARD_HOVER2,
                   fg=th.TEXT, size=10, padx=14, pady=7).pack(side="right")
        self._make_search(top, T("Поиск программы…")).pack(side="right", padx=S(10))

        bar = tk.Frame(page, bg=th.BG)
        bar.pack(fill="x", padx=pad, pady=(0, S(8)))
        tk.Label(bar, text=T("Сортировка:"), bg=th.BG, fg=th.MUTED, font=(FONT, 9)).pack(side="left")
        self.sort_btns = {}
        for key, text in (("name", T("По имени")), ("size", T("По размеру"))):
            b = FlatButton(bar, text, lambda k=key: self._apps_sort(k), size=9, padx=12, pady=5)
            b.pack(side="left", padx=(S(8), 0))
            self.sort_btns[key] = b
        self._style_sort_buttons()
        FlatButton(bar, T("Снять выбор"), lambda: self.apps_list.select_none(), bg=th.CARD,
                   hover=th.CARD_HOVER, fg=th.MUTED, size=9, padx=12, pady=5).pack(side="right")

        bottom = tk.Frame(page, bg=th.BG)
        bottom.pack(side="bottom", fill="x", padx=pad, pady=(0, S(14)))
        brow = tk.Frame(bottom, bg=th.BG)
        brow.pack(fill="x", pady=S(12))  # одинаковый отступ до списка и до карточки ниже
        self.btn_uninstall = FlatButton(brow, T("Удалить выбранные"), self.uninstall_selected,
                                        bg=th.RED, hover=th.RED_HOVER, size=10, padx=18, pady=9)
        self.btn_uninstall.pack(side="right")
        self.apps_info = EllipsisLabel(brow, text="", bg=th.BG, fg=th.ACCENT, font=(FONT, 10, "bold"))
        self.apps_info.pack(side="left", fill="x", expand=True, padx=(0, S(12)))
        qrow = tk.Frame(bottom, bg=th.CARD)
        qrow.pack(fill="x")
        self.var_quiet = tk.BooleanVar(value=False)
        self._option(qrow, T("Тихое удаление, если поддерживается"),
                     T("Без окон деинсталлятора. Строки с замком 🔒 — защищённые компоненты, "
                     "их удалить нельзя"), self.var_quiet, True, None)

        self.apps_list = CheckList(page, on_change=self._apps_changed, row_h=58,
                                   icon_px=self.icon_px, right_w=130)
        self.apps_list.pack(fill="both", expand=True, padx=pad)
        return page

    def _style_sort_buttons(self):
        for key, b in self.sort_btns.items():
            if key == self.apps_sort:
                b.set_style(th.ACCENT, th.ACCENT_HOVER, th.DARK)
            else:
                b.set_style(th.CARD, th.CARD_HOVER, th.MUTED)

    def _apps_sort(self, key):
        self.apps_sort = key
        self._style_sort_buttons()
        self.apps_list.sort_by(key, reverse=(key == "size"))

    def _apps_filter(self):
        q = self.var_search.get().strip().lower()
        pred = (lambda it: q in it["keys"]["name"] or q in it["keys"].get("pub", "")) if q else None
        self.apps_list.apply_filter(pred)

    def _apps_changed(self):
        items = self.apps_list.checked_items()
        size = sum(it["payload"].get("size", 0) for it in items)
        text = T('Программ: {0}   •   Отмечено: {1}').format(len(self.apps_list.items), len(items))
        if size:
            text += f" ({fmt_size(size)})"
        if self.apps_loading:
            text = T("Загрузка…   ") + text
        self.apps_info.config(text=text)

    def load_apps(self):
        if self.apps_loading or self.uninstalling:
            return
        self.apps_loading = True
        self.apps_gen += 1
        self.apps_iids = []
        self.apps_list.clear()
        self._apps_changed()
        threading.Thread(target=self._apps_worker, daemon=True).start()

    def _apps_worker(self):
        try:
            for item in iter_installed_programs():
                self.q.put(("app", item))
            for item in list_store_apps():  # медленнее — идёт после реестра
                self.q.put(("app", item))
        except Exception:
            log.exception("Список программ загружен не полностью")
        self.q.put(("apps_done",))

    def _icons_worker(self, jobs, gen, size):
        """Фоновая загрузка значков: сначала из файлов программ, иначе буква на плашке."""
        cache = {}
        for iid, item in jobs:
            if gen != self.apps_gen:
                return
            try:
                img = make_app_icon(item, size, cache)
            except Exception:
                log.debug("Значок не получен: %s", item.get("name"), exc_info=True)
                img = None
            if img is not None:
                self.q.put(("icon", iid, img, gen))

    def uninstall_selected(self):
        if self.uninstalling or self.apps_loading:
            return
        chosen = [it["payload"] for it in self.apps_list.checked_items()
                  if not it["payload"]["protected"]]
        if not chosen:
            messagebox.showinfo(T("Программы"), T("Ничего не отмечено."))
            return
        names = "\n".join("• " + c["name"] for c in chosen[:10])
        if len(chosen) > 10:
            names += T('\n… и ещё {0}').format(len(chosen) - 10)
        if not messagebox.askyesno(
                T("Удаление программ"),
                T('Будут запущены программы удаления ({0} шт.):\n\n{1}\n\nЭто необратимо. Продолжить?').format(len(chosen), names), icon="warning"):
            return
        self.uninstalling = True
        self.btn_uninstall.set_enabled(False)
        threading.Thread(target=self._uninstall_worker,
                         args=(chosen, self.var_quiet.get(), self.admin), daemon=True).start()

    def _uninstall_worker(self, items, quiet, admin):
        results = []
        for i, item in enumerate(items, 1):
            self.q.put(("apps_status", T('Удаляю ({0}/{1}): {2}…').format(i, len(items), item['name'])))
            try:
                if item["kind"] == "store":
                    ok = remove_store_app(item["full"])
                else:
                    uninstall_program(item, quiet, admin)
                    ok = not reg_entry_exists(item)
            except Exception:
                log.exception("Ошибка при удалении «%s»", item.get("name"))
                ok = False
            results.append((item["name"], ok))
        self.q.put(("uninstall_done", results))
