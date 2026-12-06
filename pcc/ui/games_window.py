"""Окна «Игры и профили» и «Найти игры»."""

import os
import re
import threading
import tkinter as tk
from tkinter import filedialog
from tkinter import messagebox

from pcc.compat import HAS_PIL, ImageTk
from pcc.engine.protect import _norm
from pcc.i18n import T
from pcc.system.gamemode import DEFAULT_TWEAKS
from pcc.system.games import (
    GPU_AUTO, GPU_POWER, GPU_SAVING, _gpu_read_raw, _gpu_write_raw, find_known_games,
    get_games_cfg, get_gpu_pref, guess_game_name, running_programs, set_gpu_pref,
)
from pcc.system.gpu import gpu_adapters, gpu_roles
from pcc.ui import theme as th
from pcc.ui.icons import avatar_image, extract_icon_image
from pcc.ui.theme import FONT, S
from pcc.ui.widgets import CheckList, Dropdown, EllipsisLabel, FlatButton, Toggle, WrapLabel
from pcc.ui.winstyle import decorate_window


# ───────────────────────── Окна «Игры и профили» и «Найти игры» ─────────────────────────
def short_gpu_name(name):
    """«NVIDIA GeForce RTX 5060 Laptop GPU» → «RTX 5060 Laptop GPU», «AMD Radeon 780M Graphics» →
    «Radeon 780M»: коротко для кнопок и списка."""
    if not name:
        return ""
    s = re.sub(r"\((R|TM)\)", "", name, flags=re.I)
    s = re.sub(r"^(NVIDIA\s+GeForce|NVIDIA|AMD|Intel)\s+", "", s.strip(), flags=re.I)
    s = re.sub(r"\s+Graphics$", "", s, flags=re.I)
    return " ".join(s.split()) or name


def center_over(win, parent):
    """Ставит окно по центру над родителем (чуть выше середины), не выходя за экран."""
    win.update_idletasks()
    w, h = win.winfo_reqwidth(), win.winfo_reqheight()
    m = re.match(r"(\d+)x(\d+)", win.geometry())
    if m:
        w, h = max(w, int(m.group(1))), max(h, int(m.group(2)))
    x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - h) // 3
    x = max(0, min(x, win.winfo_screenwidth() - w))
    y = max(0, min(y, win.winfo_screenheight() - h - S(40)))
    win.geometry(f"{w}x{h}+{x}+{y}")


def _load_exe_icons(win, ct, jobs, size):
    """Значки exe в фоне; в интерфейс — через after (Tk не потокобезопасен)."""
    def work():
        for iid, exe, name in jobs:
            img = extract_icon_image(exe, 0, size) if HAS_PIL else None
            if img is None and HAS_PIL:
                img = avatar_image(name, size)
            if img is None:
                continue
            try:
                win.after(0, lambda i=iid, im=img: win.winfo_exists() and
                          ct.set_image(i, ImageTk.PhotoImage(im)))
            except (RuntimeError, tk.TclError):
                return
    threading.Thread(target=work, daemon=True).start()


class GamePicker(tk.Toplevel):
    """Выбор игр для списка: распознанные Windows и запущенные сейчас программы."""

    def __init__(self, parent, skip, on_add):
        super().__init__(parent)
        self.on_add = on_add
        self.skip = skip
        self.title(T("Найти игры"))
        self.configure(bg=th.BG)
        w = min(S(760), self.winfo_screenwidth() - 80)
        h = min(S(560), self.winfo_screenheight() - 120)
        self.geometry(f"{w}x{h}")
        self.minsize(S(600), S(400))
        self.transient(parent)
        self._build()
        center_over(self, parent)
        decorate_window(self)
        self.after(50, self._load)

    def _build(self):
        pad = S(22)
        head = tk.Frame(self, bg=th.BG)
        head.pack(fill="x", padx=pad, pady=(S(18), S(8)))
        tk.Label(head, text=T("🔍  Найти игры"), bg=th.BG, fg=th.TEXT,
                 font=(FONT, 16, "bold")).pack(anchor="w")
        WrapLabel(head, bg=th.BG, fg=th.MUTED, font=(FONT, 10),
                  text=T("Игры, которые уже распознала Windows, и программы, запущенные сейчас. "
                       "Запустите игру, если её нет в списке, и нажмите «Обновить».")
                  ).pack(fill="x", pady=(S(2), 0))
        bottom = tk.Frame(self, bg=th.BG)
        bottom.pack(side="bottom", fill="x", padx=pad, pady=(S(10), S(18)))
        FlatButton(bottom, T("Добавить отмеченные"), self._add, size=10, padx=16,
                   pady=9).pack(side="right")
        FlatButton(bottom, T("Обновить"), self._load, bg=th.CARD_HOVER, hover=th.CARD_HOVER2, fg=th.TEXT,
                   size=10, padx=14, pady=9).pack(side="left")
        self.info = tk.Label(bottom, text="", bg=th.BG, fg=th.MUTED, font=(FONT, 10))
        self.info.pack(side="left", padx=S(12))
        self.ct = CheckList(self, on_change=self._changed, row_h=54, icon_px=S(26), right_w=120)
        self.ct.pack(fill="both", expand=True, padx=pad)

    def _load(self):
        self.ct.clear()
        self.info.config(text=T("Поиск…"))
        self.update_idletasks()
        known = find_known_games()
        seen = set(self.skip)
        rows = []
        for exe, name in known:
            if _norm(exe) not in seen:
                seen.add(_norm(exe))
                rows.append((exe, name, T("Игра")))
        for exe, name in running_programs():
            if _norm(exe) not in seen:
                seen.add(_norm(exe))
                rows.append((exe, name, T("Запущена")))
        jobs = []
        for exe, name, tag in rows:
            iid = self.ct.add(name, sub=exe, right="", tag=tag, payload=(exe, name),
                              keys={"name": (tag != T("Игра"), name.lower())})
            jobs.append((iid, exe, name))
        self.ct.sort_by("name")
        _load_exe_icons(self, self.ct, jobs, S(26))
        self._changed()

    def _changed(self):
        n = len(self.ct.items)
        self.info.config(text=T("Найдено: {0}   •   Отмечено: {1}").format(n, len(self.ct.checked)))

    def _add(self):
        items = [it["payload"] for it in self.ct.checked_items()]
        if not items:
            messagebox.showinfo(T("Найти игры"), T("Отметьте игры в списке."), parent=self)
            return
        self.destroy()
        self.on_add(items)


class GameProfilesWindow(tk.Toplevel):
    """Список игр с профилями: автовключение игрового режима, что менять при запуске игры
    и какая видеокарта её запускает. Изменения применяются ко всем отмеченным играм сразу."""

    TWEAK_ROWS = (
        ("power", "Максимальная производительность", "схема питания Windows"),
        ("gamebar", "Game Mode Windows", "и отключение фоновой записи игр"),
        ("visual", "Без прозрачности и анимаций", "визуальные эффекты Windows"),
        ("throttle", "Без Power Throttling", "нужны права администратора"),
    )

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title(T("Игры и профили"))
        self.configure(bg=th.BG)
        w = min(S(1000), self.winfo_screenwidth() - 60)
        h = min(S(680), self.winfo_screenheight() - 100)
        self.geometry(f"{w}x{h}")
        self.minsize(min(S(860), self.winfo_screenwidth() - 60), S(560))
        self.transient(app)
        self.cfg = get_games_cfg()
        self.adapters = gpu_adapters()
        self.saving, self.power = gpu_roles(self.adapters)
        self.hybrid = bool(self.saving and self.power and self.saving != self.power)
        self.gpu_menu = None
        self._loading = False
        self._build()
        center_over(self, app)
        decorate_window(self)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Destroy>", lambda e: e.widget is self and setattr(app, "games_window", None))
        self._reload()

    # ---------- построение ----------
    def _build(self):
        pad = S(22)
        head = tk.Frame(self, bg=th.BG)
        head.pack(fill="x", padx=pad, pady=(S(18), S(8)))
        tk.Label(head, text=T("🎮  Игры и профили"), bg=th.BG, fg=th.TEXT,
                 font=(FONT, 18, "bold")).pack(anchor="w")
        WrapLabel(head, bg=th.BG, fg=th.MUTED, font=(FONT, 10),
                  text=T("Когда запускается игра из списка, PCCleaner сам включает игровой режим "
                       "с её настройками и возвращает всё обратно после выхода из игры. "
                       "Отметьте одну или несколько игр, чтобы изменить их профиль.")
                  ).pack(fill="x", pady=(S(2), 0))

        bottom = tk.Frame(self, bg=th.BG)
        bottom.pack(side="bottom", fill="x", padx=pad, pady=(S(10), S(18)))
        FlatButton(bottom, T("🔍  Найти игры"), self.find_games, size=10, padx=16,
                   pady=9).pack(side="left", padx=(0, S(8)))
        FlatButton(bottom, T("+ Выбрать exe…"), self.pick_exe, bg=th.CARD_HOVER, hover=th.CARD_HOVER2,
                   fg=th.TEXT, size=10, padx=14, pady=9).pack(side="left")
        FlatButton(bottom, T("Убрать отмеченные"), self.remove_selected, bg=th.RED, hover=th.RED_HOVER,
                   size=10, padx=16, pady=9).pack(side="right")
        self.info = tk.Label(bottom, text="", bg=th.BG, fg=th.MUTED, font=(FONT, 10))
        self.info.pack(side="left", padx=S(12))

        body = tk.Frame(self, bg=th.BG)
        body.pack(fill="both", expand=True, padx=pad)
        panel = tk.Frame(body, bg=th.CARD, width=S(350))
        panel.pack(side="right", fill="y", padx=(S(10), 0))
        panel.pack_propagate(False)
        self.ct = CheckList(body, on_change=self._on_select, row_h=56, icon_px=S(26),
                            right_w=150)
        self.ct.pack(side="left", fill="both", expand=True)
        self.empty = tk.Label(self.ct, bg=th.CARD, fg=th.MUTED, font=(FONT, 11), justify="center",
                              text=T("Список игр пуст.\n\nНажмите «Найти игры» — там игры, которые "
                                   "уже распознала Windows,\nи запущенные сейчас программы."))
        self._build_panel(panel)

    def _section(self, parent, text):
        tk.Label(parent, text=text, bg=th.CARD, fg=th.MUTED, font=(FONT, 9, "bold")).pack(
            anchor="w", padx=S(18), pady=(S(10), 0))

    def _switch(self, parent, var, title, sub, command):
        row = tk.Frame(parent, bg=th.CARD)
        row.pack(fill="x", padx=S(4))
        tg = Toggle(row, var, command=command, bg=th.CARD)
        tg.pack(side="left", padx=(S(14), S(10)), pady=S(4))
        box = tk.Frame(row, bg=th.CARD)
        box.pack(side="left", fill="x", expand=True, padx=(0, S(10)))
        EllipsisLabel(box, text=title, bg=th.CARD, fg=th.TEXT, font=(FONT, 10, "bold")).pack(fill="x")
        if sub:
            EllipsisLabel(box, text=sub, bg=th.CARD, fg=th.MUTED, font=(FONT, 9)).pack(fill="x")
        return tg

    def _build_panel(self, p):
        top = tk.Frame(p, bg=th.CARD)
        top.pack(fill="x", padx=S(18), pady=(S(16), S(4)))
        self.p_title = EllipsisLabel(top, text="", bg=th.CARD, fg=th.TEXT, font=(FONT, 13, "bold"))
        self.p_title.pack(fill="x")
        self.p_sub = EllipsisLabel(top, text="", bg=th.CARD, fg=th.MUTED, font=(FONT, 9))
        self.p_sub.pack(fill="x")

        self.v_auto = tk.BooleanVar(value=False)
        self.t_auto = self._switch(p, self.v_auto, T("Включать игровой режим при запуске"), "",
                                   lambda: self._apply_field("auto", self.v_auto.get()))

        self._section(p, T("ЧТО МЕНЯТЬ"))
        self.v_tw, self.t_tw = {}, {}
        for key, title, sub in self.TWEAK_ROWS:
            v = tk.BooleanVar(value=True)
            self.v_tw[key] = v
            self.t_tw[key] = self._switch(p, v, T(title), T(sub) if sub else "",
                                          lambda k=key: self._apply_tweak(k))

        self._section(p, T("ВИДЕОКАРТА ДЛЯ ИГРЫ"))
        grow = tk.Frame(p, bg=th.CARD)
        grow.pack(fill="x", padx=S(18), pady=(S(4), S(2)))
        self.btn_gpu = FlatButton(grow, T("Не менять") + "  ▾", self.open_gpu_menu,
                                  bg=th.CARD_HOVER, hover=th.CARD_HOVER2, fg=th.TEXT, size=10,
                                  padx=14, pady=8)
        self.btn_gpu.pack(side="left")
        self.p_gpu = WrapLabel(p, text="", bg=th.CARD, fg=th.MUTED, font=(FONT, 9))
        self.p_gpu.pack(fill="x", padx=S(18), pady=(S(6), S(14)))

    # ---------- данные ----------
    def _gpu_label(self, pref, short=True):
        name = (lambda n: short_gpu_name(n) if short else n)
        if pref == GPU_POWER:
            return name(self.power) if self.power else T("Высокая производительность")
        if pref == GPU_SAVING:
            return name(self.saving) if self.saving else T("Энергосбережение")
        if pref == GPU_AUTO:
            return T("Решает Windows")
        return ""

    def _row_texts(self, p):
        """(справа: видеокарта по настройке Windows, метка: автовключение)."""
        exe = p["exe"]
        if not os.path.isfile(exe):
            return "—", T("Файл не найден")
        gpu = self._gpu_label(get_gpu_pref(exe)) or "—"
        return gpu, T("Авто ✔") if p.get("auto", True) else T("Авто выкл")

    def _refresh_rows(self):
        by_key = {_norm(p["exe"]): p for p in self.cfg["profiles"]}
        for it in self.ct.items.values():
            p = by_key.get(it["payload"])
            if p:
                it["right"], it["tag"] = self._row_texts(p)
        self.ct._schedule()

    def _reload(self, keep=None):
        keep = set(keep if keep is not None else
                   (it["payload"] for it in self.ct.checked_items()))
        self.ct.clear()
        jobs = []
        for p in self.cfg["profiles"]:
            exe = p["exe"]
            right, tag = self._row_texts(p)
            iid = self.ct.add(p.get("name") or guess_game_name(exe), sub=exe,
                              right=right, tag=tag, payload=_norm(exe))
            jobs.append((iid, exe, p.get("name") or "?"))
            if _norm(exe) in keep:
                self.ct.set_checked(iid, True)
        self.ct.sort_by("name")
        _load_exe_icons(self, self.ct, jobs, S(26))
        if self.cfg["profiles"]:
            self.empty.place_forget()
        else:
            self.empty.place(relx=0.5, rely=0.42, anchor="center")
        self._on_select()

    def _selected(self):
        keys = {it["payload"] for it in self.ct.checked_items()}
        return [p for p in self.cfg["profiles"] if _norm(p["exe"]) in keys]

    def _save(self):
        self.app.game_profiles_changed(self.cfg)
        self._refresh_rows()
        self._on_select()

    def _on_select(self):
        sel = self._selected()
        n = len(self.cfg["profiles"])
        self.info.config(text=T("Игр в списке: {0}   •   Отмечено: {1}").format(n, len(sel)))
        on = bool(sel)
        self._loading = True
        try:
            for tg in [self.t_auto] + list(self.t_tw.values()):
                tg.set_enabled(on)
            self.btn_gpu.set_enabled(on)
            if not on:
                self.p_title.config(text=T("Профиль игры"))
                self.p_sub.config(text=T("Отметьте игру в списке слева"))
                self.p_gpu.config(text=self._gpu_hint())
                return
            first = sel[0]
            if len(sel) == 1:
                self.p_title.config(text=first.get("name") or guess_game_name(first["exe"]))
                self.p_sub.config(text=first["exe"])
            else:
                self.p_title.config(text=T("Отмечено игр: {0}").format(len(sel)))
                self.p_sub.config(text=T("Изменения применятся ко всем отмеченным"))
            self.v_auto.set(bool(first.get("auto", True)))
            for k, v in self.v_tw.items():
                v.set(bool(first["tweaks"].get(k, True)))
            self.t_tw["throttle"].set_enabled(self.app.admin)
            pref = first.get("gpu")
            text = T("Не менять") if pref is None else self._gpu_label(pref)
            self.btn_gpu.config(text=text + "  ▾")
            hint = self._gpu_hint()
            if len(sel) == 1 and os.path.isfile(first["exe"]):
                cur = get_gpu_pref(first["exe"])
                now = self._gpu_label(cur, short=False) if cur is not None else T("не задано")
                hint = T("Сейчас в Windows: {0}.").format(now) + "  " + hint
            self.p_gpu.config(text=hint)
        finally:
            self._loading = False

    def _gpu_hint(self):
        if not self.adapters:
            return T("Нет данных о видеокартах.")
        if not self.hybrid:
            return T("На этом ПК одна видеокарта — выбор обычно не нужен.")
        return T("Windows запоминает выбор для exe — он действует всегда, даже без PCCleaner.")

    # ---------- изменения профиля ----------
    def _apply_field(self, field, value):
        if self._loading:
            return
        for p in self._selected():
            p[field] = value
        self._save()

    def _apply_tweak(self, key):
        if self._loading:
            return
        val = self.v_tw[key].get()
        for p in self._selected():
            p["tweaks"][key] = val
        self.app.game_profiles_changed(self.cfg)

    def open_gpu_menu(self):
        if not self._selected():
            return
        items = [("keep", T("Не менять (как настроено в Windows)")),
                 (GPU_AUTO, T("Решает Windows"))]
        if self.saving:
            items.append((GPU_SAVING, T("Энергосбережение — {0}").format(self.saving)))
        if self.power:
            items.append((GPU_POWER, T("Высокая производительность — {0}").format(self.power)))
        cur = self._selected()[0].get("gpu")
        self.gpu_menu = Dropdown(self.btn_gpu, items, "keep" if cur is None else cur,
                                 self.set_gpu)

    def set_gpu(self, key):
        failed = 0
        for p in self._selected():
            exe = p["exe"]
            if not p.get("gpu_orig_saved"):  # запоминаем исходную настройку Windows один раз
                p["gpu_orig"] = _gpu_read_raw(exe)
                p["gpu_orig_saved"] = True
            if key == "keep":
                ok = _gpu_write_raw(exe, p.get("gpu_orig"))
                p["gpu"] = None
            else:
                ok = set_gpu_pref(exe, key)
                p["gpu"] = key
            failed += not ok
        self._save()
        if failed:
            messagebox.showwarning(T("Видеокарта"), T("Не удалось сохранить выбор видеокарты."),
                                   parent=self)

    # ---------- список ----------
    def _add_items(self, items):
        have = {_norm(p["exe"]) for p in self.cfg["profiles"]}
        added = []
        for exe, name in items:
            exe = os.path.normpath(exe)
            if _norm(exe) in have:
                continue
            have.add(_norm(exe))
            self.cfg["profiles"].append({"exe": exe, "name": name or guess_game_name(exe),
                                         "auto": True, "tweaks": dict(DEFAULT_TWEAKS),
                                         "gpu": None})
            added.append(_norm(exe))
        if added:
            self.app.game_profiles_changed(self.cfg)
            self._reload(keep=added)  # новые сразу отмечены — можно настроить профиль

    def find_games(self):
        GamePicker(self, [_norm(p["exe"]) for p in self.cfg["profiles"]], self._add_items)

    def pick_exe(self):
        files = filedialog.askopenfilenames(parent=self, title=T("Exe-файл игры"),
                                            filetypes=[(T("Программы"), "*.exe")])
        self._add_items([(f, guess_game_name(f)) for f in files])

    def remove_selected(self):
        sel = self._selected()
        if not sel:
            messagebox.showinfo(T("Игры и профили"), T("Отметьте игры в списке."), parent=self)
            return
        if not messagebox.askyesno(
                T("Игры и профили"),
                T("Убрать из списка игр: {0}?\n\nВыбор видеокарты для них вернётся к прежней "
                  "настройке Windows.").format(len(sel)), parent=self):
            return
        for p in sel:
            if p.get("gpu_orig_saved"):
                _gpu_write_raw(p["exe"], p.get("gpu_orig"))
        gone = {_norm(p["exe"]) for p in sel}
        self.cfg["profiles"] = [p for p in self.cfg["profiles"] if _norm(p["exe"]) not in gone]
        self.app.game_profiles_changed(self.cfg)
        self._reload(keep=[])
