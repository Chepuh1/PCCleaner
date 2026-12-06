r"""Файл настроек %APPDATA%\PCCleaner\state.json: чтение и атомарная запись."""

import json
import os


# ───────────────────────── Настройки и белый список ─────────────────────────
STATE_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "PCCleaner")
STATE_FILE = os.path.join(STATE_DIR, "state.json")


def load_state():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(state):
    """Атомарная запись: сначала во временный файл, потом замена."""
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
        os.replace(tmp, STATE_FILE)
    except OSError:
        # журнал импортируется здесь: модуль log сам зависит от state
        import logging
        logging.getLogger("pcc.state").warning("Не удалось сохранить настройки", exc_info=True)
