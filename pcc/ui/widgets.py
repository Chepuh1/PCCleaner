"""Виджеты: подписи, кнопки, переключатели, индикаторы, вкладки, список с отметками."""

import math
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

from pcc.compat import HAS_PIL, ImageTk
from pcc.i18n import T
from pcc.ui import theme as th
from pcc.ui.graphics import (
    bar_image, checkbox_image, draw_ring, ellipsize, get_photo, pill_canvas, pill_image,
    swatch_image, toggle_image,
)
from pcc.ui.theme import FONT, S, load_color
from pcc.ui.winstyle import CORNER_ROUND, style_window
from pcc.utils import approach, blend, clean_text, ease_out


_FONTS = {}


def shared_font(master, font=None, **kw):
    """Общий объект шрифта на окно программы. Создание шрифта и первое измерение текста
    в Tk дорогие (~5 мс), а одинаковых шрифтов у кнопок и подписей — десятки."""
    root = master._root()
    key = (str(root), str(font), tuple(sorted(kw.items())))
    f = _FONTS.get(key)
    if f is None or f._root is not root:
        f = _FONTS[key] = tkfont.Font(root=root, font=font, **kw) if font else \
            tkfont.Font(root=root, **kw)
        f._root = root
    return f


# ───────────────────────── Текст: подсказки, обрезка, перенос ─────────────────────────
class Tooltip:
    """Всплывающая подсказка с полным текстом."""

    def __init__(self, widget):
        self.widget, self.text, self.tip, self.job = widget, "", None, None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._leave, add="+")
        widget.bind("<ButtonPress>", self._leave, add="+")

    def _enter(self, _e=None):
        self._leave()
        if self.text:
            self.job = self.widget.after(450, self._show)

    def _show(self):
        self.job = None
        if not self.text or self.tip is not None:
            return
        tip = tk.Toplevel(self.widget)
        tip.wm_overrideredirect(True)
        try:
            tip.wm_attributes("-topmost", True)
        except tk.TclError:
            pass
        tk.Label(tip, text=self.text, bg=th.CARD_HOVER2, fg=th.TEXT, font=(FONT, 9),
                 padx=S(8), pady=S(4), justify="left", wraplength=S(520)).pack()
        x = self.widget.winfo_rootx() + S(8)
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + S(4)
        tip.wm_geometry(f"+{x}+{y}")
        self.tip = tip

    def _leave(self, _e=None):
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None
        if self.tip is not None:
            self.tip.destroy()
            self.tip = None


class EllipsisLabel(tk.Label):
    """Однострочная подпись: длинный текст аккуратно обрезается «…», полный виден в подсказке.
    Размещать с fill="x" — тогда ширина берётся из окружения, а не из длины текста."""

    def __init__(self, master, text="", font=None, **kw):
        kw.setdefault("anchor", "w")
        kw.setdefault("justify", "left")
        super().__init__(master, text="", font=font, width=1, **kw)
        self._full = " ".join(str(text).split())
        self._font = shared_font(master, font) if font else tkfont.nametofont("TkDefaultFont")
        self._tip = Tooltip(self)
        self._last_w = -1
        self.bind("<Configure>", self._on_conf)
        self._apply()

    def configure(self, cnf=None, **kw):
        if "text" in kw:
            self._full = " ".join(str(kw.pop("text")).split())
            if kw or cnf:
                tk.Label.configure(self, cnf, **kw)
            self._apply()
            return None
        return tk.Label.configure(self, cnf, **kw)

    config = configure

    def _on_conf(self, e):
        if e.width != self._last_w:
            self._last_w = e.width
            self._apply()

    def _apply(self):
        w = self.winfo_width() - S(2)
        txt = self._full
        if w > S(12) and self._font.measure(txt) > w:
            lo, hi = 0, len(txt)
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if self._font.measure(txt[:mid].rstrip() + "…") <= w:
                    lo = mid
                else:
                    hi = mid - 1
            shown = txt[:lo].rstrip() + "…"
            self._tip.text = self._full
        else:
            shown = txt
            self._tip.text = ""
        if shown != tk.Label.cget(self, "text"):
            tk.Label.configure(self, text=shown)


class WrapLabel(tk.Label):
    """Абзац текста: переносится по словам под текущую ширину окна.
    Размещать с fill="x"."""

    def __init__(self, master, text="", font=None, **kw):
        kw.setdefault("anchor", "w")
        kw.setdefault("justify", "left")
        super().__init__(master, text=text, font=font, wraplength=S(300), **kw)
        self.bind("<Configure>", self._on_conf)

    def _on_conf(self, e):
        wl = max(S(60), e.width - S(2))
        if abs(wl - int(float(self.cget("wraplength")))) > 1:
            tk.Label.configure(self, wraplength=wl)


# ───────────────────────── Виджеты ─────────────────────────
class FlatButton(tk.Canvas):
    """Скруглённая кнопка со сглаженными краями и плавной подсветкой при наведении."""

    def __init__(self, master, text, command, bg=None, hover=None,
                 fg=None, size=11, padx=22, pady=10):
        # цвета по умолчанию берутся в момент создания — чтобы работала смена темы на лету
        bg, hover, fg = bg or th.ACCENT, hover or th.ACCENT_HOVER, fg or th.DARK
        self._font = shared_font(master, family=FONT, size=size, weight="bold")
        self._padx, self._pady = S(padx), S(pady)
        self._text = text
        try:
            self._outer = master.cget("bg")
        except tk.TclError:
            self._outer = th.BG
        self._bw, self._hpx = self._measure()
        super().__init__(master, width=self._bw, height=self._hpx, bg=self._outer,
                         highlightthickness=0, cursor="hand2")
        self._bg, self._hover, self._fg, self._cmd = bg, hover, fg, command
        self._enabled = True
        self._hv = self._ht = 0.0
        self._img = None
        self.bind("<Enter>", lambda e: self._hover_to(1.0))
        self.bind("<Leave>", lambda e: self._hover_to(0.0))
        self.bind("<Button-1>", lambda e: self._enabled and self._cmd())
        self._draw()

    def _measure(self):
        h = self._font.metrics("linespace") + 2 * self._pady
        return max(self._font.measure(self._text) + 2 * self._padx, h), h

    def configure(self, cnf=None, **kw):
        if "text" in kw:
            self._text = str(kw.pop("text"))
            self._bw, self._hpx = self._measure()
            kw["width"], kw["height"] = self._bw, self._hpx
            tk.Canvas.configure(self, cnf, **kw)
            self._draw()
            return None
        return tk.Canvas.configure(self, cnf, **kw)

    config = configure

    def _draw(self):
        self.delete("all")
        w, h = self._bw, self._hpx
        if self._enabled:
            color = blend(self._bg, self._hover, round(self._hv * 8) / 8)
            fg = self._fg
        else:
            color, fg = th.DISABLED, th.MUTED
        if HAS_PIL:
            self._img = get_photo(("pill", w, h, color, self._outer),
                                  lambda: pill_image(w, h, color, self._outer))
            self.create_image(0, 0, anchor="nw", image=self._img)
        else:
            pill_canvas(self, 1, 1, w - 1, h - 1, color)
        self.create_text(w / 2, h / 2, text=self._text, fill=fg, font=self._font)

    def _hover_to(self, v):
        if not self._enabled:
            return
        self._ht = v
        if th.ANIM:
            th.ANIM.run(("btn", id(self)), self._step)
        else:
            self._hv = v
            self._draw()

    def _step(self, now, dt):
        self._hv = approach(self._hv, self._ht, dt, 18.0, 0.02)
        self._draw()
        return self._hv != self._ht

    def set_style(self, bg, hover, fg):
        self._bg, self._hover, self._fg = bg, hover, fg
        self._draw()

    def set_enabled(self, value: bool):
        self._enabled = value
        tk.Canvas.configure(self, cursor="hand2" if value else "arrow")
        self._draw()


class Toggle(tk.Canvas):
    """Переключатель в стиле iOS: сглаженный, с плавным движением ползунка."""

    def __init__(self, master, variable, command=None, bg=None, enabled=True):
        bg = bg or th.CARD
        self.w, self.h = S(40), S(22)
        super().__init__(master, width=self.w, height=self.h, bg=bg,
                         highlightthickness=0, cursor="hand2" if enabled else "arrow")
        self._outer = bg
        self.var, self.command, self.enabled = variable, command, enabled
        self._t = self._target = 1.0 if variable.get() else 0.0
        self._from, self._t0 = self._t, 0.0
        self._img = None
        self.bind("<Button-1>", self._click)
        variable.trace_add("write", self._on_var)
        self.redraw()

    def _click(self, _e):
        if not self.enabled:
            return
        self.var.set(not self.var.get())
        if self.command:
            self.command()

    def set_enabled(self, value):
        self.enabled = bool(value)
        tk.Canvas.configure(self, cursor="hand2" if self.enabled else "arrow")
        self.redraw()

    def _on_var(self, *_):
        if not self.winfo_exists():
            return
        self._target = 1.0 if self.var.get() else 0.0
        self._from, self._t0 = self._t, time.perf_counter()
        if th.ANIM:
            th.ANIM.run(("toggle", id(self)), self._step)
        else:
            self._t = self._target
            self.redraw()

    def _step(self, now, dt):
        p = min(1.0, (now - self._t0) / 0.2)
        self._t = self._from + (self._target - self._from) * ease_out(p)
        self.redraw()
        return p < 1.0

    def redraw(self):
        self.delete("all")
        t = round(self._t * 24) / 24
        w, h = self.w, self.h
        if HAS_PIL:
            en, bg = self.enabled, self._outer
            self._img = get_photo(("toggle", w, h, t, en, bg),
                                  lambda: toggle_image(w, h, t, en, bg))
            self.create_image(0, 0, anchor="nw", image=self._img)
            return
        track = blend(th.TRACK_OFF, th.ACCENT, t) if self.enabled else th.DISABLED
        knob = "#ffffff" if self.enabled else th.KNOB_OFF
        pad = S(3)
        r = h / 2
        self.create_oval(0, 0, h, h, fill=track, outline=track)
        self.create_oval(w - h, 0, w, h, fill=track, outline=track)
        self.create_rectangle(r, 0, w - r, h, fill=track, outline=track)
        d = h - 2 * pad
        x = pad + (w - 2 * pad - d) * t
        self.create_oval(x, pad, x + d, pad + d, fill=knob, outline=knob)


class RingGauge(tk.Canvas):
    """Круговой индикатор нагрузки с плавным изменением значения."""

    def __init__(self, master, title, size=112):
        self.size = S(size)
        super().__init__(master, width=self.size, height=self.size + S(30), bg=th.CARD,
                         highlightthickness=0)
        self.title = title
        self.value = self.target = 0.0
        self.sub = ""
        self._sub_fit = ("", 8)  # (текст, подобранный размер шрифта)
        self.available = True
        self.redraw()

    # Подпись под процентом должна помещаться внутри кольца: на её высоте свободна только
    # хорда внутреннего круга. Размер подбирается один раз при смене текста, не каждый кадр.
    SUB_DY = 15

    def _sub_font_size(self):
        if self._sub_fit[0] != self.sub:
            r = self.size / 2 - S(4) - S(11)          # радиус внутреннего круга
            dy = S(self.SUB_DY) + S(6)                 # нижний край подписи от центра
            avail = 2 * math.sqrt(max(r * r - dy * dy, 0)) - S(6)
            size = 8
            while size > 6 and shared_font(self, family=FONT, size=size).measure(self.sub) > avail:
                size -= 1
            self._sub_fit = (self.sub, size)
        return self._sub_fit[1]

    def set(self, value, sub=""):
        self.sub = sub
        self.available = value is not None
        self.target = 0.0 if value is None else max(0.0, min(100.0, value))
        if th.ANIM:
            th.ANIM.run(("gauge", id(self)), self._step)

    def _step(self, now, dt):
        self.value = approach(self.value, self.target, dt, 7.0, 0.05)
        self.redraw()
        return self.value != self.target

    def redraw(self):
        c = self
        c.delete("all")
        sweep = self.value / 100 * 360
        segs = [(load_color(self.value), sweep)] if sweep > 0.5 else []
        draw_ring(c, self.size, S(11), S(4), segs, th.CARD, th.CARD_HOVER)
        cx = self.size / 2
        txt = f"{self.value:.0f}%" if self.available else T("н/д")
        c.create_text(cx, cx - S(6), text=txt, fill=th.TEXT, font=(FONT, 17, "bold"))
        if self.sub:
            c.create_text(cx, cx + S(self.SUB_DY), text=self.sub, fill=th.MUTED,
                          font=(FONT, self._sub_font_size()))
        c.create_text(cx, self.size + S(14), text=self.title, fill=th.TEXT, font=(FONT, 10, "bold"))


class MiniMeter(tk.Canvas):
    """Компактный индикатор для верхней панели (сглаженная полоса)."""

    def __init__(self, master, title):
        self.w, self.h = S(112), S(36)
        super().__init__(master, width=self.w, height=self.h, bg=th.BG, highlightthickness=0)
        self.title = title
        self.value = self.target = 0.0
        self.available = True
        self._img = None
        self.redraw()

    def set(self, value):
        self.available = value is not None
        self.target = 0.0 if value is None else max(0.0, min(100.0, value))
        if th.ANIM:
            th.ANIM.run(("mini", id(self)), self._step)

    def _step(self, now, dt):
        self.value = approach(self.value, self.target, dt, 8.0, 0.05)
        self.redraw()
        return self.value != self.target

    def redraw(self):
        self.delete("all")
        self.create_text(0, S(8), anchor="w", text=self.title, fill=th.MUTED, font=(FONT, 8, "bold"))
        txt = f"{self.value:.0f}%" if self.available else "—"
        self.create_text(self.w, S(8), anchor="e", text=txt, fill=th.TEXT, font=(FONT, 9, "bold"))
        y0, hb = S(21), S(8)
        fill_w = int(round(self.w * self.value / 100))
        color = load_color(self.value)
        if HAS_PIL:
            self._img = ImageTk.PhotoImage(
                bar_image(self.w, hb, fill_w, color, th.CARD_HOVER, th.BG))
            self.create_image(0, y0, anchor="nw", image=self._img)
        else:
            pill_canvas(self, 0, y0, self.w, y0 + hb, th.CARD_HOVER)
            if fill_w > 0:
                pill_canvas(self, 0, y0, max(fill_w, hb), y0 + hb, color)


class SmoothProgress(tk.Canvas):
    """Полоса прогресса со скруглёнными краями. Интерфейс как у ttk.Progressbar: config(value=…)."""

    def __init__(self, master, height=10):
        self.hpx = S(height)
        try:
            self._outer = master.cget("bg")
        except tk.TclError:
            self._outer = th.BG
        super().__init__(master, height=self.hpx, bg=self._outer, highlightthickness=0)
        self.value = 0.0
        self._img = None
        self._last = None
        self.bind("<Configure>", lambda e: self.redraw())

    def configure(self, cnf=None, **kw):
        if "value" in kw:
            self.value = max(0.0, min(100.0, float(kw.pop("value"))))
            if kw or cnf:
                tk.Canvas.configure(self, cnf, **kw)
            self.redraw()
            return None
        return tk.Canvas.configure(self, cnf, **kw)

    config = configure

    def redraw(self):
        w = self.winfo_width()
        if w <= 4:
            return
        h = self.hpx
        fill_w = int(round(w * self.value / 100))
        state = (w, fill_w)
        if state == self._last:
            return
        self._last = state
        self.delete("all")
        if HAS_PIL:
            self._img = ImageTk.PhotoImage(
                bar_image(w, h, fill_w, th.ACCENT, th.CARD, self._outer))
            self.create_image(0, 0, anchor="nw", image=self._img)
        else:
            pill_canvas(self, 0, 0, w, h, th.CARD)
            if fill_w > 0:
                pill_canvas(self, 0, 0, max(fill_w, h), h, th.ACCENT)


class _MenuRow(tk.Canvas):
    """Строка выпадающего списка: при наведении подсвечивается скруглённой «таблеткой»."""

    def __init__(self, master, text, on, width, command, swatch=None):
        self.swatch = swatch  # (цвет фона темы, акцент темы) — кружок-образец слева от текста
        self.f = shared_font(master, family=FONT, size=10, weight="bold" if on else "normal")
        self.h = self.f.metrics("linespace") + S(14)
        super().__init__(master, width=width, height=self.h, bg=th.CARD, highlightthickness=0,
                         cursor="hand2")
        self.text, self.on, self.w = text, on, width
        self.hover = False
        self._img = None
        self.bind("<Enter>", lambda e: self._set(True))
        self.bind("<Leave>", lambda e: self._set(False))
        self.bind("<ButtonRelease-1>", lambda e: command())
        self.draw()

    def _set(self, v):
        self.hover = v
        self.draw()

    def draw(self):
        self.delete("all")
        w, h = self.w, self.h
        row_bg = th.CARD
        if self.hover or self.on:
            fill = row_bg = th.CARD_HOVER if self.hover else th.MENU_ON
            if HAS_PIL:
                self._img = get_photo(("pill_r", w, h, fill), lambda: pill_image(w, h, fill, th.CARD))
                self.create_image(0, 0, anchor="nw", image=self._img)
            else:
                pill_canvas(self, 0, 0, w, h, fill)
        x = S(14)
        if self.on:
            self.create_text(x, h / 2, text="✔", anchor="w", fill=th.ACCENT, font=self.f)
        x += S(24)
        if self.swatch:
            d = S(16)
            if HAS_PIL:
                ph = get_photo(("swatch", d) + tuple(self.swatch) + (row_bg,),
                               lambda: swatch_image(d, *self.swatch, row_bg))
                self._sw = ph
                self.create_image(x, h / 2, anchor="w", image=ph)
            else:
                self.create_oval(x, h / 2 - d / 2, x + d, h / 2 + d / 2, fill=self.swatch[1],
                                 outline=self.swatch[0], width=3)
            x += d + S(10)
        self.create_text(x, h / 2, text=self.text, anchor="w",
                         fill=th.ACCENT if self.on else th.TEXT, font=self.f)


class Dropdown(tk.Toplevel):
    """Выпадающий список под кнопкой: скруглённые углы (Windows 11), плавное появление
    со сдвигом вниз. Закрывается кликом мимо списка, клавишей Esc или при переключении
    на другое окно."""

    OPEN_TIME = 0.16
    CLOSE_TIME = 0.10
    SLIDE = 8

    def __init__(self, anchor, items, current, command, on_close=None):
        super().__init__(anchor)
        self.withdraw()  # прячем до расчёта позиции: иначе Windows рисует окно в углу экрана
        self.command, self.on_close = command, on_close
        self.closing = False
        self.overrideredirect(True)
        self.configure(bg=th.CARD)
        self.box = tk.Frame(self, bg=th.CARD)
        self.box.pack(fill="both", expand=True)
        f = shared_font(anchor, family=FONT, size=10, weight="bold")
        items = [tuple(it) + (None,) * (3 - len(it)) for it in items]  # (ключ, текст, образец)
        extra = S(26) if any(sw for _k, _t, sw in items) else 0
        width = max(anchor.winfo_width() - S(12),
                    max(f.measure(t) for _k, t, _s in items) + S(58) + extra)
        for key, text, sw in items:
            _MenuRow(self.box, text, key == current, width,
                     lambda k=key: self._pick(k), swatch=sw).pack(padx=S(6), pady=(S(2), 0))
        tk.Frame(self.box, bg=th.CARD, height=S(6)).pack()
        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        x = anchor.winfo_rootx() + anchor.winfo_width() - w  # правый край — под кнопкой
        self.y0 = anchor.winfo_rooty() + anchor.winfo_height() + S(6)
        self.x0, self.w, self.h = max(0, x), w, h
        self._place(0.0)
        try:
            self.attributes("-topmost", True)
            self.attributes("-alpha", 0.0)
        except tk.TclError:
            pass
        self.deiconify()
        self._place(0.0)  # повторно: Windows может сбросить позицию при показе окна
        if not style_window(self, caption=None, border=th.CARD_HOVER2, corners=CORNER_ROUND,
                            dark=False):
            self.configure(bg=th.CARD_HOVER2)  # нет скругления (Windows 10) — тонкая рамка
            self.box.pack_configure(padx=1, pady=1)
        self.bind("<Escape>", lambda e: self.close())
        self.bind("<Button-1>", self._click_outside)
        self.bind("<FocusOut>", lambda e: self.close())
        self.focus_force()
        try:
            self.grab_set()  # клик в любом месте окна программы попадает сюда
        except tk.TclError:
            pass
        self.t0 = time.perf_counter()
        self._animate(self._open_step)

    # ---------- анимация ----------
    def _animate(self, fn):
        if th.ANIM:
            th.ANIM.run(("dropdown", id(self)), fn)
        else:
            fn(time.perf_counter() + 10, 0)

    def _place(self, t):
        dy = int(round((1 - t) * -S(self.SLIDE)))
        self.geometry(f"{self.w}x{self.h}+{self.x0}+{self.y0 + dy}")

    def _alpha(self, a):
        try:
            self.attributes("-alpha", max(0.0, min(1.0, a)))
        except tk.TclError:
            pass

    def _open_step(self, now, _dt):
        if self.closing or not self.winfo_exists():
            return False
        t = ease_out((now - self.t0) / self.OPEN_TIME)
        self._place(t)
        self._alpha(t)
        return t < 1.0

    def _close_step(self, now, _dt):
        if not self.winfo_exists():
            return False
        t = min(1.0, (now - self.t0) / self.CLOSE_TIME)
        self._alpha(1.0 - t)
        if t >= 1.0:
            self.destroy()
            return False
        return True

    # ---------- события ----------
    def _click_outside(self, e):
        x, y = e.x_root - self.winfo_rootx(), e.y_root - self.winfo_rooty()
        if not (0 <= x < self.winfo_width() and 0 <= y < self.winfo_height()):
            self.close()

    def _pick(self, key):
        self.close()
        self.command(key)

    def close(self):
        if self.closing or not self.winfo_exists():
            return
        self.closing = True
        try:
            self.grab_release()
        except tk.TclError:
            pass
        if self.on_close:
            self.on_close()
        self.t0 = time.perf_counter()
        self._animate(self._close_step)


class Tabs(tk.Frame):
    def __init__(self, master, names, command, size=10, padx=16, pady=8,
                 active=None, active_hover=None, active_fg=None):
        super().__init__(master, bg=th.BG)
        self.command = command
        self.active = (active or th.ACCENT, active_hover or th.ACCENT_HOVER, active_fg or th.DARK)
        self.buttons = {}
        for key, text in names:
            b = FlatButton(self, text, lambda k=key: self.select(k), bg=th.CARD, hover=th.CARD_HOVER,
                           fg=th.MUTED, size=size, padx=padx, pady=pady)
            b.pack(side="left", padx=(0, S(6)))
            self.buttons[key] = b

    def select(self, key, call=True):
        for k, b in self.buttons.items():
            if k == key:
                b.set_style(*self.active)
            else:
                b.set_style(th.CARD, th.CARD_HOVER, th.MUTED)
        if call:
            self.command(key)


class CheckList(tk.Frame):
    """Прокручиваемый список с отметками. На Canvas рисуются только видимые строки,
    поэтому он быстр и при тысячах записей. В строке: флажок, значок, название и
    пояснение (слева), значение и метка (справа). Длинный текст обрезается «…»,
    полный показывается во всплывающей подсказке."""

    def __init__(self, master, on_change=None, row_h=54, icon_px=0, right_w=120):
        super().__init__(master, bg=th.CARD)
        self.on_change = on_change
        self.rh = S(row_h)
        self.icon_px = icon_px
        self.right_w = S(right_w)
        self.items = {}      # iid -> словарь строки
        self.order = []      # все строки в порядке сортировки
        self.view = []       # строки после фильтра
        self.checked = set()
        self.offset = self._target = 0.0
        self.hover = -1
        self._seq = 0
        self._job = None
        self._pred = None
        self._ell = {}
        self._used = []
        self._tip = self._tip_job = None
        self._tip_row = -1
        self.f_name = shared_font(master, family=th.FONT_SEMI, size=10)
        self.f_sub = shared_font(master, family=FONT, size=9)
        self.f_right = shared_font(master, family=th.FONT_SEMI, size=10)
        self.f_tag = shared_font(master, family=FONT, size=8)

        self.canvas = tk.Canvas(self, bg=th.CARD, highlightthickness=0)
        self.sb = ttk.Scrollbar(self, orient="vertical", command=self._on_sb)
        self.sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda e: self._schedule())
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.canvas.bind("<Enter>", lambda e: self.canvas.focus_set())
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", self._on_leave)
        self.canvas.bind("<Button-1>", self._on_click)

    # ---------- данные ----------
    def add(self, name, sub="", right="", tag="", payload=None, locked=False, keys=None,
            image=None, mid=False, right_fg=None):
        self._seq += 1
        iid = str(self._seq)
        name = clean_text(name) or "—"
        # right_fg — имя цвета темы для правой колонки («GREEN», «MUTED»): берётся при отрисовке,
        # поэтому смена темы перекрашивает и его
        it = {"right_fg": right_fg, "name": name, "sub": clean_text(sub), "right": clean_text(right),
              "tag": clean_text(tag), "payload": payload, "locked": locked,
              "keys": dict(keys or {}), "image": image, "mid": mid, "trunc": False}
        it["keys"].setdefault("name", name.lower())
        self.items[iid] = it
        self.order.append(iid)
        self._schedule()
        return iid

    def set_image(self, iid, photo):
        if iid in self.items:
            self.items[iid]["image"] = photo
            self._schedule()

    def checked_items(self):
        return [self.items[i] for i in self.checked if i in self.items]

    def set_checked(self, iid, on):
        it = self.items.get(iid)
        if it and not it["locked"]:
            (self.checked.add if on else self.checked.discard)(iid)

    def select_all(self):
        self._flush()
        for iid in self.view:
            self.set_checked(iid, True)
        self._redraw()
        if self.on_change:
            self.on_change()

    def select_none(self):
        self.checked.clear()
        self._redraw()
        if self.on_change:
            self.on_change()

    def apply_filter(self, pred=None):
        self._pred = pred
        self.offset = self._target = 0.0
        self._schedule()

    def sort_by(self, key, reverse=False):
        self.order.sort(key=lambda i: self.items[i]["keys"].get(key, ""), reverse=reverse)
        self._schedule()

    def remove(self, iids):
        for iid in iids:
            self.checked.discard(iid)
            self.items.pop(iid, None)
        self.order = [i for i in self.order if i in self.items]
        self._schedule()

    def clear(self):
        self.items.clear()
        self.order.clear()
        self.view.clear()
        self.checked.clear()
        self.offset = self._target = 0.0
        self._schedule()

    # ---------- перерисовка ----------
    def _schedule(self):
        if self._job is None:
            self._job = self.after(25, self._flush)

    def _flush(self):
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None
        if not self.winfo_exists():
            return
        pred = self._pred
        self.view = [i for i in self.order if pred is None or pred(self.items[i])]
        self._clamp()
        self._redraw()

    def _max_off(self):
        return max(0.0, len(self.view) * self.rh - self.canvas.winfo_height())

    def _clamp(self):
        m = self._max_off()
        self.offset = max(0.0, min(self.offset, m))
        self._target = max(0.0, min(self._target, m))

    def _update_sb(self):
        total = len(self.view) * self.rh
        h = self.canvas.winfo_height()
        if total <= h or total <= 0:
            self.sb.set(0.0, 1.0)
        else:
            self.sb.set(self.offset / total, (self.offset + h) / total)

    def _draw_check(self, x, y, size, on, bg):
        c = self.canvas
        if HAS_PIL:
            ph = get_photo(("cb", size, on, bg), lambda: checkbox_image(size, on, bg))
            self._used.append(ph)
            c.create_image(x, y, anchor="nw", image=ph)
        else:
            c.create_rectangle(x, y, x + size, y + size, outline=th.ACCENT if on else th.CHECK_OUTLINE,
                               fill=th.ACCENT if on else bg, width=2)
            if on:
                c.create_line(x + size * .25, y + size * .52, x + size * .43, y + size * .70,
                              x + size * .76, y + size * .32, fill="#ffffff", width=2)

    def _redraw(self):
        c = self.canvas
        c.delete("all")
        self._used = []
        W, H = c.winfo_width(), c.winfo_height()
        if W <= 2 or H <= 2:
            return
        rh, n = self.rh, len(self.view)
        off = int(round(self.offset))
        first = max(0, off // rh)
        last = min(n, (off + H) // rh + 1)
        pad, cb, gap = S(14), S(20), S(12)
        rw = self.right_w
        for idx in range(first, last):
            iid = self.view[idx]
            it = self.items[iid]
            on = iid in self.checked
            bg = th.ROW_CHECKED if on else (th.CARD_HOVER if idx == self.hover else th.CARD)
            y = idx * rh - off
            cy = y + rh / 2 - 0.5
            c.create_rectangle(0, y, W, y + rh - 1, fill=bg, outline=bg)
            c.create_line(0, y + rh - 1, W, y + rh - 1, fill=th.SEPARATOR)
            x = pad
            if it["locked"]:
                c.create_text(x + cb / 2, cy, text="🔒", fill=th.MUTED, font=(FONT, 10))
            else:
                self._draw_check(x, cy - cb / 2, cb, on, bg)
            x += cb + gap
            if self.icon_px:
                if it["image"] is not None:
                    c.create_image(x, cy - self.icon_px / 2, anchor="nw", image=it["image"])
                x += self.icon_px + gap
            dim = th.MUTED if it["locked"] else th.TEXT
            rfg = getattr(th, it["right_fg"], dim) if it.get("right_fg") else dim
            c.create_text(W - pad, cy - S(9), anchor="e", fill=rfg, font=self.f_right,
                          text=ellipsize(it["right"], self.f_right, rw, cache=self._ell))
            c.create_text(W - pad, cy + S(10), anchor="e", fill=th.MUTED, font=self.f_tag,
                          text=ellipsize(it["tag"], self.f_tag, rw, cache=self._ell))
            avail = W - pad - rw - gap - x
            name_s = ellipsize(it["name"], self.f_name, avail, cache=self._ell)
            sub_s = ellipsize(it["sub"], self.f_sub, avail, it["mid"], self._ell)
            c.create_text(x, cy - S(9), anchor="w", text=name_s, fill=dim, font=self.f_name)
            c.create_text(x, cy + S(10), anchor="w", text=sub_s, fill=th.MUTED, font=self.f_sub)
            it["trunc"] = name_s != it["name"] or sub_s != it["sub"]
        self._update_sb()

    # ---------- прокрутка ----------
    def _on_wheel(self, e):
        self._scroll_to(self._target + (-1 if e.delta > 0 else 1) * self.rh * 1.6)

    def _on_sb(self, *args):
        h = self.canvas.winfo_height()
        if args[0] == "moveto":
            total = len(self.view) * self.rh
            self.offset = self._target = max(0.0, min(float(args[1]) * total, self._max_off()))
            self._redraw()
        elif args[0] == "scroll":
            step = self.rh if args[2] == "units" else h * 0.9
            self._scroll_to(self._target + int(args[1]) * step)

    def _scroll_to(self, target):
        self._target = max(0.0, min(target, self._max_off()))
        if th.ANIM:
            th.ANIM.run(("scroll", id(self)), self._scroll_step)
        else:
            self.offset = self._target
            self._redraw()

    def _scroll_step(self, now, dt):
        self.offset = approach(self.offset, self._target, dt, 16.0, 0.5)
        self._redraw()
        return self.offset != self._target

    # ---------- мышь ----------
    def _row_at(self, y):
        idx = int((y + round(self.offset)) // self.rh)
        return idx if 0 <= idx < len(self.view) else -1

    def _on_click(self, e):
        self._hide_tip()
        idx = self._row_at(e.y)
        if idx < 0:
            return
        iid = self.view[idx]
        if self.items[iid]["locked"]:
            return
        self.set_checked(iid, iid not in self.checked)
        self._redraw()
        if self.on_change:
            self.on_change()

    def _on_motion(self, e):
        idx = self._row_at(e.y)
        if idx != self.hover:
            self.hover = idx
            self._redraw()
        if idx != self._tip_row:
            self._hide_tip()
            self._tip_row = idx
            if idx >= 0 and self.items[self.view[idx]]["trunc"]:
                self._tip_job = self.after(500, self._show_tip, idx, e.x_root, e.y_root)

    def _on_leave(self, _e=None):
        self.hover = -1
        self._tip_row = -1
        self._hide_tip()
        self._redraw()

    def _show_tip(self, idx, x, y):
        self._tip_job = None
        if idx != self.hover or idx >= len(self.view):
            return
        it = self.items[self.view[idx]]
        text = "\n".join(t for t in (it["name"], it["sub"], it["tag"]) if t)
        tip = tk.Toplevel(self)
        tip.wm_overrideredirect(True)
        try:
            tip.wm_attributes("-topmost", True)
        except tk.TclError:
            pass
        tk.Label(tip, text=text, bg=th.CARD_HOVER2, fg=th.TEXT, font=(FONT, 9), padx=S(10),
                 pady=S(6), justify="left", wraplength=S(560)).pack()
        tip.wm_geometry(f"+{x + S(14)}+{y + S(18)}")
        self._tip = tip

    def _hide_tip(self):
        if self._tip_job:
            self.after_cancel(self._tip_job)
            self._tip_job = None
        if self._tip is not None:
            self._tip.destroy()
            self._tip = None
