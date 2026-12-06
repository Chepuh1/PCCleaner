"""Система: профили игр, автовключение, видеокарта, HAGS, приложения Store, настройки."""

import os
import queue
import unittest
from unittest import mock

from pcc import state
from pcc.system import game_watcher, games, gpu, programs
from pcc.system.game_watcher import GameWatcher
from pcc.utils import clean_text, fmt_size

GAME = r"C:\Games\Test Game\testgame.exe"


class StateTest(unittest.TestCase):
    def test_round_trip_and_no_temp_file(self):
        st = state.load_state()
        st["test_key"] = {"ключ": [1, 2, 3]}
        state.save_state(st)
        self.assertEqual(state.load_state()["test_key"], {"ключ": [1, 2, 3]})
        self.assertFalse(os.path.exists(state.STATE_FILE + ".tmp"))


class UtilsTest(unittest.TestCase):
    def test_fmt_size(self):
        self.assertEqual(fmt_size(0), "0 Б")
        self.assertEqual(fmt_size(1536), "1.5 КБ")
        self.assertEqual(fmt_size(5 * 1024 ** 3), "5.0 ГБ")

    def test_clean_text(self):
        self.assertEqual(clean_text("  a\x00\tb  \n c "), "a b c")


class GameNameTest(unittest.TestCase):
    def test_names(self):
        cases = {
            r"C:\Program Files (x86)\Steam\steamapps\common\Far Cry 6\bin\FarCry6.exe": "Far Cry 6",
            r"C:\Program Files\Epic Games\Metro2033Redux\metro.exe": "Metro2033Redux",
            r"C:\Games\Football Manager 27\fm.exe": "Football Manager 27",
            r"D:\Stalker2\Binaries\Win64\Stalker2-Win64-Shipping.exe": "Stalker2",
            r"C:\Users\me\AppData\Roaming\.minecraft\runtime\java\bin\javaw.exe": "Minecraft (Java)",
        }
        for path, want in cases.items():
            self.assertEqual(games.guess_game_name(path), want, path)

    def test_profiles_saved_with_defaults(self):
        games.save_games_cfg({"auto": True, "profiles": [{"exe": GAME}]})
        cfg = games.get_games_cfg()
        self.assertTrue(cfg["auto"])
        p = cfg["profiles"][0]
        self.assertEqual(p["name"], "Test Game")
        self.assertTrue(p["auto"])
        self.assertEqual(p["tweaks"], {"power": True, "gamebar": True, "visual": True,
                                       "throttle": True})
        self.assertIsNone(p["gpu"])


class GpuPreferenceTest(unittest.TestCase):
    """Строка Windows «AppStatus=…;GpuPreference=2;»: служебные пары не теряются."""

    def setUp(self):
        self.reg = {}
        patches = [mock.patch.object(games, "_gpu_read_raw", lambda exe: self.reg.get(exe)),
                   mock.patch.object(games, "_gpu_write_raw", self._write)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def _write(self, exe, raw):
        if raw:
            self.reg[exe] = raw
        else:
            self.reg.pop(exe, None)
        return True

    def test_set_change_and_remove_keep_other_pairs(self):
        self.reg[GAME] = "AppStatus=4096;"
        self.assertIsNone(games.get_gpu_pref(GAME))
        games.set_gpu_pref(GAME, games.GPU_POWER)
        self.assertEqual(self.reg[GAME], "AppStatus=4096;GpuPreference=2;")
        games.set_gpu_pref(GAME, games.GPU_SAVING)
        self.assertEqual(self.reg[GAME], "AppStatus=4096;GpuPreference=1;")
        self.assertEqual(games.get_gpu_pref(GAME), 1)
        games.set_gpu_pref(GAME, None)
        self.assertEqual(self.reg[GAME], "AppStatus=4096;")

    def test_value_removed_when_nothing_left(self):
        games.set_gpu_pref(GAME, 2)
        games.set_gpu_pref(GAME, None)
        self.assertNotIn(GAME, self.reg)


class HagsTest(unittest.TestCase):
    ADS = [{"name": "AMD Radeon 780M Graphics", "discrete": False, "integrated": True,
            "hags_supported": False, "hags_enabled": False},
           {"name": "NVIDIA GeForce RTX 5060 Laptop GPU", "discrete": True, "integrated": False,
            "hags_supported": True, "hags_enabled": True}]

    def test_roles_on_hybrid_laptop(self):
        self.assertEqual(gpu.gpu_roles(self.ADS),
                         ("AMD Radeon 780M Graphics", "NVIDIA GeForce RTX 5060 Laptop GPU"))

    def test_state_from_driver(self):
        with mock.patch.object(gpu, "winreg", None):  # без чтения настоящего реестра
            hs = gpu.get_hags_state(self.ADS)
        self.assertTrue(hs["supported"] and hs["enabled"] and hs["wanted"])
        self.assertFalse(hs["pending"])
        self.assertEqual(hs["names"], ["NVIDIA GeForce RTX 5060 Laptop GPU"])

    def test_unsupported(self):
        with mock.patch.object(gpu, "winreg", None):
            hs = gpu.get_hags_state(self.ADS[:1])
        self.assertFalse(hs["supported"] or hs["pending"])


class StoreNamesTest(unittest.TestCase):
    FULL = "Microsoft.WindowsTerminal_1.25.3131.0_x64__8wekyb3d8bbwe"

    def test_short_resource_is_expanded(self):
        seen = []

        def load(src, buf, size, _r):
            seen.append(src)
            if src.endswith("/Resources/AppStoreName}"):
                buf.value = "Терминал"
                return 0
            return 1

        got = programs._res_string(load, self.FULL, "Microsoft.WindowsTerminal",
                                   "ms-resource:AppStoreName")
        self.assertEqual(got, "Терминал")
        self.assertEqual(seen[0], "@{" + self.FULL +
                         "?ms-resource://Microsoft.WindowsTerminal/Resources/AppStoreName}")

    def test_plain_name_and_failure(self):
        self.assertEqual(programs._res_string(None, self.FULL, "X", " OneDrive "), "OneDrive")
        self.assertEqual(programs._res_string(lambda *a: 1, self.FULL, "X", "ms-resource:A"), "")

    def test_pretty_package_name_and_publisher(self):
        self.assertEqual(programs.pretty_package_name("AdvancedMicroDevicesInc-2.AMDRadeonSoftware"),
                         "AMD Radeon Software")
        self.assertEqual(programs.store_publisher('CN="Anthropic, PBC", O=Anthropic'),
                         "Anthropic, PBC")


class GameWatcherTest(unittest.TestCase):
    """Автовключение игрового режима: настройки Windows подменены, процессы — тоже."""

    def setUp(self):
        self.st = {"game": None}
        self.log, self.procs, self.paths = [], [], {}
        repl = {
            "game_mode_on": self._on, "game_mode_off": self._off,
            "game_mode_state": lambda: self.st["game"],
            "list_processes": lambda: list(self.procs),
            "process_path": lambda pid: self.paths.get(pid, ""),
        }
        for name, fn in repl.items():
            p = mock.patch.object(game_watcher, name, fn)
            p.start()
            self.addCleanup(p.stop)
        self.q = queue.Queue()
        self.w = GameWatcher(self.q, admin=False)
        self.w.set_cfg({"auto": True, "profiles": [
            {"exe": GAME, "name": "Test Game", "auto": True,
             "tweaks": {"power": True, "gamebar": True, "visual": False, "throttle": True}}]})

    def _on(self, admin, tweaks=None, auto=None):
        if self.st["game"]:
            return True, ["уже"]
        self.st["game"] = {"auto": auto, "tweaks": tweaks}
        self.log.append(("on", auto))
        return True, []

    def _off(self):
        self.st["game"] = None
        self.log.append(("off",))
        return True, []

    def start_game(self, pid, path=GAME):
        self.procs.append((pid, os.path.basename(GAME)))
        if path:
            self.paths[pid] = path

    def test_launch_and_exit_with_grace_period(self):
        self.w._tick()
        self.assertEqual(self.log, [])
        self.start_game(1, GAME.upper())  # регистр пути не важен
        self.w._tick()
        self.assertEqual(self.log, [("on", GAME)])
        self.assertFalse(self.st["game"]["tweaks"]["visual"])  # профиль игры применён
        self.assertEqual(self.q.get_nowait()[:3], ("game_auto", True, "Test Game"))
        self.w._tick()
        self.assertEqual(len(self.log), 1)  # повторно не включает
        self.procs.clear()
        self.w._tick()
        self.w._tick()
        self.assertEqual(len(self.log), 1)  # лаунчер может перезапустить exe — ждём
        self.w._tick()
        self.assertEqual(self.log[-1], ("off",))
        self.assertEqual(self.q.get_nowait()[:3], ("game_auto", False, "Test Game"))

    def test_manual_off_during_game_is_respected(self):
        self.start_game(1)
        self.w._tick()
        self._off()  # пользователь выключил кнопкой
        self.w._tick()
        self.w._tick()
        self.assertEqual(self.log.count(("on", GAME)), 1)
        self.procs.clear()
        self.w._tick()
        self.start_game(2)  # игру запустили снова — режим включается
        self.w._tick()
        self.assertEqual(self.log.count(("on", GAME)), 2)

    def test_manual_mode_is_not_touched(self):
        self.st["game"] = {"auto": None}
        self.start_game(1)
        for _ in range(5):
            self.w._tick()
        self.procs.clear()
        for _ in range(5):
            self.w._tick()
        self.assertEqual(self.log, [])

    def test_unreadable_path_matches_by_name(self):
        self.start_game(1, path=None)  # античит закрыл доступ к процессу
        self.w._tick()
        self.assertEqual(self.log, [("on", GAME)])

    def test_global_switch_off(self):
        self.w.set_cfg({"auto": False, "profiles": self.w._cfg["profiles"]})
        self.start_game(1)
        self.w._tick()
        self.assertEqual(self.log, [])

    def test_leftover_auto_mode_is_restored(self):
        """PCCleaner закрыли во время игры — при следующем запуске режим выключается."""
        self.st["game"] = {"auto": GAME}
        self.w.set_cfg({"auto": False, "profiles": []})
        for _ in range(3):
            self.w._tick()
        self.assertEqual(self.log, [("off",)])


if __name__ == "__main__":
    unittest.main()
