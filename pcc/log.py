r"""Журнал ошибок: %APPDATA%\PCCleaner\logs\pccleaner.log.

Файл ограничен по размеру (1 МБ, хранятся ещё 3 предыдущих). Пишутся предупреждения и ошибки
с полной трассировкой, необработанные исключения (в том числе в потоках и обработчиках окна)
и аварийные падения интерпретатора (crash.log). Подробный режим: запуск с --debug
или переменная окружения PCC_DEBUG=1.

В модулях: log = get_log(__name__); log.warning(...), log.exception(...)."""

import faulthandler
import logging
import logging.handlers
import os
import platform
import sys
import threading

from pcc.state import STATE_DIR

LOG_DIR = os.path.join(STATE_DIR, "logs")
LOG_FILE = os.path.join(LOG_DIR, "pccleaner.log")
CRASH_FILE = os.path.join(LOG_DIR, "crash.log")
_FORMAT = "%(asctime)s %(levelname)-7s %(name)s [%(threadName)s] %(message)s"

_root = logging.getLogger("pcc")
_root.addHandler(logging.NullHandler())  # до setup_logging() сообщения никуда не уходят
_crash_file = None


def get_log(name):
    """Логгер модуля: get_log(__name__) → «pcc.system.programs»."""
    return logging.getLogger(name if name.startswith("pcc") else "pcc." + name)


def setup_logging(debug=False):
    """Включает запись в файл. Вызывается один раз при старте программы."""
    global _crash_file
    debug = debug or os.environ.get("PCC_DEBUG") == "1"
    _root.setLevel(logging.DEBUG if debug else logging.INFO)
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        fh = logging.handlers.RotatingFileHandler(LOG_FILE, maxBytes=1_000_000, backupCount=3,
                                                  encoding="utf-8", delay=True)
        fh.setFormatter(logging.Formatter(_FORMAT))
        _root.addHandler(fh)
    except OSError:
        pass  # нет доступа к папке настроек — работаем без журнала
    if sys.stderr is not None and not getattr(sys, "frozen", False):
        sh = logging.StreamHandler()  # при запуске из консоли/PyCharm — ещё и туда
        sh.setLevel(logging.DEBUG if debug else logging.WARNING)
        sh.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
        _root.addHandler(sh)
    try:  # падения внутри C-кода (ctypes, Tk) — трассировка всех потоков в crash.log
        _crash_file = open(CRASH_FILE, "a", encoding="utf-8")
        faulthandler.enable(_crash_file, all_threads=True)
    except OSError:
        pass

    sys.excepthook = _excepthook
    threading.excepthook = _thread_excepthook


def log_startup(version, admin):
    _root.info("Запуск PCCleaner %s • Windows %s • Python %s %s • %s%s",
               version, platform.version(), platform.python_version(),
               platform.architecture()[0], "exe" if getattr(sys, "frozen", False) else "исходники",
               " • администратор" if admin else "")


def _excepthook(exc_type, exc, tb):
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc, tb)
        return
    _root.critical("Необработанная ошибка", exc_info=(exc_type, exc, tb))


def _thread_excepthook(args):
    if args.exc_type is SystemExit:
        return
    _root.error("Необработанная ошибка в потоке %s",
                args.thread.name if args.thread else "?",
                exc_info=(args.exc_type, args.exc_value, args.exc_traceback))
