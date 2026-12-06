"""Автозагрузка: признак StartupApproved, разбор ярлыков, переключение (реестр подменён)."""

import struct
import unittest
from unittest import mock

from pcc.system import startup


def make_lnk(target, args="", unicode_info=False):
    """Минимальный ярлык по спецификации MS-SHLLINK: LinkInfo с локальным путём + параметры."""
    flags = 0x02 | 0x80 | (0x20 if args else 0)  # HasLinkInfo, IsUnicode, HasArguments
    header = struct.pack("<I16sI", 0x4C, b"\x00" * 16, flags).ljust(0x4C, b"\x00")
    volume = struct.pack("<IIII", 0x10, 3, 0, 0x10)
    if unicode_info:
        hdr = 0x24
        base_a, suf_a = b"\x00", b"\x00"
        base_u = target.encode("utf-16-le") + b"\x00\x00"
        suf_u = b"\x00\x00"
        off_vol = hdr
        off_base_a = off_vol + len(volume)
        off_suf_a = off_base_a + len(base_a)
        off_base_u = off_suf_a + len(suf_a)
        off_suf_u = off_base_u + len(base_u)
        body = volume + base_a + suf_a + base_u + suf_u
        size = hdr + len(body)
        info = struct.pack("<9I", size, hdr, 1, off_vol, off_base_a, 0, off_suf_a, off_base_u,
                           off_suf_u) + body
    else:
        hdr = 0x1C
        base = target.encode("ascii") + b"\x00"
        off_vol = hdr
        off_base = off_vol + len(volume)
        off_suf = off_base + len(base)
        body = volume + base + b"\x00"
        size = hdr + len(body)
        info = struct.pack("<7I", size, hdr, 1, off_vol, off_base, 0, off_suf) + body
    data = header + info
    if args:
        data += struct.pack("<H", len(args)) + args.encode("utf-16-le")
    return data


class ApprovedTest(unittest.TestCase):
    def test_enabled_flags(self):
        self.assertTrue(startup.approved_enabled(None))          # нет значения — включено
        self.assertTrue(startup.approved_enabled(bytes.fromhex("020000000000000000000000")))
        self.assertTrue(startup.approved_enabled(bytes.fromhex("060000000000000000000000")))
        self.assertFalse(startup.approved_enabled(bytes.fromhex("03000000AB53546ACD60DC01")))
        self.assertFalse(startup.approved_enabled(bytes.fromhex("07000000DB42082732290DD1")))

    def test_values_like_task_manager(self):
        on = startup.approved_value(True)
        self.assertEqual(on, b"\x02" + b"\x00" * 11)
        off = startup.approved_value(False, now=1_800_000_000)
        self.assertEqual(len(off), 12)
        self.assertEqual(off[:4], b"\x03\x00\x00\x00")
        ft = struct.unpack("<Q", off[4:])[0]  # FILETIME: 100 нс с 1601 года
        self.assertEqual(ft // 10_000_000 - 11644473600, 1_800_000_000)
        self.assertFalse(startup.approved_enabled(off))
        self.assertTrue(startup.approved_enabled(on))


class LnkTest(unittest.TestCase):
    def test_ansi_path_and_arguments(self):
        data = make_lnk(r"C:\Program Files\Discord\Update.exe", "--processStart Discord.exe")
        self.assertEqual(startup.parse_lnk(data),
                         (r"C:\Program Files\Discord\Update.exe", "--processStart Discord.exe"))

    def test_unicode_path(self):
        target = r"C:\Игры\Лаунчер\launcher.exe"
        self.assertEqual(startup.parse_lnk(make_lnk(target, unicode_info=True)), (target, ""))

    def test_garbage_is_ignored(self):
        self.assertEqual(startup.parse_lnk(b"not a shortcut"), ("", ""))
        self.assertEqual(startup.parse_lnk(make_lnk(r"C:\a.exe")[:0x50]), ("", ""))


class ToggleTest(unittest.TestCase):
    def test_registry_entry_goes_to_startup_approved(self):
        item = {"name": "Steam", "store": None, "approved": ("HKCU", "Run", "Steam"),
                "enabled": True}
        with mock.patch.object(startup, "_write_approved") as w:
            self.assertTrue(startup.set_startup_enabled(item, False))
        w.assert_called_once_with("HKCU", "Run", "Steam", False)
        self.assertFalse(item["enabled"])

    def test_admin_required_is_reported(self):
        item = {"name": "Realtek", "store": None, "approved": ("HKLM", "Run", "RtkAudUService"),
                "enabled": True}
        with mock.patch.object(startup, "_write_approved", side_effect=PermissionError):
            self.assertFalse(startup.set_startup_enabled(item, False))
        self.assertTrue(item["enabled"])  # состояние не изменилось

    def test_policy_store_task_is_not_touched(self):
        item = {"name": "X", "store": ("Pkg_123", "Task"), "policy": True, "enabled": True}
        self.assertFalse(startup.set_startup_enabled(item, False))


class SelfAutostartTest(unittest.TestCase):
    def test_command_starts_minimized(self):
        cmd = startup.self_command()
        self.assertTrue(cmd.endswith("--minimized"))
        self.assertIn("cleaner.py", cmd)  # из исходников: pythonw + cleaner.py

    def test_frozen_command_uses_exe(self):
        with mock.patch.object(startup, "FROZEN", True), \
                mock.patch.object(startup.sys, "executable", r"C:\Apps\PCCleaner\PCCleaner.exe"):
            self.assertEqual(startup.self_command(),
                             r'"C:\Apps\PCCleaner\PCCleaner.exe" --minimized')


if __name__ == "__main__":
    unittest.main()
