"""Подвкладка «Автозагрузка»: что запускается вместе с Windows, включение и отключение,
автозапуск самого PCCleaner."""

import os
import subprocess
import threading
import tkinter as tk
from tkinter import messagebox

from pcc.config import IS_WIN, WIN
from pcc.i18n import T
from pcc.log import get_log
from pcc.system.programs import list_store_apps
from pcc.system.startup import (
    get_self_autostart, list_startup_items, set_self_autostart, set_startup_enabled,
)
from pcc.ui import theme as th
from pcc.ui.icons import avatar_image, extract_icon_image, store_icon_image
from pcc.ui.theme import FONT, S
from pcc.ui.widgets import CheckList, EllipsisLabel, FlatButton, Toggle

log = get_log(__name__)

SOURCE_LABELS = {
    "run_user": "Реестр • только вы",
    "run_machine": "Реестр • все пользователи",
    "run_machine32": "Реестр • 32-бит, все",
    "folder_user": "Папка автозагрузки",
    "folder_common": "Общая папка автозагрузки",
    "store": "Microsoft Store",
}


class StartupPage:
    """Подвкладка «Автозагрузка». Примесь к CleanerApp: методы работают с его атрибутами."""

    def _build_startup(self, parent):
        page = tk.Frame(parent, bg=th.BG)
        pad = S(28)
        self.su_loaded = self.su_loading = False
        self.su_gen = 0
        self.su_items = {}  # iid → элемент

        top = tk.Frame(page, bg=th.BG)
        top.pack(fill="x", padx=pad, pady=(S(6), S(8)))
        tk.Label(top, text=T("Автозагрузка"), bg=th.BG, fg=th.TEXT,
                 font=(FONT, 13, "bold")).pack(side="left")
        FlatButton(top, T("Обновить"), self.load_startup, bg=th.CARD_HOVER, hover=th.CARD_HOVER2,
                   fg=th.TEXT, size=10, padx=14, pady=7).pack(side="right")
        FlatButton(top, T("Параметры Windows"), self._su_open_settings, bg=th.CARD,
                   hover=th.CARD_HOVER, fg=th.MUTED, size=9, padx=12, pady=6).pack(
            side="right", padx=(0, S(10)))

        card = tk.Frame(page, bg=th.CARD)
        card.pack(fill="x", padx=pad, pady=(0, S(10)))
        self.var_self_autostart = tk.BooleanVar(value=get_self_autostart() if IS_WIN else False)
        row = tk.Frame(card, bg=th.CARD)
        row.pack(fill="x", padx=S(6), pady=S(4))
        Toggle(row, self.var_self_autostart, command=self._su_toggle_self, bg=th.CARD,
               enabled=IS_WIN).pack(side="left", padx=(S(14), S(10)), pady=S(6))
        box = tk.Frame(row, bg=th.CARD)
        box.pack(side="left", fill="x", expand=True, padx=(0, S(14)))
        EllipsisLabel(box, text=T("Запускать PCCleaner вместе с Windows"), bg=th.CARD, fg=th.TEXT,
                      font=(FONT, 10, "bold")).pack(fill="x")
        EllipsisLabel(box, bg=th.CARD, fg=th.MUTED, font=(FONT, 9),
                      text=T("Свёрнутым, без сканирования диска — чтобы работало автовключение "
                           "игрового режима")).pack(fill="x")

        bottom = tk.Frame(page, bg=th.BG)
        bottom.pack(side="bottom", fill="x", padx=pad, pady=(0, S(14)))
        brow = tk.Frame(bottom, bg=th.BG)
        brow.pack(fill="x", pady=(S(12), 0))
        self.btn_su_off = FlatButton(brow, T("Отключить отмеченные"), lambda: self._su_set(False),
                                     size=10, padx=18, pady=9)
        self.btn_su_off.pack(side="right")
        FlatButton(brow, T("Включить отмеченные"), lambda: self._su_set(True), bg=th.CARD_HOVER,
                   hover=th.CARD_HOVER2, fg=th.TEXT, size=10, padx=16, pady=9).pack(
            side="right", padx=(0, S(8)))
        FlatButton(brow, T("Расположение"), self._su_locate, bg=th.CARD_HOVER,
                   hover=th.CARD_HOVER2, fg=th.TEXT, size=10, padx=14, pady=9).pack(
            side="right", padx=(0, S(8)))
        self.su_info = EllipsisLabel(brow, text="", bg=th.BG, fg=th.ACCENT,
                                     font=(FONT, 10, "bold"))
        self.su_info.pack(side="left", fill="x", expand=True, padx=(0, S(12)))

        self.su_list = CheckList(page, on_change=self._su_changed, row_h=58, icon_px=S(26),
                                 right_w=170)
        self.su_list.pack(fill="both", expand=True, padx=pad)
        return page

    # ---------- загрузка ----------
    def load_startup(self):
        if self.su_loading or not IS_WIN:
            return
        self.su_loading = True
        self.su_gen += 1
        self.su_list.clear()
        self.su_items = {}
        self.su_info.config(text=T("Загрузка…"), fg=th.MUTED)
        threading.Thread(target=self._su_worker, args=(self.su_gen,), daemon=True).start()

    def _su_worker(self, gen):
        try:
            names = {}
            for a in list_store_apps():  # названия и значки приложений Store
                if a.get("family"):
                    names[a["family"].lower()] = (a["name"], a.get("location", ""),
                                                  a.get("publisher", ""))
            items = list_startup_items(names)
        except Exception:
            log.exception("Список автозагрузки не получен")
            items = []
        self.q.put(("startup_items", gen, items))

    def _su_show(self, gen, items):
        if gen != self.su_gen:
            return
        jobs = []
        for it in items:
            sub = " • ".join(x for x in (it.get("publisher"), it["command"]) if x)
            tag = T(SOURCE_LABELS.get(it["source"], it["source"]))
            if not it.get("exists", True):
                tag = T("Файл не найден") + " • " + tag
            elif it.get("admin") and not self.admin:
                tag = "🛡 " + tag
            iid = self.su_list.add(
                it["name"], sub=sub, payload=it,
                right=T("Включено") if it["enabled"] else T("Отключено"),
                right_fg="GREEN" if it["enabled"] else "MUTED", tag=tag,
                locked=bool(it.get("policy")),
                keys={"name": (not it["enabled"], it["name"].lower())})
            self.su_items[iid] = it
            jobs.append((iid, it))
        self.su_list.sort_by("name")
        self.su_loading = False
        self.su_loaded = True
        self._su_changed()
        threading.Thread(target=self._su_icons, args=(jobs, gen, S(26)), daemon=True).start()

    def _su_icons(self, jobs, gen, size):
        for iid, it in jobs:
            if gen != self.su_gen:
                return
            try:
                img = None
                if it.get("exists") and it.get("exe"):
                    img = extract_icon_image(it["exe"], 0, size)
                if img is None and it.get("location") and it["source"] == "store":
                    img = store_icon_image(it["location"], size)
                if img is None:
                    img = avatar_image(it["name"], size)
            except Exception:
                log.debug("Значок автозагрузки не получен: %s", it.get("name"), exc_info=True)
                continue
            self.q.put(("startup_icon", iid, img, gen))

    def _su_changed(self):
        items = list(self.su_items.values())
        on = sum(1 for it in items if it["enabled"])
        text = T("Включено: {0} из {1}").format(on, len(items))
        if self.su_list.checked:
            text += T("   •   Отмечено: {0}").format(len(self.su_list.checked))
        self.su_info.config(text=text, fg=th.ACCENT)

    # ---------- действия ----------
    def _su_selected(self):
        return [it["payload"] for it in self.su_list.checked_items()]

    def _su_set(self, enabled):
        sel = [it for it in self._su_selected() if it["enabled"] != enabled]
        if not self._su_selected():
            messagebox.showinfo(T("Автозагрузка"), T("Отметьте программы в списке."))
            return
        if not sel:
            return
        if not enabled:
            system = [it["name"] for it in sel if it.get("system")]
            text = T("Отключить автозапуск ({0} шт.)?\n\nПрограммы не удаляются: они просто не "
                     "будут запускаться вместе с Windows. Включить обратно можно здесь или в "
                     "Диспетчере задач.").format(len(sel))
            if system:
                text += T("\n\nСреди них компоненты Windows и драйверов: {0}. Например, без "
                          "службы звука может не определяться подключение наушников.").format(
                    ", ".join(system[:4]))
            if not messagebox.askyesno(T("Автозагрузка"), text):
                return
        denied = 0
        for it in sel:
            if not set_startup_enabled(it, enabled):
                denied += 1
        for iid, it in self.su_items.items():
            row = self.su_list.items.get(iid)
            if row:
                row["right"] = T("Включено") if it["enabled"] else T("Отключено")
                row["right_fg"] = "GREEN" if it["enabled"] else "MUTED"
        self.su_list.select_none()
        self._su_changed()
        if denied:
            messagebox.showwarning(
                T("Автозагрузка"),
                T("Не удалось изменить: {0}.\n\nЗаписи для всех пользователей (значок 🛡) "
                  "меняются только с правами администратора.").format(denied))

    def _su_locate(self):
        sel = self._su_selected()
        if not sel:
            messagebox.showinfo(T("Автозагрузка"), T("Отметьте программу в списке."))
            return
        it = sel[0]
        if it["source"] == "store":
            self._su_open_settings()
            return
        target = it["command"] if it["source"].startswith("folder") else it.get("exe")
        if target and os.path.exists(target):
            subprocess.Popen([os.path.join(WIN, "explorer.exe"), "/select,", target])
        else:
            messagebox.showinfo(T("Автозагрузка"), T("Файл программы не найден:\n{0}").format(
                it.get("exe") or it["command"]))

    def _su_open_settings(self):
        try:
            os.startfile("ms-settings:startupapps")
        except OSError:
            log.warning("Не открылись параметры автозагрузки Windows", exc_info=True)

    def _su_toggle_self(self):
        on = self.var_self_autostart.get()
        if not set_self_autostart(on):
            self.var_self_autostart.set(not on)
            messagebox.showerror(T("Автозагрузка"), T("Не удалось изменить автозапуск PCCleaner."))
