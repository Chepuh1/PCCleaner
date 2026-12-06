"""Запуск: python -m pcc (или python pcc, или перезапуск по пути к этому файлу)."""
import os
import sys

if not __package__:  # запущен как файл, а не как модуль
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pcc.main import main  # noqa: E402

main()
