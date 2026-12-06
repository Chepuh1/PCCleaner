"""Главное окно: шапка, вкладки, перестройка интерфейса, сообщения из потоков.

Страницы вынесены в примеси (ui/pages), класс CleanerApp собирает их вместе."""

import os
import queue
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox
from tkinter import ttk

from pcc import i18n
from pcc.compat import HAS_PIL, ImageTk
from pcc.config import APP_NAME, IS_WIN
from pcc.engine.categories import CATEGORIES
from pcc.i18n import LANGUAGES, T
from pcc.log import get_log
from pcc.state import load_state
from pcc.system.game_watcher import GameWatcher
from pcc.system.gamemode import game_mode_off, game_mode_state
from pcc.system.games import get_games_cfg, guess_game_name
from pcc.system.monitor import ResourceMonitor
from pcc.system.startup import refresh_self_autostart
from pcc.ui import theme as th
from pcc.ui.graphics import Animator
from pcc.ui.pages.about import AboutPage
from pcc.ui.pages.backup import BackupPage
from pcc.ui.pages.clean import CleanPage
from pcc.ui.pages.perf import PerfPage
from pcc.ui.pages.programs import ProgramsPage
from pcc.ui.pages.startup import StartupPage
from pcc.ui.theme import FONT, S
from pcc.ui.widgets import FlatButton, MiniMeter, Tabs, Tooltip
from pcc.ui.winstyle import app_icon_image, decorate_window, set_app_icon, style_window
from pcc.utils import ease_out, fmt_size
from pcc.winapi import is_admin

log = get_log(__name__)


# ───────────────────────── Главное окно ─────────────────────────
class CleanerApp(AboutPage, CleanPage, PerfPage, ProgramsPage, BackupPage, StartupPage, tk.Tk):
    def __init__(self, start_minimized=False):
        super().__init__()
        th.UI_SCALE = max(1.0, self.winfo_fpixels("1i") / 96.0)
        th.ANIM = Animator(self)
        if th.FONT_SEMI not in tkfont.families(self):
            th.FONT_SEMI = FONT  # нет Segoe UI Semibold — используем обычный Segoe UI

        self.title(APP_NAME)
        self.configure(bg=th.BG)
        w = min(S(1000), self.winfo_screenwidth() - 40)
        h = min(S(900), self.winfo_screenheight() - 90)
        self.geometry(f"{w}x{h}")
        self.minsize(min(S(960), self.winfo_screenwidth() - 40), S(640))

        self.q = queue.Queue()
        self.busy = False
        self.game_busy = False
        self.mem_busy = False
        self.apps_loading = False
        self.apps_loaded = False
        self.uninstalling = False
        self.game_on = bool(load_state().get("game"))
        self._rescan = False
        self.picker = None
        self.wl_window = None
        self.games_window = None
        self.admin = is_admin()
        self.chart_size = S(190)
        self.page = None
        self.pages = {}
        self.last_sys = None

        # данные для плавного отображения: цель (t_*) и текущее значение (v_*)
        self.sizes = {}
        self.vars = {}
        self.size_labels = {}
        self.pct_labels = {}
        self.v_size = {k: 0.0 for k in CATEGORIES}
        self.v_seg = {k: 0.0 for k in CATEGORIES}
        self.t_lbl = {k: 0.0 for k in CATEGORIES}
        self.t_seg = {k: 0.0 for k in CATEGORIES}
        self.v_files = self.t_files = 0.0
        self.v_prog = self.t_prog = 0.0
        self._lbl_txt = {}
        self._files_txt = None

        self._style()
        self._build()
        set_app_icon(self)
        decorate_window(self)

        self.monitor = None
        self.game_watcher = None
        if IS_WIN:
            self.monitor = ResourceMonitor(self.q)
            self.monitor.start()
            # следит за играми из списка и при сворачивании окна (в отличие от монитора)
            self.game_watcher = GameWatcher(self.q, self.admin)
            self.game_watcher.start()
        self.bind("<Unmap>", lambda e: self._set_active(False) if e.widget is self else None)
        self.bind("<Map>", lambda e: self._set_active(True) if e.widget is self else None)
        self.bind_all("<MouseWheel>", self._on_wheel)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self.after(60, self._poll)
        if start_minimized:
            # автозапуск с Windows: окно свёрнуто, диск не сканируем, пока его не откроют
            self.iconify()
            self._scan_on_show = self.bind("<Map>", self._first_show, add="+")
        else:
            self.after(300, self.start_scan)
        if IS_WIN:  # программу перенесли в другую папку — обновим путь в автозапуске
            threading.Thread(target=refresh_self_autostart, daemon=True).start()

    def _first_show(self, e):
        """Окно, запущенное свёрнутым, впервые открыли — теперь можно сканировать диск."""
        if e.widget is not self:
            return
        self.unbind("<Map>", self._scan_on_show)
        self.bind("<Map>", lambda ev: self._set_active(True) if ev.widget is self else None)
        self.after(300, self.start_scan)

    def report_callback_exception(self, exc, val, tb):
        """Ошибка в обработчике кнопки, таймере и т. п.: tkinter печатает её в консоль,
        которой у .exe нет. Пишем в журнал — окно продолжает работать."""
        log.error("Ошибка в обработчике интерфейса", exc_info=(exc, val, tb))

    def _set_active(self, value):
        if self.monitor:
            (self.monitor.active.set if value else self.monitor.active.clear)()

    def _on_close(self):
        if getattr(self, "bk_busy", False):
            if not messagebox.askyesno(T("Бэкап"), T("Сейчас создаётся бэкап. Прервать его и выйти?\n\n"
                                                "Незаконченный архив будет удалён.")):
                return
            self.bk_stop.set()
            if self.bk_thread:
                self.bk_thread.join(timeout=5)  # даём потоку удалить «.part»
        if not self._close_game_mode():
            return
        if self.monitor:
            self.monitor.stop_flag = True
        self.destroy()

    def _close_game_mode(self):
        """При выходе: автоматический игровой режим без PCCleaner сам не выключится.
        Игра закрыта — возвращаем настройки; ещё идёт — спрашиваем. False — выход отменён."""
        w = self.game_watcher
        if w:
            w.stop_flag.set()
        st = game_mode_state() if IS_WIN else None
        if not st or not st.get("auto"):
            return True
        running = w._running(get_games_cfg()["profiles"]) if w else {}
        if running:
            ans = messagebox.askyesnocancel(
                T("Игровой режим"),
                T("Игра «{0}» ещё запущена, игровой режим включён для неё автоматически.\n\n"
                  "Вернуть обычные настройки сейчас?\n\n"
                  "Да — вернуть сейчас.\nНет — оставить; настройки вернутся при следующем "
                  "запуске PCCleaner.").format(guess_game_name(st["auto"])))
            if ans is None:
                if w:  # передумали выходить — продолжаем следить
                    self.game_watcher = GameWatcher(self.q, self.admin)
                    self.game_watcher.start()
                return False
            if not ans:
                return True
        game_mode_off()
        return True

    # ---------- оформление ----------
    def _style(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure("Modern.Horizontal.TProgressbar",
                    troughcolor=th.CARD, background=th.ACCENT, bordercolor=th.CARD,
                    lightcolor=th.ACCENT, darkcolor=th.ACCENT, thickness=S(10))
        s.configure("Vertical.TScrollbar", background=th.CARD_HOVER, troughcolor=th.BG,
                    bordercolor=th.BG, arrowcolor=th.MUTED, lightcolor=th.CARD_HOVER,
                    darkcolor=th.CARD_HOVER, gripcount=0)
        s.configure("Dark.Treeview", background=th.CARD, fieldbackground=th.CARD,
                    foreground=th.TEXT, bordercolor=th.CARD, borderwidth=0,
                    rowheight=S(28), font=(FONT, 10))
        s.layout("Dark.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        s.configure("Dark.Treeview.Heading", background=th.CARD_HOVER, foreground=th.TEXT,
                    relief="flat", font=(FONT, 10, "bold"), padding=S(6))
        s.map("Dark.Treeview.Heading", background=[("active", th.CARD_HOVER2)])
        s.map("Dark.Treeview", background=[("selected", th.SELECTED)],
              foreground=[("selected", th.TEXT)])

    def _build(self):
        pad = S(28)

        # Шапка
        header = tk.Frame(self, bg=th.BG)
        header.pack(fill="x", padx=pad, pady=(S(18), S(2)))
        self.btn_lang = FlatButton(header, f"🌐  {dict(LANGUAGES)[i18n.LANG]}  ▾", self.open_lang_menu,
                                   bg=th.CARD_HOVER, hover=th.CARD_HOVER2, fg=th.TEXT, size=10,
                                   padx=16, pady=8)
        self.btn_lang.pack(side="right")
        self.lang_menu = None
        left = tk.Frame(header, bg=th.BG)
        left.pack(side="left")
        brand = tk.Frame(left, bg=th.BG)
        brand.pack(anchor="w")
        if HAS_PIL:  # фирменный значок — тот же, что в заголовке окна, на панели задач и у .exe
            self._brand_icon = ImageTk.PhotoImage(app_icon_image(S(34)))
            tk.Label(brand, image=self._brand_icon, bg=th.BG).pack(side="left", padx=(0, S(12)))
            title = APP_NAME
        else:
            title = "🧹  " + APP_NAME
        tk.Label(brand, text=title, bg=th.BG, fg=th.TEXT, font=(FONT, 22, "bold")).pack(side="left")
        if self.admin:
            tk.Label(left, text=T("✔ Запущено от администратора"), bg=th.BG, fg=th.GREEN,
                     font=(FONT, 10)).pack(anchor="w", pady=(S(2), 0))
            self.btn_unadmin = FlatButton(header, T("🛡  Выйти из режима администратора"),
                                          self.leave_admin, bg=th.CARD_HOVER, hover=th.CARD_HOVER2,
                                          fg=th.TEXT, size=10, padx=16, pady=8)
            self.btn_unadmin.pack(side="right", padx=(0, S(8)))
        else:
            tk.Label(left, text=T("Стандартные права — часть функций ограничена"), bg=th.BG,
                     fg=th.MUTED, font=(FONT, 10)).pack(anchor="w", pady=(S(2), 0))
            FlatButton(header, T("🛡  Права администратора"), self.relaunch_admin,
                       bg=th.CARD_HOVER, hover=th.CARD_HOVER2, fg=th.TEXT, size=10,
                       padx=16, pady=8).pack(side="right", padx=(0, S(8)))
        # Порядок справа налево: язык, права администратора, тема 🎨, «О приложении» ℹ
        self.btn_theme = FlatButton(header, "🎨", self.open_theme_menu, bg=th.CARD_HOVER,
                                    hover=th.CARD_HOVER2, fg=th.TEXT, size=10, padx=8, pady=8)
        self.btn_theme.pack(side="right", padx=(0, S(8)))
        Tooltip(self.btn_theme).text = T("Тема оформления")
        self.theme_menu = None
        self.btn_about = FlatButton(header, "ℹ", lambda: self.show_page("about"),
                                    bg=th.CARD_HOVER, hover=th.CARD_HOVER2, fg=th.TEXT, size=10,
                                    padx=8, pady=8)  # высота как у соседних кнопок
        self.btn_about.pack(side="right", padx=(0, S(8)))
        Tooltip(self.btn_about).text = T("О приложении")

        # Вкладки и мини-индикаторы нагрузки
        bar = tk.Frame(self, bg=th.BG)
        bar.pack(fill="x", padx=pad, pady=(S(10), S(6)))
        self.tabs = Tabs(bar, [("clean", T("🧹  Очистка")), ("perf", T("⚡  Производительность")),
                               ("files", T("📁  Файловый менеджер"))],
                         self.show_page)
        self.tabs.pack(side="left")
        meters = tk.Frame(bar, bg=th.BG)
        meters.pack(side="right")
        self.mini = {}
        for key in ("CPU", "GPU", "RAM"):
            m = MiniMeter(meters, key)
            m.pack(side="left", padx=(S(12), 0))
            self.mini[key] = m

        self.host = tk.Frame(self, bg=th.BG)
        self.host.pack(fill="both", expand=True)
        self.pages["clean"] = self._build_clean(self.host)
        self.pages["perf"] = self._build_perf(self.host)
        self.pages["files"] = self._build_files(self.host)
        self.pages["about"] = self._build_about(self.host)
        self.tabs.select("clean")

    def show_page(self, key):
        for p in self.pages.values():
            p.pack_forget()
        self.pages[key].pack(fill="both", expand=True)
        self.page = key
        self.top_page = key
        if key == "about":  # раздел открыт кнопкой в шапке: вкладки снизу не подсвечиваем
            self.tabs.select(None, call=False)
            self.btn_about.set_style(th.ACCENT, th.ACCENT_HOVER, th.DARK)
        else:
            self.btn_about.set_style(th.CARD_HOVER, th.CARD_HOVER2, th.TEXT)
        if key == "files":  # self.page = видимый раздел: "apps" или "backup"
            self.show_sub(self.files_sub)
        if key == "perf" and self.last_sys:
            self._apply_gauges(*self.last_sys)

    # ======================= Раздел «Файловый менеджер» =======================
    def _build_files(self, parent):
        """Раздел с подвкладками «Программы», «Автозагрузка» и «Бэкап»."""
        page = tk.Frame(parent, bg=th.BG)
        bar = tk.Frame(page, bg=th.BG)
        bar.pack(fill="x", padx=S(28), pady=(S(2), S(4)))
        self.sub_tabs = Tabs(bar, [("apps", T("📦  Программы")), ("startup", T("🚀  Автозагрузка")),
                                   ("backup", T("💾  Бэкап"))],
                             self.show_sub, size=9, padx=14, pady=6, active=th.CARD_HOVER2,
                             active_hover=th.CARD_HOVER2, active_fg=th.TEXT)
        self.sub_tabs.pack(side="left")
        self.files_host = tk.Frame(page, bg=th.BG)
        self.files_host.pack(fill="both", expand=True)
        self.sub_pages = {"apps": self._build_apps(self.files_host),
                          "startup": self._build_startup(self.files_host),
                          "backup": self._build_backup(self.files_host)}
        self.files_sub = "apps"
        self.sub_tabs.select("apps", call=False)
        return page

    def show_sub(self, key):
        self.files_sub = key
        self.sub_tabs.select(key, call=False)
        for p in self.sub_pages.values():
            p.pack_forget()
        self.sub_pages[key].pack(fill="both", expand=True)
        self.page = key
        if key == "apps" and not self.apps_loaded:
            self.load_apps()
        if key == "startup" and not self.su_loaded:
            self.load_startup()

    def _on_wheel(self, e):
        """Прокрутка списка категорий — только когда курсор над ним."""
        if self.page != "clean":
            return
        w = self.winfo_containing(e.x_root, e.y_root)
        while w is not None:
            if w is self.list_holder:
                self.list_canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")
                return
            w = getattr(w, "master", None)

    # ---------- перестройка интерфейса на лету ----------
    def _set_alpha(self, a):
        try:
            self.attributes("-alpha", max(0.0, min(1.0, a)))
        except tk.TclError:
            pass

    def _smooth_rebuild(self, apply):
        """Окно чуть «приглушается», интерфейс перестраивается и плавно проявляется снова."""
        dim, t_out, t_in = 0.25, 0.09, 0.16
        t0 = time.perf_counter()

        def fade_out(now, _dt):
            t = min(1.0, (now - t0) / t_out)
            self._set_alpha(1.0 - (1.0 - dim) * t)
            if t < 1.0:
                return True
            self.after(1, swap)
            return False

        def swap():
            apply()
            self.rebuild_ui()
            self.update_idletasks()
            t1 = time.perf_counter()

            def fade_in(now, _dt):
                t = ease_out((now - t1) / t_in)
                self._set_alpha(dim + (1.0 - dim) * t)
                return t < 1.0

            th.ANIM.run("ui_fade", fade_in)

        th.ANIM.run("ui_fade", fade_out)

    def rebuild_ui(self):
        """Пересоздаёт все виджеты в текущей теме и на текущем языке, сохраняя состояние:
        открытый раздел, результаты сканирования, переключатели, список программ и бэкап."""
        for w in (self.picker, self.wl_window):  # дочерние окна просто закрываем
            if w is not None:
                try:
                    w._close()
                except tk.TclError:
                    pass
        if getattr(self, "_bk_save_job", None):  # несохранённые поля бэкапа — сохраняем сейчас
            self.after_cancel(self._bk_save_job)
            self._bk_fields_commit()
        keep = {
            "page": getattr(self, "top_page", "clean"),
            "sub": getattr(self, "files_sub", "apps"),
            "cats": {k: v.get() for k, v in self.vars.items()},
            "hidden": self.var_hidden.get(), "force": self.var_force.get(),
            "deep": self.var_deep.get(), "quiet": self.var_quiet.get(),
            "apps": [it for _iid, it in self.apps_iids] if self.apps_loaded else None,
            "apps_sort": self.apps_sort, "apps_gen": self.apps_gen,
            "bk_last": getattr(self, "bk_last", None),
            "status_done": bool(self.sizes),
        }
        for child in self.winfo_children():
            child.destroy()
        self.pages = {}
        self._lbl_txt = {}
        self._files_txt = None
        self.configure(bg=th.BG)
        self._style()
        self._build()
        style_window(self)  # заголовок и рамка окна Windows — в цвет новой темы

        for k, v in keep["cats"].items():
            if k in self.vars and self.vars[k].get() != v:
                self.vars[k].set(v)
        self.var_hidden.set(keep["hidden"])
        self.var_force.set(keep["force"])
        self.var_deep.set(keep["deep"])
        self.var_quiet.set(keep["quiet"])
        self.bk_last = keep["bk_last"]
        self.apps_gen = keep["apps_gen"] + 1  # старые потоки значков сами остановятся
        self.apps_sort = keep["apps_sort"]
        self._style_sort_buttons()
        if keep["apps"] is not None:
            for item in keep["apps"]:
                self._handle(("app", item))
            self._handle(("apps_done",))
        self.v_size = {k: 0.0 for k in CATEGORIES}  # диаграмма и числа «доедут» анимацией
        self.v_seg = {k: 0.0 for k in CATEGORIES}
        self.v_files = 0.0
        self.refresh_view()
        if keep["status_done"]:
            self.status.config(text=T("Сканирование завершено"), fg=th.GREEN)
        self.files_sub = keep["sub"]
        self.tabs.select(keep["page"]) if keep["page"] in self.tabs.buttons \
            else self.show_page(keep["page"])
        if self.last_sys:
            self._handle(("sys",) + tuple(self.last_sys))

    # ======================= Сообщения из потоков =======================
    def _poll(self):
        try:
            for _ in range(300):
                msg = self.q.get_nowait()
                self._handle(msg)
        except queue.Empty:
            pass
        self.after(60, self._poll)

    def _handle(self, msg):
        kind = msg[0]
        if kind == "scan":
            _, key, size, count, pct = msg
            self.sizes[key] = (size, count)
            self.t_prog = pct
            self.refresh_view()
        elif kind == "scan_done":
            self._set_busy(False)
            self.status.config(text=T("Сканирование завершено"), fg=th.GREEN)
            self.refresh_view()
            if self._rescan:
                self._rescan = False
                self.start_scan()
        elif kind == "status":
            self.status.config(text=msg[1], fg=th.MUTED)
        elif kind == "progress":
            self.t_prog = msg[1]
            th.ANIM.run("view", self._view_step)
        elif kind == "clean_done":
            _, freed, skipped = msg
            text = T('Готово! Освобождено {0}').format(fmt_size(freed))
            if skipped:
                text += T('  (пропущено файлов: {0} — заняты, защищены или в белом списке)').format(skipped)
            self._set_busy(False)
            self.start_scan()
            self.status.config(text=text, fg=th.GREEN)
        elif kind == "sys":
            _, cpu, gpu, load, total, avail = msg
            self.last_sys = (cpu, gpu, load, total, avail)
            self.mini["CPU"].set(cpu)
            self.mini["GPU"].set(gpu)
            self.mini["RAM"].set(load)
            if self.page == "perf":
                self._apply_gauges(*self.last_sys)
        elif kind == "mem_done":
            self.mem_busy = False
            self.btn_mem.set_enabled(True)
            res = msg[1]
            if "error" in res:
                self.mem_result.config(text=T('Ошибка: {0}').format(res['error']), fg=th.RED)
            else:
                text = (T('Освобождено ≈ {0}  •  обработано процессов: {1}  •  защищено: {2}').format(fmt_size(res['freed']), res['trimmed'], res['protected']))
                if res["deep"] is True:
                    text += T("  •  кэш Windows сброшен")
                elif res["deep"] is False:
                    text += T("  •  кэш Windows сбросить не удалось")
                self.mem_result.config(text=text, fg=th.GREEN)
        elif kind == "game_done":
            _, turn_on, ok, lines = msg
            self.game_busy = False
            self.btn_game.set_enabled(True)
            if ok:
                self.game_on = turn_on
            self._refresh_game_button()
            self.game_result.config(
                text=(T("Игровой режим включён") if turn_on else T("Игровой режим выключен"))
                if ok else T("Не удалось изменить игровой режим"), fg=th.GREEN if ok else th.RED)
            messagebox.showinfo(T("Игровой режим"), "\n".join(lines))
        elif kind == "game_auto":
            # Автовключение: без всплывающих окон — они бы перехватили фокус у запускаемой игры.
            _, turn_on, name, ok, _lines = msg
            self.game_on = bool(game_mode_state())
            if not self.game_busy:
                self._refresh_game_button()
            if not ok:
                text, fg = T("Не удалось изменить игровой режим"), th.RED
            elif turn_on:
                text, fg = T("🎮  Включён автоматически: {0}").format(name), th.GREEN
            else:
                text, fg = T("{0} закрыта — настройки возвращены").format(name), th.MUTED
            self.game_result.config(text=text, fg=fg)
        elif kind == "app":
            item = msg[1]
            sub = " • ".join(x for x in (item["publisher"], item["version"]) if x)
            iid = self.apps_list.add(
                item["name"], sub=sub,
                right=fmt_size(item["size"]) if item["size"] else "",
                tag="Microsoft Store" if item["kind"] == "store" else T("Программа"),
                payload=item, locked=item["protected"],
                keys={"size": item["size"], "pub": item["publisher"].lower()})
            self.apps_iids.append((iid, item))
            if item.get("_icon") is not None:  # значок уже был загружен (перестройка интерфейса)
                self.apps_list.set_image(iid, ImageTk.PhotoImage(item["_icon"]))
        elif kind == "apps_done":
            self.apps_loading = False
            self.apps_loaded = True
            self.apps_list.sort_by(self.apps_sort, reverse=(self.apps_sort == "size"))
            self._apps_filter()
            self._apps_changed()
            jobs = [(iid, it) for iid, it in self.apps_iids if it.get("_icon") is None]
            if HAS_PIL and jobs:
                threading.Thread(target=self._icons_worker,
                                 args=(jobs, self.apps_gen, self.icon_px),
                                 daemon=True).start()
        elif kind == "icon":
            _, iid, img, gen = msg
            if gen == self.apps_gen:
                it = self.apps_list.items.get(iid)
                if it:
                    it["payload"]["_icon"] = img  # пригодится при смене темы/языка
                self.apps_list.set_image(iid, ImageTk.PhotoImage(img))
        elif kind == "startup_items":
            self._su_show(msg[1], msg[2])
        elif kind == "startup_icon":
            _, iid, img, gen = msg
            if gen == self.su_gen:
                self.su_list.set_image(iid, ImageTk.PhotoImage(img))
        elif kind == "apps_status":
            self.apps_info.config(text=msg[1])
        elif kind == "bk_size":
            _, gen, path, size, count = msg
            if gen == self.bk_gen:
                self.bk_sizes[path] = (size, count)
                for it in self.bk_list.items.values():
                    if it["payload"]["path"] == path:
                        it["right"] = fmt_size(size)
                        it["tag"] = T('Папка • {0}').format(count) if os.path.isdir(path) else T("Файл")
                self.bk_list._schedule()
                self._bk_update_info()
        elif kind == "bk_progress":
            if self.bk_busy and not self.bk_stop.is_set():
                self.bk_progress.config(value=msg[1])
                self.bk_status.config(text=msg[2], fg=th.MUTED)
        elif kind == "bk_done":
            self._bk_finish(msg[1])
        elif kind == "uninstall_done":
            results = msg[1]
            self.uninstalling = False
            self.btn_uninstall.set_enabled(True)
            okc = sum(1 for _n, ok in results if ok)
            lines = [f"{'✔' if ok else '✖'} {n}" for n, ok in results[:15]]
            if len(results) > 15:
                lines.append(T('… и ещё {0}').format(len(results) - 15))
            tail = (T("\n\n✖ — программа не удалена: отмена, ошибка или нужно подтверждение "
                    "в самой программе (например, в Steam).")) if okc < len(results) else ""
            messagebox.showinfo(T("Удаление программ"),
                                T('Удалено: {0} из {1}\n\n').format(okc, len(results)) + "\n".join(lines) + tail)
            self.load_apps()
