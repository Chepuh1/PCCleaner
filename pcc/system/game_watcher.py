"""Автовключение игрового режима при запуске игры из списка."""

import os
import threading

from pcc.engine.protect import _norm
from pcc.log import get_log
from pcc.system.gamemode import game_mode_off, game_mode_on, game_mode_state
from pcc.system.games import get_games_cfg, guess_game_name, process_path
from pcc.system.memory import list_processes

log = get_log(__name__)


# ───────────────────────── Автовключение игрового режима ─────────────────────────
class GameWatcher(threading.Thread):
    """Раз в пару секунд смотрит список процессов. Запустилась игра из списка — включает
    игровой режим с её профилем; закрылись все такие игры — возвращает настройки.
    Если игровой режим выключили вручную во время игры, до её закрытия он не включается."""

    INTERVAL = 2.0
    GRACE = 3  # столько проверок подряд игры нет — тогда выключаем (лаунчеры перезапускают exe)

    def __init__(self, q, admin):
        super().__init__(daemon=True)
        self.q, self.admin = q, admin
        self.stop_flag = threading.Event()
        self._lock = threading.Lock()
        self._cfg = get_games_cfg()
        self._active = None      # exe игры, для которой режим включён автоматически
        self._suppressed = set()  # игры, для которых режим выключили вручную
        self._missing = 0

    def set_cfg(self, cfg):
        with self._lock:
            self._cfg = {"auto": bool(cfg.get("auto")),
                         "profiles": [dict(p) for p in cfg.get("profiles", [])]}

    def _running(self, profiles):
        """{нормализованный путь: профиль} для запущенных игр из списка."""
        by_name = {}
        for p in profiles:
            by_name.setdefault(os.path.basename(p["exe"]).lower(), []).append(p)
        found = {}
        for pid, name in list_processes():
            cands = by_name.get(name.lower())
            if not cands:
                continue
            path = process_path(pid)
            if path:
                key = _norm(path)
                for p in cands:
                    if _norm(p["exe"]) == key:
                        found[key] = p
            else:  # путь не прочитать (античит) — доверяем имени файла
                found.setdefault(_norm(cands[0]["exe"]), cands[0])
        return found

    def run(self):
        while not self.stop_flag.wait(self.INTERVAL):
            try:
                self._tick()
            except Exception:
                log.exception("Ошибка автовключения игрового режима")

    def _tick(self):
        with self._lock:
            cfg = self._cfg
        profiles = [p for p in cfg["profiles"] if p.get("auto", True)]
        state = game_mode_state()
        auto_exe = state.get("auto") if state else None
        if not profiles and not auto_exe:
            self._suppressed.clear()
            return
        running = self._running(profiles)
        self._suppressed &= set(running)

        if state is None:
            if self._active:
                if self._active in running:
                    self._suppressed.add(self._active)  # выключили вручную во время игры
                self._active = None
            if not cfg["auto"]:
                return
            for key, p in running.items():
                if key in self._suppressed:
                    continue
                ok, lines = game_mode_on(self.admin, p.get("tweaks"), auto=p["exe"])
                now = game_mode_state() or {}
                if ok and now.get("auto") != p["exe"]:
                    return  # за долю секунды до нас режим включили вручную — он не наш
                if ok:
                    self._active, self._missing = key, 0
                self.q.put(("game_auto", True, p.get("name") or guess_game_name(p["exe"]),
                            ok, lines))
                return
        elif auto_exe:
            self._active = _norm(auto_exe)
            if running:  # пока идёт хотя бы одна игра из списка — режим остаётся
                self._missing = 0
                return
            self._missing += 1
            if self._missing >= self.GRACE:
                ok, lines = game_mode_off()
                self.q.put(("game_auto", False, guess_game_name(auto_exe), ok, lines))
                self._active, self._missing = None, 0
        # режим включён вручную — не вмешиваемся
