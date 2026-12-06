"""Страница «Производительность»: индикаторы нагрузки, очистка памяти, игровой режим, профили игр и аппаратное планирование GPU."""

import threading
import tkinter as tk
from tkinter import messagebox

from pcc.config import IS_WIN
from pcc.i18n import T
from pcc.log import get_log
from pcc.system.gamemode import game_mode_off, game_mode_on
from pcc.system.games import get_games_cfg, save_games_cfg
from pcc.system.gpu import get_hags_state, set_hags
from pcc.system.memory import clean_working_set
from pcc.ui import theme as th
from pcc.ui.games_window import GameProfilesWindow, short_gpu_name
from pcc.ui.theme import FONT, S
from pcc.ui.widgets import EllipsisLabel, FlatButton, RingGauge, Toggle, WrapLabel

log = get_log(__name__)


class PerfPage:
    """Страница «Производительность»: индикаторы нагрузки, очистка памяти, игровой режим, профили игр и аппаратное планирование GPU.
    Примесь к CleanerApp: методы работают с его атрибутами через self."""

    # ======================= Страница «Производительность» =======================
    def _card(self, parent, title):
        card = tk.Frame(parent, bg=th.CARD)
        card.pack(fill="x", padx=S(28), pady=S(8))
        tk.Label(card, text=title, bg=th.CARD, fg=th.MUTED, font=(FONT, 9, "bold")).pack(
            anchor="w", padx=S(20), pady=(S(14), 0))
        return card

    def _build_perf(self, parent):
        page = tk.Frame(parent, bg=th.BG)

        card = self._card(page, T("НАГРУЗКА НА СИСТЕМУ"))
        row = tk.Frame(card, bg=th.CARD)
        row.pack(pady=(S(6), S(12)))
        self.g_cpu = RingGauge(row, T("Процессор"))
        self.g_gpu = RingGauge(row, T("Видеокарта"))
        self.g_ram = RingGauge(row, T("Память"))
        for g in (self.g_cpu, self.g_gpu, self.g_ram):
            g.pack(side="left", padx=S(34))

        mem = self._card(page, T("ОЧИСТКА ОПЕРАТИВНОЙ ПАМЯТИ"))
        WrapLabel(mem, bg=th.CARD, fg=th.TEXT, font=(FONT, 10),
                  text=T("Освобождает неиспользуемую память пользовательских программ (рабочие наборы). "
                       "Не затрагиваются: процессы и службы Windows, оболочка Explorer, антивирус, "
                       "античиты, процессы других сессий и сама программа.")
                  ).pack(fill="x", padx=S(20), pady=(S(6), S(2)))
        self.var_deep = tk.BooleanVar(value=False)
        deep_row = tk.Frame(mem, bg=th.CARD)
        deep_row.pack(fill="x", padx=S(6))
        Toggle(deep_row, self.var_deep, bg=th.CARD, enabled=self.admin).pack(
            side="left", padx=(S(14), S(10)), pady=S(8))
        dbox = tk.Frame(deep_row, bg=th.CARD)
        dbox.pack(side="left", fill="x", expand=True)
        EllipsisLabel(dbox, text=T("Глубокая очистка: сбросить кэш памяти Windows"), bg=th.CARD,
                      fg=th.TEXT if self.admin else th.MUTED,
                      font=(FONT, 10, "bold")).pack(fill="x")
        EllipsisLabel(dbox, bg=th.CARD, fg=th.MUTED, font=(FONT, 9),
                      text=T("Список ожидания; программы могут ненадолго открываться медленнее")
                      if self.admin else T("Требуется запуск от администратора")).pack(fill="x")
        act = tk.Frame(mem, bg=th.CARD)
        act.pack(fill="x", padx=S(20), pady=(S(4), S(14)))
        self.btn_mem = FlatButton(act, T("🧠  Очистить память"), self.clean_memory, size=10,
                                  padx=18, pady=9)
        self.btn_mem.pack(side="left")
        self.mem_result = WrapLabel(act, text="", bg=th.CARD, fg=th.MUTED, font=(FONT, 10))
        self.mem_result.pack(side="left", fill="x", expand=True, padx=S(14))

        gm = self._card(page, T("ИГРОВОЙ РЕЖИМ"))
        WrapLabel(gm, bg=th.CARD, fg=th.TEXT, font=(FONT, 10),
                  text=T("Схема питания «Максимальная производительность», Game Mode Windows, "
                       "отключение фоновой записи игр, прозрачности и анимаций. "
                       "Повторное нажатие возвращает все настройки.")
                  ).pack(fill="x", padx=S(20), pady=(S(6), S(2)))
        cfg = get_games_cfg() if IS_WIN else {"auto": False, "profiles": []}
        self.var_game_auto = tk.BooleanVar(value=cfg["auto"])
        self.lbl_game_auto = self._switch_row(
            gm, self.var_game_auto, T("Автовключение при запуске игр из списка"),
            self._games_summary(cfg), IS_WIN, self.on_game_auto)
        self.hags = get_hags_state() if IS_WIN else {"supported": False, "names": [],
                                                     "enabled": False, "wanted": False,
                                                     "pending": False}
        self.var_hags = tk.BooleanVar(value=self.hags["wanted"])
        self.lbl_hags = self._switch_row(
            gm, self.var_hags, T("Аппаратное планирование GPU"), self._hags_text(self.hags),
            self.hags["supported"] and self.admin, self.on_hags)
        grow = tk.Frame(gm, bg=th.CARD)
        grow.pack(fill="x", padx=S(20), pady=(S(6), S(14)))
        self.btn_game = FlatButton(grow, "", self.toggle_game_mode, size=10, padx=18, pady=9)
        self.btn_game.pack(side="left")
        FlatButton(grow, T("🎯  Игры и профили"), self.open_games_window, bg=th.CARD_HOVER,
                   hover=th.CARD_HOVER2, fg=th.TEXT, size=10, padx=16, pady=9).pack(
            side="left", padx=(S(8), 0))
        self.game_result = EllipsisLabel(grow, text="", bg=th.CARD, fg=th.MUTED, font=(FONT, 10))
        self.game_result.pack(side="left", fill="x", expand=True, padx=S(14))
        self._refresh_game_button()
        return page

    def _switch_row(self, parent, var, title, sub, enabled, command):
        """Строка «переключатель + заголовок + пояснение»; возвращает подпись-пояснение."""
        row = tk.Frame(parent, bg=th.CARD)
        row.pack(fill="x", padx=S(6))
        Toggle(row, var, command=command, bg=th.CARD, enabled=enabled).pack(
            side="left", padx=(S(14), S(10)), pady=S(6))
        box = tk.Frame(row, bg=th.CARD)
        box.pack(side="left", fill="x", expand=True, padx=(0, S(14)))
        EllipsisLabel(box, text=title, bg=th.CARD, fg=th.TEXT if enabled else th.MUTED,
                      font=(FONT, 10, "bold")).pack(fill="x")
        sub_lbl = EllipsisLabel(box, text=sub, bg=th.CARD, fg=th.MUTED, font=(FONT, 9))
        sub_lbl.pack(fill="x")
        return sub_lbl

    def _apply_gauges(self, cpu, gpu, load, total, avail):
        self.g_cpu.set(cpu, "")
        self.g_gpu.set(gpu, "" if gpu is not None else T("нет данных"))
        self.g_ram.set(load, T('{0:.1f} / {1:.1f} ГБ').format((total - avail) / 1024 ** 3,
                                                       total / 1024 ** 3) if total else "")

    # ---------- память ----------
    def clean_memory(self):
        if self.mem_busy or not IS_WIN:
            return
        deep = self.var_deep.get() and self.admin
        text = (T("Освободить память пользовательских программ?\n\n"
                "Критические процессы Windows, службы, антивирус и античиты затронуты не будут."))
        if deep:
            text += T("\n\nДополнительно будет сброшен кэш памяти Windows.")
        if not messagebox.askyesno(T("Очистка памяти"), text):
            return
        self.mem_busy = True
        self.btn_mem.set_enabled(False)
        self.mem_result.config(text=T("Выполняю…"), fg=th.MUTED)
        threading.Thread(target=self._mem_worker, args=(deep,), daemon=True).start()

    def _mem_worker(self, deep):
        try:
            res = clean_working_set(deep)
        except Exception as e:
            log.exception("Очистка памяти не удалась")
            res = {"error": str(e)}
        self.q.put(("mem_done", res))

    # ---------- игровой режим ----------
    def _refresh_game_button(self):
        if self.game_on:
            self.btn_game.config(text=T("🎮  Игровой режим: ВКЛ"))
            self.btn_game.set_style(th.GREEN, th.GREEN_HOVER, th.DARK)
        else:
            self.btn_game.config(text=T("🎮  Игровой режим: ВЫКЛ"))
            self.btn_game.set_style(th.CARD_HOVER, th.CARD_HOVER2, th.TEXT)

    def toggle_game_mode(self):
        if self.game_busy:
            return
        if not IS_WIN:
            messagebox.showinfo(T("Игровой режим"), T("Доступно только в Windows."))
            return
        turn_on = not self.game_on
        if turn_on and not messagebox.askyesno(
                T("Игровой режим"),
                T("Будут применены настройки для максимальной производительности:\n\n"
                "• схема питания «Максимальная производительность»;\n"
                "• Игровой режим Windows включён, фоновая запись игр отключена;\n"
                "• прозрачность, анимации и визуальные эффекты отключены;\n"
                "• отключено энергосбережение процессов (нужны права администратора).\n\n"
                "Повторное нажатие кнопки вернёт все настройки как были. Включить?")):
            return
        self.game_busy = True
        self.btn_game.set_enabled(False)
        self.game_result.config(
            text=T("Применяю настройки…") if turn_on else T("Возвращаю прежние настройки…"), fg=th.MUTED)
        threading.Thread(target=self._game_worker, args=(turn_on, self.admin),
                         daemon=True).start()

    def _game_worker(self, turn_on, admin):
        try:
            ok, lines = game_mode_on(admin) if turn_on else game_mode_off()
        except Exception as e:
            log.exception("Игровой режим не %s", "включён" if turn_on else "выключен")
            ok, lines = False, [T('Ошибка: {0}').format(e)]
        self.q.put(("game_done", turn_on, ok, lines))

    # ---------- игры: автовключение, профили, HAGS ----------
    def _games_summary(self, cfg):
        n = len(cfg["profiles"])
        if not n:
            return T("Список игр пуст — добавьте их в «Игры и профили»")
        auto = sum(1 for p in cfg["profiles"] if p.get("auto", True))
        return T("Игр в списке: {0}, с автовключением: {1}  •  работает, пока PCCleaner "
                 "открыт или свёрнут").format(n, auto)

    def on_game_auto(self):
        cfg = get_games_cfg()
        if self.var_game_auto.get() and not cfg["profiles"]:
            self.var_game_auto.set(False)
            messagebox.showinfo(T("Игровой режим"),
                                T("Сначала добавьте игры в список — откроется окно «Игры и профили»."))
            self.open_games_window()
            return
        cfg["auto"] = self.var_game_auto.get()
        self.game_profiles_changed(cfg)

    def game_profiles_changed(self, cfg):
        """Профили изменились (окно «Игры и профили» или переключатель): сохраняем и сообщаем
        потоку автовключения."""
        cfg = dict(cfg)
        cfg["auto"] = bool(self.var_game_auto.get()) if hasattr(self, "var_game_auto") \
            else cfg.get("auto")
        if cfg["auto"] and not cfg.get("profiles"):
            cfg["auto"] = False  # список опустел — выключать нечего
            self.var_game_auto.set(False)
        save_games_cfg(cfg)
        if self.game_watcher:
            self.game_watcher.set_cfg(cfg)
        if getattr(self, "lbl_game_auto", None) and self.lbl_game_auto.winfo_exists():
            self.lbl_game_auto.config(text=self._games_summary(cfg))

    def open_games_window(self):
        if not IS_WIN:
            messagebox.showinfo(T("Игровой режим"), T("Доступно только в Windows."))
            return
        if self.games_window and self.games_window.winfo_exists():
            self.games_window.deiconify()
            self.games_window.lift()
            self.games_window.focus_force()
            return
        self.games_window = GameProfilesWindow(self)

    def _hags_text(self, hs):
        if not hs["supported"]:
            return T("Видеокарта не поддерживает") if IS_WIN else T("Доступно только в Windows")
        if hs["pending"]:
            state = T("Включится после перезагрузки") if hs["wanted"] \
                else T("Выключится после перезагрузки")
        else:
            state = T("Сейчас включено") if hs["enabled"] else T("Сейчас выключено")
        text = state + "  •  " + ", ".join(short_gpu_name(n) for n in hs["names"])
        if not self.admin:
            text += "  •  " + T("менять — с правами администратора")
        return text

    def on_hags(self):
        on = self.var_hags.get()
        msg = (T("Включить аппаратное планирование GPU?\n\n"
                 "Видеокарта сама управляет своей памятью и очередью кадров: обычно это немного "
                 "снижает задержку и нагрузку на процессор в играх. Изредка вызывает "
                 "подтормаживания в старых играх или при записи видео.\n\n"
                 "Изменение вступит в силу после перезагрузки.")
               if on else
               T("Выключить аппаратное планирование GPU?\n\n"
                 "Имеет смысл, если после его включения появились подтормаживания или вылеты.\n\n"
                 "Изменение вступит в силу после перезагрузки."))
        if not messagebox.askyesno(T("Аппаратное планирование GPU"), msg):
            self.var_hags.set(not on)
            return
        if not set_hags(on):
            self.var_hags.set(not on)
            messagebox.showerror(T("Аппаратное планирование GPU"),
                                 T("Не удалось изменить настройку. Нужны права администратора."))
            return
        self.hags = get_hags_state()
        self.lbl_hags.config(text=self._hags_text(self.hags))
        self.game_result.config(
            text=T("Перезагрузите компьютер, чтобы изменение вступило в силу")
            if self.hags["pending"] else T("Настройка вернулась к текущему состоянию"),
            fg=th.AMBER if self.hags["pending"] else th.GREEN)
