"""Движок очистки: защита системы, белый список, обход папок, удаление."""

import os
import shutil
import tempfile
import unittest

from pcc.engine import scan, whitelist
from pcc.engine.protect import is_protected_path
from pcc.engine.scan import category_files, clean_category, remove_file, scan_category, walk_files


def make_tree(root, files):
    """files: {относительный путь: размер} — создаёт файлы с содержимым нужного размера."""
    for rel, size in files.items():
        p = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(b"x" * size)


class ProtectTest(unittest.TestCase):
    def test_system_folders_are_protected(self):
        for p in (r"C:\Windows\System32\kernel32.dll", r"C:\Windows",
                  r"C:\Program Files\App\app.exe", r"C:\Program Files (x86)\Steam\steam.exe"):
            self.assertTrue(is_protected_path(p), p)

    def test_windows_temp_and_prefetch_are_allowed(self):
        self.assertFalse(is_protected_path(r"C:\Windows\Temp\setup.log"))
        self.assertFalse(is_protected_path(r"C:\Windows\Prefetch\APP.EXE-1234.pf"))

    def test_drive_root_and_boot_files(self):
        self.assertTrue(is_protected_path("C:\\", is_dir=True))
        self.assertTrue(is_protected_path(r"C:\pagefile.sys"))
        self.assertTrue(is_protected_path(r"C:\hiberfil.sys"))
        self.assertTrue(is_protected_path(r"C:\Boot\BCD"))
        self.assertTrue(is_protected_path(r"C:\System Volume Information\x"))

    def test_user_files_are_not_protected(self):
        self.assertFalse(is_protected_path(r"C:\Users\me\AppData\Local\Temp\a.tmp"))
        self.assertFalse(is_protected_path(r"D:\Games\cache", is_dir=True))


class TempTreeCase(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="pcc_test_")
        whitelist.set_whitelist([])

    def tearDown(self):
        whitelist.set_whitelist([])
        shutil.rmtree(self.root, ignore_errors=True)

    def path(self, rel):
        return os.path.join(self.root, *rel.split("/"))


class WalkAndScanTest(TempTreeCase):
    def test_walk_finds_all_files_with_sizes(self):
        make_tree(self.root, {"a.tmp": 10, "sub/b.log": 20, "sub/deep/c.dat": 30})
        found = {os.path.relpath(p, self.root).replace(os.sep, "/"): s
                 for p, s, _a in walk_files(self.root)}
        self.assertEqual(found, {"a.tmp": 10, "sub/b.log": 20, "sub/deep/c.dat": 30})

    def test_scan_category_totals_and_match(self):
        make_tree(self.root, {"thumbcache_1.db": 100, "iconcache_2.db": 50, "other.db": 7})
        cat = {"paths": [self.root],
               "match": lambda n: n.lower().startswith(("thumbcache", "iconcache"))}
        self.assertEqual(scan_category(cat), (150, 2))
        self.assertEqual(scan_category({"paths": [self.root]}), (157, 3))

    def test_missing_folder_is_skipped(self):
        self.assertEqual(scan_category({"paths": [self.path("nope")]}), (0, 0))

    def test_stop_interrupts_walk(self):
        make_tree(self.root, {f"d{i}/f.tmp": 1 for i in range(20)})
        self.assertEqual(list(walk_files(self.root, stop=lambda: True)), [])


class WhitelistTest(TempTreeCase):
    def test_file_and_folder_entries(self):
        make_tree(self.root, {"keep.txt": 1, "dir/inner.txt": 1, "other.txt": 1})
        whitelist.set_whitelist([self.path("keep.txt"), self.path("dir")])
        self.assertTrue(whitelist.is_whitelisted(self.path("keep.txt")))
        self.assertTrue(whitelist.is_whitelisted(self.path("dir/inner.txt")))
        self.assertFalse(whitelist.is_whitelisted(self.path("other.txt")))
        self.assertFalse(whitelist.is_whitelisted(self.path("dir_sibling.txt")))  # не префикс-строка

    def test_list_is_saved_in_settings(self):
        whitelist.set_whitelist([self.path("a"), self.path("a"), self.path("b")])
        self.assertEqual(whitelist.get_whitelist(), [self.path("a"), self.path("b")])

    def test_scanner_sees_whitelist_changed_after_import(self):
        """Регрессия разбиения на модули: сканер не должен держать устаревшую копию
        белого списка — иначе защищённые файлы попали бы в очистку."""
        make_tree(self.root, {"keep.txt": 5, "junk.tmp": 7})
        whitelist.set_whitelist([self.path("keep.txt")])  # после импорта scan
        names = {os.path.basename(p) for p, _s in category_files({"paths": [self.root]}, False)}
        self.assertEqual(names, {"junk.tmp"})
        self.assertFalse(remove_file(self.path("keep.txt")))
        self.assertTrue(os.path.exists(self.path("keep.txt")))

    def test_whitelisted_root_folder_is_not_walked(self):
        make_tree(self.root, {"a.tmp": 1})
        whitelist.set_whitelist([self.root])
        self.assertEqual(list(walk_files(self.root)), [])


class CleanTest(TempTreeCase):
    def test_clean_removes_files_and_empty_folders(self):
        make_tree(self.root, {"a.tmp": 10, "sub/b.tmp": 20, "sub/deep/c.tmp": 30})
        progress = []
        freed, removed, skipped = clean_category({"paths": [self.root]}, progress=progress.append)
        self.assertEqual((freed, removed, skipped), (60, 3, 0))
        self.assertEqual(os.listdir(self.root), [])  # пустые папки убраны, корень остался
        self.assertEqual(progress[-1], 1.0)

    def test_clean_keeps_whitelist(self):
        make_tree(self.root, {"keep/save.dat": 4, "keep/sub/x.dat": 4, "junk/a.tmp": 9})
        whitelist.set_whitelist([self.path("keep")])
        freed, removed, _skipped = clean_category({"paths": [self.root]})
        self.assertEqual((freed, removed), (9, 1))
        self.assertTrue(os.path.exists(self.path("keep/save.dat")))
        self.assertTrue(os.path.exists(self.path("keep/sub/x.dat")))
        self.assertFalse(os.path.exists(self.path("junk")))

    def test_clean_with_match_deletes_only_matching(self):
        make_tree(self.root, {"thumbcache_1.db": 3, "settings.ini": 3})
        cat = {"paths": [self.root], "match": lambda n: n.startswith("thumbcache")}
        self.assertEqual(clean_category(cat)[:2], (3, 1))
        self.assertTrue(os.path.exists(self.path("settings.ini")))

    def test_read_only_file_is_removed(self):
        make_tree(self.root, {"ro.tmp": 1})
        os.chmod(self.path("ro.tmp"), 0o444)
        self.assertTrue(remove_file(self.path("ro.tmp")))
        self.assertFalse(os.path.exists(self.path("ro.tmp")))

    def test_missing_file_counts_as_removed(self):
        self.assertTrue(remove_file(self.path("already_gone.tmp")))

    def test_parallel_clean_of_many_files(self):
        make_tree(self.root, {f"d{i % 7}/f{i}.tmp": 1 for i in range(1000)})
        self.assertEqual(clean_category({"paths": [self.root]})[:3], (1000, 1000, 0))


class WorkersTest(unittest.TestCase):
    def test_worker_count_is_reasonable(self):
        self.assertTrue(2 <= scan.WORKERS <= 8)


if __name__ == "__main__":
    unittest.main()
