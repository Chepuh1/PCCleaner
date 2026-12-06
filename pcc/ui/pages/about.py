"""Раздел «О приложении»: окно со сведениями о программе и контактами."""

import os
import platform
import time
import tkinter as tk
import webbrowser
from tkinter import messagebox

from pcc import i18n
from pcc.compat import HAS_PIL, ImageTk
from pcc.config import APP_NAME, APP_VERSION, FROZEN, IS_WIN, SOCIAL_LINKS
from pcc.i18n import T
from pcc.launch import struct_bits
from pcc.ui import theme as th
from pcc.ui.theme import FONT, S
from pcc.ui.widgets import FlatButton, WrapLabel
from pcc.ui.winstyle import app_icon_image


class AboutPage:
    """Раздел «О приложении»: окно со сведениями о программе и контактами.
    Примесь к CleanerApp: методы работают с его атрибутами через self."""

    # ======================= Раздел «О приложении» =======================
    def _build_about(self, parent):
        page = tk.Frame(parent, bg=th.BG)

        top = tk.Frame(page, bg=th.CARD)
        top.pack(fill="x", padx=S(28), pady=S(8))
        if HAS_PIL:
            self._about_icon = ImageTk.PhotoImage(app_icon_image(S(72)))
            tk.Label(top, image=self._about_icon, bg=th.CARD).pack(
                side="left", anchor="n", padx=(S(20), S(16)), pady=S(18))
        info = tk.Frame(top, bg=th.CARD)
        info.pack(side="left", fill="both", expand=True, padx=(0 if HAS_PIL else S(20), S(20)),
                  pady=S(16))
        head = tk.Frame(info, bg=th.CARD)
        head.pack(fill="x")
        tk.Label(head, text=APP_NAME, bg=th.CARD, fg=th.TEXT, font=(FONT, 18, "bold")).pack(side="left")
        tk.Label(head, text=T("Версия {0}").format(APP_VERSION), bg=th.CARD, fg=th.MUTED,
                 font=(FONT, 10)).pack(side="left", padx=S(12), pady=(S(8), 0))
        WrapLabel(info, bg=th.CARD, fg=th.TEXT, font=(FONT, 10),
                  text=T("Бесплатная программа для Windows, которая помогает держать компьютер "
                         "в порядке: освобождает место на диске, ускоряет систему, удаляет "
                         "ненужные программы и сохраняет важные файлы и настройки в резервную "
                         "копию.")).pack(fill="x", pady=(S(6), 0))

        feat = self._card(page, T("ВОЗМОЖНОСТИ"))
        for line in (T("🧹  Очистка — временные файлы, кэш браузеров, корзина, особые файлы и "
                       "белый список"),
                     T("⚡  Производительность — нагрузка CPU, GPU и RAM, очистка памяти и "
                       "игровой режим"),
                     T("📦  Программы — удаление программ, игр и приложений Microsoft Store"),
                     T("🚀  Автозагрузка — что запускается вместе с Windows, включение и "
                       "отключение в один клик"),
                     T("💾  Бэкап — архив .zip с файлами и настройками в один клик")):
            WrapLabel(feat, text=line, bg=th.CARD, fg=th.TEXT, font=(FONT, 10)).pack(
                fill="x", padx=S(20), pady=(S(6), 0))
        tk.Frame(feat, bg=th.CARD, height=S(12)).pack()

        fb = self._card(page, T("ОБРАТНАЯ СВЯЗЬ"))
        WrapLabel(fb, bg=th.CARD, fg=th.TEXT, font=(FONT, 10),
                  text=T("Нашли ошибку или есть идея, как сделать программу лучше? Напишите "
                         "мне — буду рад любому отзыву.")).pack(fill="x", padx=S(20), pady=(S(6), 0))
        links = tk.Frame(fb, bg=th.CARD)
        links.pack(fill="x", padx=S(20), pady=(S(10), S(4)))
        row = None
        for i, (title, handle, url) in enumerate(SOCIAL_LINKS):
            if i % 3 == 0:  # не больше трёх кнопок в строке — длинные адреса не обрезаются
                row = tk.Frame(links, bg=th.CARD)
                row.pack(fill="x")
            b = FlatButton(row, f"{title}   {handle}", lambda u=url: self.open_link(u),
                           bg=th.CARD_HOVER, hover=th.CARD_HOVER2, fg=th.TEXT, size=10, padx=16, pady=8)
            b.pack(side="left", padx=(0, S(8)), pady=(0, S(6)))
        sysrow = tk.Frame(fb, bg=th.CARD)
        sysrow.pack(fill="x", padx=S(20), pady=(S(4), S(16)))
        FlatButton(sysrow, T("📋  Скопировать данные о системе"), self.copy_system_info,
                   bg=th.CARD, hover=th.CARD_HOVER, fg=th.MUTED, size=9, padx=12, pady=6).pack(side="left")
        self.about_status = tk.Label(sysrow, text="", bg=th.CARD, fg=th.GREEN, font=(FONT, 9))
        self.about_status.pack(side="left", padx=S(10))

        tk.Label(page, text=f"© {time.strftime('%Y')} {APP_NAME}  •  {self.system_info()}",
                 bg=th.BG, fg=th.MUTED, font=(FONT, 9)).pack(side="bottom", pady=S(12))
        return page

    def system_info(self):
        """Строка для сообщений об ошибках: версия программы, Windows, Python."""
        build = "exe" if FROZEN else "py"
        return (f"{APP_NAME} {APP_VERSION} ({build}, {i18n.LANG})  •  Windows {platform.version()}  •  "
                f"Python {platform.python_version()} {struct_bits()}-bit")

    def copy_system_info(self):
        self.clipboard_clear()
        self.clipboard_append(self.system_info())
        self.about_status.config(text=T("Скопировано — вставьте в сообщение об ошибке"))
        self.after(4000, lambda: self.about_status.config(text=""))

    def open_link(self, url):
        try:
            if IS_WIN:
                os.startfile(url)
            else:
                webbrowser.open(url)
        except OSError as e:
            messagebox.showerror(APP_NAME, T("Не удалось открыть ссылку:\n{0}").format(e))
