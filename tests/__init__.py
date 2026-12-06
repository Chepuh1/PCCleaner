"""Автотесты PCCleaner. Запуск из папки проекта:

    python -m unittest discover -s tests -v      (или run_tests.bat)

Перед импортом программы APPDATA подменяется временной папкой: тесты не видят и не меняют
настоящие настройки, белый список и журнал. Файлы удаляются только во временных папках,
настройки Windows не меняются (системные вызовы подменены)."""

import atexit
import os
import shutil
import sys
import tempfile

_TMP_APPDATA = tempfile.mkdtemp(prefix="pcc_tests_appdata_")
os.environ["APPDATA"] = _TMP_APPDATA
atexit.register(shutil.rmtree, _TMP_APPDATA, ignore_errors=True)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
