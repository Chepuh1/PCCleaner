"""Анимации и сглаженная графика (Pillow, суперсэмплинг)."""

import time

from pcc.compat import HAS_PIL, Image, ImageDraw, ImageTk
from pcc.log import get_log
from pcc.ui import theme as th
from pcc.ui.theme import S
from pcc.utils import blend

log = get_log(__name__)


# ───────────────────────── Анимации и графика ─────────────────────────
th.ANIM = None  # единый аниматор: один таймер на все анимации (экономит процессор)


class Animator:
    def __init__(self, root):
        self.root = root
        self.jobs = {}
        self.running = False
        self.last = 0.0

    def run(self, key, fn):
        """fn(now, dt) → True, пока анимация не закончена."""
        self.jobs[key] = fn
        if not self.running:
            self.running = True
            self.last = time.perf_counter()
            self.root.after(16, self._tick)

    def _tick(self):
        now = time.perf_counter()
        dt = min(now - self.last, 0.05)
        self.last = now
        for key, fn in list(self.jobs.items()):
            try:
                alive = fn(now, dt)
            except Exception:  # виджет уничтожен или ошибка — задачу снимаем
                log.debug("Анимация %s остановлена", key, exc_info=True)
                alive = False
            if not alive and self.jobs.get(key) is fn:
                self.jobs.pop(key, None)
        if self.jobs:
            self.root.after(16, self._tick)
        else:
            self.running = False


def ring_photo(size, ring, margin, segs, bg, track, gap=0.0):
    """Сглаженное кольцо (Pillow). Рисуется в 4× размере секторами и «дыркой» в центре,
    затем усредняется 4×4 пикселя — края ровные, без ореолов и размытия."""
    if not HAS_PIL:
        return None
    ss = 4
    size = int(size)
    big = size * ss
    m = margin * ss
    outer = [m, m, big - m - 1, big - m - 1]
    im = m + ring * ss
    inner = [im, im, big - im - 1, big - im - 1]
    img = Image.new("RGB", (big, big), bg)
    d = ImageDraw.Draw(img)
    d.ellipse(outer, fill=track)
    ang = 0.0
    for color, sweep in segs:
        draw = sweep - gap
        if sweep >= 359.5:
            d.ellipse(outer, fill=color)
        elif draw > 0.3:
            d.pieslice(outer, ang, ang + draw, fill=color)
        ang += sweep
    d.ellipse(inner, fill=bg)
    img = img.rotate(90).reduce(ss)  # старт сверху; усреднение блоков 4×4
    return ImageTk.PhotoImage(img)


def draw_ring(canvas, size, ring, margin, segs, bg, track, gap=0.0):
    photo = ring_photo(size, ring, margin, segs, bg, track, gap)
    if photo is not None:
        canvas.create_image(0, 0, anchor="nw", image=photo)
        canvas._ring_img = photo  # держим ссылку, иначе картинка исчезнет
        return
    c = size / 2
    r_mid = c - margin - ring / 2
    box = (c - r_mid, c - r_mid, c + r_mid, c + r_mid)
    canvas.create_oval(*box, outline=track, width=ring)
    start = 90.0
    for color, sweep in segs:
        draw = 359.9 if sweep >= 359.5 else max(sweep - gap, 0.5)
        canvas.create_arc(*box, start=start, extent=-draw, style="arc",
                          outline=color, width=ring)
        start -= sweep


# ───────────────────────── Сглаженная графика (Pillow, суперсэмплинг) ─────────────────────────
_PHOTOS = {}


def get_photo(key, make):
    """Кэш готовых картинок. Виджеты хранят и свою ссылку, поэтому очистка кэша безопасна."""
    ph = _PHOTOS.get(key)
    if ph is None:
        if len(_PHOTOS) > 500:
            _PHOTOS.clear()
        ph = _PHOTOS[key] = ImageTk.PhotoImage(make())
    return ph


def swatch_image(d, ring, fill, bg, ss=4):
    """Кружок-образец темы: цвет акцента в кольце цвета фона темы."""
    img = Image.new("RGB", (d * ss, d * ss), bg)
    dr = ImageDraw.Draw(img)
    dr.ellipse([0, 0, d * ss - 1, d * ss - 1], fill=ring)
    k = int(d * ss * 0.22)
    dr.ellipse([k, k, d * ss - 1 - k, d * ss - 1 - k], fill=fill)
    return img.reduce(ss)


def pill_image(w, h, fill, bg, ss=4):
    """Скруглённая «таблетка» со сглаженными краями."""
    img = Image.new("RGB", (w * ss, h * ss), bg)
    ImageDraw.Draw(img).rounded_rectangle([0, 0, w * ss - 1, h * ss - 1],
                                          radius=h * ss / 2, fill=fill)
    return img.reduce(ss)


def bar_image(w, h, fill_w, fill, track, bg, ss=4):
    """Полоса прогресса: дорожка и заполненная часть со скруглёнными концами."""
    img = Image.new("RGB", (w * ss, h * ss), bg)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w * ss - 1, h * ss - 1], radius=h * ss / 2, fill=track)
    if fill_w > 0:
        fw = max(fill_w, h) * ss
        d.rounded_rectangle([0, 0, min(fw, w * ss) - 1, h * ss - 1], radius=h * ss / 2,
                            fill=fill)
    return img.reduce(ss)


def toggle_image(w, h, t, enabled, bg, ss=4):
    img = Image.new("RGB", (w * ss, h * ss), bg)
    d = ImageDraw.Draw(img)
    if enabled:
        track, knob = blend(th.TRACK_OFF, th.ACCENT, t), "#ffffff"
    else:
        track, knob = th.DISABLED, th.KNOB_OFF
    d.rounded_rectangle([0, 0, w * ss - 1, h * ss - 1], radius=h * ss / 2, fill=track)
    pad = S(3) * ss
    dd = h * ss - 2 * pad
    x = pad + (w * ss - 2 * pad - dd) * t
    d.ellipse([x, pad, x + dd, pad + dd], fill=knob)
    return img.reduce(ss)


def pill_canvas(canvas, x0, y0, x1, y1, fill):
    """Запасной вариант без Pillow: «таблетка» из двух кругов и прямоугольника."""
    h = y1 - y0
    r = h / 2
    canvas.create_oval(x0, y0, x0 + h, y1, fill=fill, outline=fill)
    canvas.create_oval(x1 - h, y0, x1, y1, fill=fill, outline=fill)
    canvas.create_rectangle(x0 + r, y0, x1 - r, y1, fill=fill, outline=fill)


def checkbox_image(size, on, bg, ss=4):
    """Сглаженный флажок: пустой с рамкой или закрашенный с галочкой."""
    s_ = size * ss
    img = Image.new("RGB", (s_, s_), bg)
    d = ImageDraw.Draw(img)
    r = s_ * 0.26
    if on:
        d.rounded_rectangle([0, 0, s_ - 1, s_ - 1], radius=r, fill=th.ACCENT)
        d.line([(s_ * 0.25, s_ * 0.52), (s_ * 0.43, s_ * 0.70), (s_ * 0.76, s_ * 0.32)],
               fill="#ffffff", width=max(2, int(s_ * 0.13)), joint="curve")
    else:
        t = ss * 2
        d.rounded_rectangle([0, 0, s_ - 1, s_ - 1], radius=r, fill=th.CHECK_OUTLINE)
        d.rounded_rectangle([t, t, s_ - 1 - t, s_ - 1 - t], radius=max(r - t, 1), fill=bg)
    return img.reduce(ss)


def ellipsize(text, font, maxw, mid=False, cache=None):
    """Обрезает строку по ширине в пикселях: «длинное назв…» или «начало…конец» для путей (mid=True)."""
    if maxw <= 4:
        return ""
    key = (id(font), text, maxw, mid)
    if cache is not None and key in cache:
        return cache[key]
    if font.measure(text) <= maxw:
        res = text
    elif not mid:
        lo, hi = 0, len(text)
        while lo < hi:
            m = (lo + hi + 1) // 2
            if font.measure(text[:m].rstrip() + "…") <= maxw:
                lo = m
            else:
                hi = m - 1
        res = text[:lo].rstrip() + "…"
    else:
        n = len(text)
        lo, hi = 0, n
        while lo < hi:  # lo — сколько символов оставить всего (поровну с начала и конца)
            k = (lo + hi + 1) // 2
            if font.measure(text[:(k + 1) // 2] + "…" + text[n - k // 2:]) <= maxw:
                lo = k
            else:
                hi = k - 1
        res = text[:(lo + 1) // 2] + "…" + text[n - lo // 2:]
    if cache is not None:
        if len(cache) > 4000:
            cache.clear()
        cache[key] = res
    return res
