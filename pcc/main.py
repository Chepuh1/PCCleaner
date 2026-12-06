"""Точка входа: проверка Pillow, создание главного окна."""

import os
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from tkinter import messagebox

from pcc.compat import HAS_PIL
from pcc.config import APP_NAME, APP_VERSION, AUTO_CLOSE_IDE, FROZEN, IS_WIN, NO_WINDOW
from pcc.i18n import T
from pcc.launch import close_ide_windows, launched_from_pycharm, relaunch_detached
from pcc.log import log_startup, setup_logging
from pcc.state import load_state, save_state
from pcc.ui import theme as th
from pcc.ui.app import CleanerApp
from pcc.ui.theme import FONT, enable_hidpi


def pip_python():
    """python.exe рядом с текущим интерпретатором (у pythonw нет вывода для pip)."""
    exe = sys.executable
    if os.path.basename(exe).lower() == "pythonw.exe":
        cand = os.path.join(os.path.dirname(exe), "python.exe")
        if os.path.exists(cand):
            return cand
    return exe


def ensure_pillow():
    """Без Pillow графика рисуется грубо (рваные края). Предлагаем установить модуль
    и перезапускаем программу. True — текущий процесс нужно завершить."""
    if HAS_PIL or FROZEN or not IS_WIN or "--no-pillow" in sys.argv:
        return False
    if load_state().get("skip_pillow"):
        return False
    root = tk.Tk()
    root.withdraw()
    try:
        root.attributes("-topmost", True)
    except tk.TclError:
        pass
    try:
        ans = messagebox.askyesnocancel(
            T("PCCleaner — чёткая графика"),
            T("Для ровной сглаженной графики нужен модуль Pillow, но он не установлен "
            "в этом окружении Python. Без него края диаграмм и кнопок получаются рваными.\n\n"
            "Установить сейчас? (pip install pillow, нужен интернет, около 10–30 секунд)\n\n"
            "Да — установить и перезапустить\nНет — не предлагать больше\nОтмена — спросить в следующий раз"),
            parent=root)
        if ans is None:
            return False
        if ans is False:
            st = load_state()
            st["skip_pillow"] = True
            save_state(st)
            return False

        win = tk.Toplevel(root)
        win.title(T("Установка Pillow"))
        win.configure(bg=th.BG)
        tk.Label(win, text=T("Устанавливаю Pillow…\nПодождите, окно закроется само."), bg=th.BG,
                 fg=th.TEXT, font=(FONT, 11), padx=36, pady=28).pack()
        win.update()
        with tempfile.TemporaryFile("w+", encoding="utf-8", errors="ignore") as log:
            proc = subprocess.Popen(
                [pip_python(), "-m", "pip", "install", "--disable-pip-version-check", "pillow"],
                stdout=log, stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
            while proc.poll() is None:
                win.update()
                time.sleep(0.05)
            log.seek(0)
            tail = log.read()[-700:]
        win.destroy()
        if proc.returncode == 0:
            if not relaunch_detached():
                messagebox.showinfo(APP_NAME, T("Pillow установлен. Запустите программу снова."),
                                    parent=root)
            return True
        messagebox.showerror(
            APP_NAME,
            T("Не удалось установить Pillow автоматически.\nУстановите вручную: откройте "
            "терминал PyCharm и выполните\n\n    pip install pillow\n\n") + tail, parent=root)
        return False
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass


def export_icon(path):
    """--export-icon PATH: сохранить значок программы (16–256 px) для сборки .exe."""
    from pcc.ui.winstyle import app_icon_image
    sizes = [(s, s) for s in (16, 24, 32, 48, 64, 128, 256)]
    app_icon_image(256).save(path, sizes=sizes)


def main():
    argv = sys.argv[1:]
    if "--export-icon" in argv:
        i = argv.index("--export-icon")
        export_icon(argv[i + 1] if i + 1 < len(argv) else "app.ico")
        return
    setup_logging(debug="--debug" in argv)
    enable_hidpi()
    keep = "--keep-ide" in argv
    from_ide = launched_from_pycharm()

    # Запуск из PyCharm: отрываемся от окна Run / консоли Python и выходим из него.
    if (IS_WIN and not FROZEN and not keep and "--detached" not in argv
            and from_ide and relaunch_detached()):
        return

    if ensure_pillow():
        return

    app = CleanerApp(start_minimized="--minimized" in argv)
    log_startup(APP_VERSION, app.admin)
    if AUTO_CLOSE_IDE and IS_WIN and not FROZEN and not keep and from_ide:
        app.after(2000, lambda: threading.Thread(
            target=close_ide_windows, daemon=True).start())
    app.mainloop()
