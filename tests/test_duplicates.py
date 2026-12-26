import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from duplicates import BLOCK_BYTES, DuplicateFinder, SAMPLE_BYTES
import scan_disk


class DuplicateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def add_file(self, finder, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        finder.add(str(path), path.stat())
        return path

    def test_multiple_copies_ranked_by_extra_space(self):
        finder = DuplicateFinder(min_size=1)
        for name in ("one/a", "two/renamed", "three/c"):
            self.add_file(finder, name, b"a" * 100)
        for name in ("one/b", "two/b"):
            self.add_file(finder, name, b"b" * 150)
        self.add_file(finder, "unique", b"u" * 200)
        result = finder.finish()
        self.assertEqual([group["wasted"] for group in result["groups"]], [200, 150])
        self.assertEqual(result["groups"][0]["copies"], 3)
        self.assertEqual(result["potential_savings"], 350)
        self.assertEqual(result["hashed_files"], 5)

    def test_matching_samples_do_not_prove_identical_content(self):
        finder = DuplicateFinder(min_size=1)
        content = b"a" * (8 * SAMPLE_BYTES)
        different = bytearray(content)
        different[2 * SAMPLE_BYTES] = ord("b")
        self.add_file(finder, "first", content)
        self.add_file(finder, "second", different)
        result = finder.finish()
        self.assertEqual(result["groups"], [])
        self.assertEqual(result["hashed_files"], 2)

    def test_hardlinks_are_not_extra_copies(self):
        finder = DuplicateFinder(min_size=1)
        original = self.add_file(finder, "original", b"hello")
        alias = self.root / "alias"
        os.link(original, alias)
        finder.add(str(alias), alias.stat())
        self.add_file(finder, "copy", b"hello")
        result = finder.finish()
        self.assertEqual(result["hardlinks_skipped"], 1)
        self.assertEqual(result["groups"][0]["copies"], 2)
        self.assertEqual(result["potential_savings"], 5)

    def test_unique_sizes_empty_and_small_files_are_not_read(self):
        finder = DuplicateFinder(min_size=10)
        for name, content in (("empty", b""), ("small", b"a"), ("unique", b"x" * 20)):
            self.add_file(finder, name, content)
        with patch("builtins.open", side_effect=AssertionError("Unexpected read")):
            result = finder.finish()
        self.assertEqual(result["groups"], [])
        self.assertEqual(result["bytes_read"], 0)

    def test_changed_and_unreadable_files_are_skipped(self):
        finder = DuplicateFinder(min_size=1)
        changed = self.add_file(finder, "changed", b"hello")
        self.add_file(finder, "unchanged", b"hello")
        changed.write_bytes(b"now different")
        with patch("builtins.open", side_effect=PermissionError("Denied")):
            result = finder.finish()
        self.assertEqual(result["groups"], [])
        self.assertEqual(result["skipped_files"], 2)

    def test_sample_mismatches_avoid_full_hashes(self):
        finder = DuplicateFinder(min_size=1)
        self.add_file(finder, "first", b"a" * 1000)
        self.add_file(finder, "second", b"b" * 1000)
        result = finder.finish()
        self.assertEqual(result["hashed_files"], 0)
        self.assertEqual(result["groups"], [])

    def test_file_changed_while_hashing_is_not_reported(self):
        finder = DuplicateFinder(min_size=1)
        self.add_file(finder, "first", b"a" * 1000)
        self.add_file(finder, "second", b"a" * 1000)
        original_read = finder._read
        changed = False

        def read_and_change(handle, count):
            nonlocal changed
            chunk = original_read(handle, count)
            if count == BLOCK_BYTES and not changed:
                changed = True
                Path(handle.name).write_bytes(b"now a different size")
            return chunk

        with patch.object(finder, "_read", side_effect=read_and_change):
            result = finder.finish()
        self.assertEqual(result["groups"], [])
        self.assertGreater(result["skipped_files"], 0)

    def test_zero_directory_entry_identity_is_refreshed(self):
        from types import SimpleNamespace

        finder = DuplicateFinder(min_size=1)
        original = self.root / "original"
        original.write_bytes(b"hello")
        cached = SimpleNamespace(st_size=5, st_mode=0o100644, st_file_attributes=0, st_ino=0)
        finder.add(str(original), cached)
        self.add_file(finder, "copy", b"hello")
        self.assertEqual(finder.finish()["groups"][0]["copies"], 2)

    def test_cloud_placeholders_and_reparse_files_are_not_candidates(self):
        from types import SimpleNamespace

        finder = DuplicateFinder(min_size=1)
        for attributes in (0x400, 0x1000, 0x40000, 0x400000):
            info = SimpleNamespace(st_size=100, st_mode=0o100644, st_file_attributes=attributes)
            finder.add("not-opened", info)
        self.assertEqual(dict(finder.by_size), {})

    def run_report(self, *options):
        scan_root = self.root / "input"
        scan_root.mkdir()
        for folder in ("one", "two"):
            (scan_root / folder).mkdir()
            (scan_root / folder / "same-file").write_bytes(b"same content")
        real_scan = scan_disk.scan
        usage = shutil.disk_usage(self.root)

        def scan_fixture(path, name, finder, insights=None):
            actual_path = str(scan_root) if path.startswith("\\\\?\\") else path
            return real_scan(actual_path, name, finder, insights)

        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(sys, "argv", ["scan_disk.py", "C:", "--out", str(self.root),
                                                           "--no-open", *options]))
            stack.enter_context(patch.object(scan_disk, "scan", side_effect=scan_fixture))
            stack.enter_context(patch.object(scan_disk.shutil, "disk_usage", return_value=usage))
            stack.enter_context(patch.dict(scan_disk.stats, {key: 0 for key in scan_disk.stats}))
            stack.enter_context(patch.object(scan_disk, "exts", {}))
            stack.enter_context(patch.object(scan_disk, "biggest", []))
            stack.enter_context(patch.object(scan_disk, "denied", []))
            browser = stack.enter_context(patch.object(scan_disk.webbrowser, "open"))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            self.assertEqual(scan_disk.main(), 0)
            browser.assert_not_called()
        page = (self.root / "disk-map-C.html").read_text(encoding="utf-8")
        return json.loads(page.split("<script>window.DISK_DATA = ", 1)[1].split(";</script>", 1)[0])

    def test_scanner_writes_duplicate_report_without_opening_browser(self):
        data = self.run_report("--duplicates", "--dupe-min-mb", "0")
        self.assertEqual(data["duplicates"]["groups"][0]["copies"], 2)
        self.assertEqual(data["stats"]["files"], 2)
        self.assertEqual(data["tree"]["f"], 2)
        self.assertFalse(data["insights"]["inspected"])
        self.assertEqual(sum(map(sum, data["insights"]["age"]["files"])), 2)

    def test_default_scan_never_hashes_contents(self):
        with patch.object(DuplicateFinder, "_digest", side_effect=AssertionError("Unexpected hashing")), \
                patch("builtins.open", wraps=open) as opened:
            data = self.run_report()
        self.assertIsNone(data["duplicates"])
        names = {Path(call.args[0]).name for call in opened.call_args_list}
        self.assertEqual(names, {"disk-usage.html", "disk-map-C.html"})

    def test_invalid_cutoffs_are_rejected(self):
        for value in ("-1", "nan", "inf", "1e308", "no"):
            with self.subTest(value=value), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    scan_disk.parse_args(["--dupe-min-mb", value])


if __name__ == "__main__":
    unittest.main()