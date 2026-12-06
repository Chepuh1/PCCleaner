"""Страница «Очистка»: категории, диаграмма, сканирование и удаление, окна белого списка и особых файлов."""

import concurrent.futures as cf
import ctypes
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox
from tkinter import ttk

from pcc import i18n
from pcc.config import APP_NAME, FROZEN
from pcc.engine.categories import CATEGORIES
from pcc.engine.scan import clean_category, scan_category
from pcc.engine.whitelist import get_whitelist
from pcc.i18n import LANGUAGES, T, apply_language
from pcc.launch import launch_unelevated, self_command
from pcc.log import get_log
from pcc.state import load_state, save_state
from pcc.system.memory import list_processes
from pcc.ui import theme as th
from pcc.ui.graphics import draw_ring
from pcc.ui.theme import FONT, S, THEMES, apply_theme
from pcc.ui.widgets import Dropdown, EllipsisLabel, FlatButton, SmoothProgress, Toggle
from pcc.ui.windows import FilePicker, WhitelistWindow
from pcc.utils import approach, fmt_size

log = get_log(__name__)


class CleanPage:
    """Страница «Очистка»: категории, диаграмма, сканирование и удаление, окна белого списка и особых файлов.
    Примесь к CleanerApp: методы работают с его атрибутами через self."""

    # ======================= Страница «Очистка» =======================
    def _build_clean(self, parent):
        page = tk.Frame(parent, bg=th.BG)
        pad = S(28)

        summary = tk.Frame(page, bg=th.CARD)
        summary.pack(fill="x", padx=pad, pady=S(8))
        self.chart = tk.Canvas(summary, width=self.chart_size, height=self.chart_size,
                               bg=th.CARD, highlightthickness=0)
        self.chart.pack(side="left", padx=(S(20), S(10)), pady=S(14))
        stats = tk.Frame(summary, bg=th.CARD)
        stats.pack(side="left", fill="both", expand=True, padx=(S(10), S(20)), pady=S(14))
        tk.Label(stats, text=T("ОБЩАЯ СТАТИСТИКА"), bg=th.CARD, fg=th.MUTED,
                 font=(FONT, 9, "bold")).pack(anchor="w")

        def stat(caption, color, size=16, ellipsis=False):
            tk.Label(stats, text=caption, bg=th.CARD, fg=th.MUTED,
                     font=(FONT, 9)).pack(anchor="w", pady=(S(10), 0))
            if ellipsis:  # длинный текст обрезается «…», полный — в подсказке
                lbl = EllipsisLabel(stats, text="—", bg=th.CARD, fg=color,
                                    font=(FONT, size, "bold"))
                lbl.pack(fill="x")
            else:
                lbl = tk.Label(stats, text="—", bg=th.CARD, fg=color, justify="left",
                               font=(FONT, size, "bold"))
                lbl.pack(anchor="w")
            return lbl

        self.stat_files = stat(T("Файлов к удалению"), th.ACCENT)
        self.stat_cats = stat(T("Выбрано категорий"), th.GREEN)
        self.stat_top = stat(T("Больше всего места занимает"), th.AMBER, 12, True)

        # нижняя панель пакуется раньше списка — всегда видна
        bottom = tk.Frame(page, bg=th.BG)
        bottom.pack(side="bottom", fill="x", padx=pad, pady=(0, S(14)))

        buttons = tk.Frame(bottom, bg=th.BG)
        buttons.pack(side="bottom", fill="x", pady=(S(10), 0))
        self.btn_clean = FlatButton(buttons, T("Очистить"), self.confirm_clean, padx=20)
        self.btn_clean.pack(side="right")
        self.btn_scan = FlatButton(buttons, T("Сканировать"), self.start_scan,
                                   bg=th.CARD_HOVER, hover=th.CARD_HOVER2, fg=th.TEXT, padx=16)
        self.btn_scan.pack(side="left")
        self.btn_pick = FlatButton(buttons, T("📂  Особые файлы"), self.open_picker,
                                   bg=th.CARD_HOVER, hover=th.CARD_HOVER2, fg=th.TEXT, padx=16)
        self.btn_pick.pack(side="left", padx=(S(8), 0))
        self.btn_wl = FlatButton(buttons, "", self.open_whitelist,
                                 bg=th.CARD_HOVER, hover=th.CARD_HOVER2, fg=th.TEXT, padx=16)
        self.btn_wl.pack(side="left", padx=(S(8), 0))
        self._refresh_wl_button()

        prog = tk.Frame(bottom, bg=th.BG)
        prog.pack(side="bottom", fill="x", pady=(S(10), 0))
        self.progress = SmoothProgress(prog)
        self.progress.pack(fill="x")
        self.status = EllipsisLabel(prog, text=T("Готов к работе"), bg=th.BG, fg=th.MUTED,
                                    font=(FONT, 10))
        self.status.pack(fill="x", pady=(S(6), 0))

        opts = tk.Frame(bottom, bg=th.CARD)
        opts.pack(side="bottom", fill="x", pady=(S(8), 0))
        self.var_hidden = tk.BooleanVar(value=False)
        self.var_force = tk.BooleanVar(value=False)
        self._option(opts, T("Удалять скрытые и системные файлы"),
                     T("Файлы с атрибутами «скрытый» и «системный» внутри выбранных папок"),
                     self.var_hidden, True, self.on_hidden_toggle)
        self._option(opts, T("Принудительное удаление защищённых файлов"),
                     T("Получение доступа через права администратора (takeown / icacls)")
                     if self.admin else T("Требуется запуск от администратора"),
                     self.var_force, self.admin, None)

        # список категорий с прокруткой
        self.list_holder = tk.Frame(page, bg=th.BG)
        self.list_holder.pack(fill="both", expand=True, padx=pad)
        self.list_canvas = tk.Canvas(self.list_holder, bg=th.BG, highlightthickness=0,
                                     height=S(160))
        sb = ttk.Scrollbar(self.list_holder, orient="vertical", command=self.list_canvas.yview)
        self.list_canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.list_canvas.pack(side="left", fill="both", expand=True)
        inner = tk.Frame(self.list_canvas, bg=th.BG)
        win = self.list_canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: self.list_canvas.configure(
            scrollregion=self.list_canvas.bbox("all")))
        self.list_canvas.bind("<Configure>",
                              lambda e: self.list_canvas.itemconfigure(win, width=e.width))

        for key, cat in CATEGORIES.items():
            locked = bool(cat.get("admin")) and not self.admin
            row = tk.Frame(inner, bg=th.CARD)
            row.pack(fill="x", pady=S(2), padx=(0, S(6)))
            tk.Frame(row, bg=th.COLORS[key], width=S(5)).pack(side="left", fill="y")
            var = tk.BooleanVar(value=not locked and not cat.get("default_off"))
            self.vars[key] = var
            Toggle(row, var, command=self.refresh_view, bg=th.CARD,
                   enabled=not locked).pack(side="left", padx=(S(12), S(10)), pady=S(9))
            pct = tk.Label(row, text="", bg=th.CARD, fg=th.COLORS[key], width=5, anchor="e",
                           font=(FONT, 10, "bold"))
            pct.pack(side="right", padx=(0, S(14)))
            self.pct_labels[key] = pct
            lbl = tk.Label(row, text="…", bg=th.CARD, fg=th.TEXT, width=9, anchor="e",
                           font=(FONT, 11, "bold"))
            lbl.pack(side="right", padx=S(6))  # фиксированная ширина: числа не «прыгают»
            self.size_labels[key] = lbl
            info = tk.Frame(row, bg=th.CARD)
            info.pack(side="left", fill="x", expand=True)
            EllipsisLabel(info, text=T(cat["title"]), bg=th.CARD, fg=th.MUTED if locked else th.TEXT,
                          font=(FONT, 11, "bold")).pack(fill="x")
            desc = T(cat["desc"]) + (T("  •  нужны права администратора") if locked else "")
            EllipsisLabel(info, text=desc, bg=th.CARD, fg=th.MUTED, font=(FONT, 9)).pack(fill="x")
        return page

    def _option(self, parent, title, desc, var, enabled, command):
        row = tk.Frame(parent, bg=th.CARD)
        row.pack(fill="x")
        Toggle(row, var, command=command, bg=th.CARD, enabled=enabled).pack(
            side="left", padx=(S(14), S(10)), pady=S(8))
        info = tk.Frame(row, bg=th.CARD)
        info.pack(side="left", fill="x", expand=True)
        EllipsisLabel(info, text=title, bg=th.CARD, fg=th.TEXT if enabled else th.MUTED,
                      font=(FONT, 10, "bold")).pack(fill="x")
        EllipsisLabel(info, text=desc, bg=th.CARD, fg=th.MUTED, font=(FONT, 9)).pack(fill="x")

    # ---------- плавное отображение данных ----------
    def refresh_view(self):
        """Пересчитывает цели для анимации: диаграмма, числа и проценты меняются плавно."""
        selected = [k for k, v in self.vars.items() if v.get()]
        get = lambda k: self.sizes.get(k, (0, 0))
        total = sum(get(k)[0] for k in selected)
        self.t_files = float(sum(get(k)[1] for k in selected)) if self.sizes else 0.0
        self.t_lbl = {k: float(get(k)[0]) for k in CATEGORIES}
        self.t_seg = {k: float(get(k)[0]) if k in selected else 0.0 for k in CATEGORIES}

        self.stat_cats.config(text=T('{0} из {1}').format(len(selected), len(CATEGORIES)))
        top = max(selected, key=lambda k: get(k)[0], default=None)
        has_top = top is not None and get(top)[0] > 0
        self.stat_top.config(
            text=f"{T(CATEGORIES[top]['title'])} — {fmt_size(get(top)[0])}" if has_top else "—")
        for key, lbl in self.pct_labels.items():
            size = get(key)[0]
            if key in selected and total > 0 and size > 0:
                p = size / total * 100
                lbl.config(text="<1%" if p < 1 else f"{p:.0f}%")
            else:
                lbl.config(text="")
        th.ANIM.run("view", self._view_step)

    def _view_step(self, now, dt):
        moving = False
        for k in CATEGORIES:
            a = approach(self.v_size[k], self.t_lbl[k], dt, 10.0, 0.5)
            b = approach(self.v_seg[k], self.t_seg[k], dt, 10.0, 0.5)
            if a != self.t_lbl[k] or b != self.t_seg[k]:
                moving = True
            self.v_size[k], self.v_seg[k] = a, b
            txt = fmt_size(a) if k in self.sizes else "…"
            if self._lbl_txt.get(k) != txt:
                self.size_labels[k].config(text=txt)
                self._lbl_txt[k] = txt
        f = approach(self.v_files, self.t_files, dt, 10.0, 0.5)
        if f != self.t_files:
            moving = True
        self.v_files = f
        ftxt = f"{int(round(f)):,}".replace(",", " ") if self.sizes else "—"
        if ftxt != self._files_txt:
            self.stat_files.config(text=ftxt)
            self._files_txt = ftxt
        p = approach(self.v_prog, self.t_prog, dt, 9.0, 0.05)
        if p != self.t_prog:
            moving = True
        if abs(p - self.v_prog) > 1e-6:
            self.progress.config(value=p)
        self.v_prog = p
        self.draw_chart()
        return moving

    def draw_chart(self):
        c = self.chart
        c.delete("all")
        size = self.chart_size
        cx = cy = size / 2
        vals = [(th.COLORS[k], self.v_seg[k]) for k in CATEGORIES if self.v_seg[k] > 0.5]
        total = sum(v for _, v in vals)
        segs = [(color, v / total * 360) for color, v in vals] if total > 0 else []
        draw_ring(c, size, S(24), S(6), segs, th.CARD, th.CARD_HOVER,
                  gap=2.0 if len(segs) > 1 else 0.0)
        center = fmt_size(total) if self.sizes else "…"
        c.create_text(cx, cy - S(8), text=center, fill=th.TEXT, font=(FONT, 17, "bold"))
        c.create_text(cx, cy + S(16), text=T("к очистке"), fill=th.MUTED, font=(FONT, 9))

    # ---------- сканирование ----------
    def _set_busy(self, value):
        self.busy = value
        self.btn_scan.set_enabled(not value)
        self.btn_clean.set_enabled(not value)

    def on_hidden_toggle(self):
        if self.busy:
            self._rescan = True
        else:
            self.start_scan()

    def on_whitelist_changed(self):
        self._refresh_wl_button()
        if self.busy:
            self._rescan = True
        else:
            self.start_scan()

    def _refresh_wl_button(self):
        n = len(get_whitelist())
        self.btn_wl.config(text=T("🛡  Белый список") + (f" ({n})" if n else ""))

    def start_scan(self):
        if self.busy:
            return
        self._set_busy(True)
        self.sizes.clear()
        self.v_prog = self.t_prog = 0.0
        self.progress.config(value=0)
        self.status.config(text=T("Сканирование…"), fg=th.MUTED)
        self.refresh_view()
        threading.Thread(target=self._scan_worker, args=(self.var_hidden.get(),),
                         daemon=True).start()

    def _scan_worker(self, include_hidden):
        keys = list(CATEGORIES)
        done = 0
        with cf.ThreadPoolExecutor(max_workers=4) as ex:  # папки сканируются параллельно
            futs = {ex.submit(scan_category, CATEGORIES[k], include_hidden): k for k in keys}
            for f in cf.as_completed(futs):
                try:
                    size, count = f.result()
                except Exception:
                    log.exception("Категория «%s» не отсканирована", futs[f])
                    size = count = 0
                done += 1
                self.q.put(("scan", futs[f], size, count, done / len(keys) * 100))
        self.q.put(("scan_done",))

    # ---------- очистка ----------
    def confirm_clean(self):
        if self.busy:
            return
        selected = [k for k, v in self.vars.items() if v.get()]
        if not selected:
            messagebox.showinfo(APP_NAME, T("Ничего не выбрано."))
            return
        total = sum(self.sizes.get(k, (0, 0))[0] for k in selected)
        hidden, force = self.var_hidden.get(), self.var_force.get()
        text = T('Удалить выбранные файлы (≈ {0})?\n\n').format(fmt_size(total))
        text += T("Файлы, которые сейчас используются, будут пропущены.")
        wl = len(get_whitelist())
        if wl:
            text += T('\n• Исключены белым списком: {0}.').format(wl)
        if hidden:
            text += T("\n• Будут удалены скрытые и системные файлы в выбранных папках.")
        if force:
            text += (T("\n• Для защищённых файлов будет изменён владелец и выданы права "
                     "администраторам."))
        if not messagebox.askyesno(T("Подтверждение"), text):
            return
        self._set_busy(True)
        self.v_prog = self.t_prog = 0.0
        self.progress.config(value=0)
        self.status.config(text=T("Очистка…"), fg=th.MUTED)
        threading.Thread(target=self._clean_worker, args=(selected, hidden, force),
                         daemon=True).start()

    def _clean_worker(self, keys, hidden, force):
        freed_total = skipped_total = 0
        budget = {"n": 300}  # ограничение числа «принудительных» попыток за запуск
        n = len(keys)
        for i, key in enumerate(keys):
            self.q.put(("status", T('Очищаю: {0}…').format(T(CATEGORIES[key]['title']))))

            def prog(frac, i=i):
                self.q.put(("progress", (i + frac) / n * 100))

            freed, _removed, skipped = clean_category(
                CATEGORIES[key], hidden, force and self.admin, budget, prog)
            freed_total += freed
            skipped_total += skipped
        self.q.put(("clean_done", freed_total, skipped_total))

    # ---------- окна ----------
    def open_picker(self):
        if self.picker is not None and self.picker.winfo_exists():
            self.picker.lift()
            self.picker.focus_force()
            return
        self.picker = FilePicker(self)

    def open_whitelist(self):
        if self.wl_window is not None and self.wl_window.winfo_exists():
            self.wl_window.lift()
            self.wl_window.focus_force()
            return
        self.wl_window = WhitelistWindow(self)

    def relaunch_admin(self):
        try:
            exe, params = self_command()
            shell = ctypes.windll.shell32.ShellExecuteW
            shell.restype = ctypes.c_void_p
            rc = shell(None, "runas", exe, params, None, 1) or 0
            if rc > 32:
                self._on_close()
        except Exception as e:
            messagebox.showerror(APP_NAME, T('Не удалось запросить права:\n{0}').format(e))

    def _busy_any(self):
        return bool(self.busy or self.uninstalling or self.game_busy or self.mem_busy
                    or getattr(self, "bk_busy", False))

    def leave_admin(self):
        """Перезапуск с обычными правами пользователя (выход из режима администратора)."""
        if self._busy_any():
            messagebox.showinfo(T("Режим администратора"),
                                T("Сейчас выполняется операция (сканирование, очистка, удаление "
                                  "программ или бэкап).\nДождитесь её окончания."))
            return
        if not messagebox.askyesno(T("Режим администратора"),
                                   T("Программа перезапустится с обычными правами (без "
                                     "администратора). Продолжить?")):
            return
        name = os.path.basename(sys.executable).lower()
        before = {pid for pid, n in list_processes() if n.lower() == name}
        try:
            launch_unelevated()
        except Exception as e:
            messagebox.showerror(T("Режим администратора"),
                                 T("Не удалось запустить программу с обычными правами:\n{0}")
                                 .format(e))
            return
        self.btn_unadmin.set_enabled(False)
        self.btn_unadmin.config(text=T("Перезапускаю с обычными правами…"))
        deadline = time.time() + 10

        def wait_new_copy():
            """Закрываемся, только когда новая копия появилась — иначе остаёмся открытыми."""
            started = not FROZEN or any(n.lower() == name and pid not in before
                                        for pid, n in list_processes())
            if started:
                self.after(800, self._on_close)  # даём новой копии показать окно
            elif time.time() < deadline:
                self.after(300, wait_new_copy)
            else:
                self.btn_unadmin.set_enabled(True)
                self.btn_unadmin.config(text=T("🛡  Выйти из режима администратора"))
                messagebox.showwarning(
                    T("Режим администратора"),
                    T("Новая копия программы не запустилась, поэтому это окно остаётся "
                      "открытым.\n\nЗапустите программу заново обычным способом (без «Запуск "
                      "от имени администратора»)."))

        self.after(300, wait_new_copy)

    def open_lang_menu(self):
        """Выпадающий список языков под кнопкой 🌐."""
        if self.lang_menu is not None:
            self.lang_menu.close()
            return
        self.lang_menu = Dropdown(self.btn_lang, LANGUAGES, i18n.LANG, self.switch_language,
                                  on_close=lambda: setattr(self, "lang_menu", None))

    def open_theme_menu(self):
        """Выпадающий список тем под кнопкой 🎨 — с кружками-образцами цветов."""
        if self.theme_menu is not None:
            self.theme_menu.close()
            return
        items = [(k, T(t["title"]), (t["bg"], t["accent"])) for k, t in THEMES.items()]
        self.theme_menu = Dropdown(self.btn_theme, items, th.THEME, self.switch_theme,
                                   on_close=lambda: setattr(self, "theme_menu", None))

    def _switch_blocked(self, title):
        """Во время долгих операций интерфейс не перестраиваем — они пишут в его виджеты."""
        picker_busy = self.picker is not None and (self.picker.deleting or self.picker.scanning)
        if self._busy_any() or self.apps_loading or picker_busy:
            messagebox.showinfo(title, T("Сейчас выполняется операция (сканирование, очистка, "
                                         "удаление программ или бэкап).\nДождитесь её окончания."))
            return True
        return False

    def switch_theme(self, theme):
        """Смена темы без перезапуска: новые цвета + перестройка интерфейса."""
        if theme == th.THEME or self._switch_blocked(T("Тема оформления")):
            return
        st = load_state()
        st["theme"] = theme
        save_state(st)
        self._smooth_rebuild(lambda: apply_theme(theme))

    def switch_language(self, lang):
        """Смена языка без перезапуска: новые тексты + перестройка интерфейса."""
        if lang == i18n.LANG or self._switch_blocked(T("Язык")):
            return
        st = load_state()
        st["lang"] = lang
        save_state(st)
        self._smooth_rebuild(lambda: apply_language(lang))
