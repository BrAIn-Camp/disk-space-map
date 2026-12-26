import contextlib
import io
import os
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import insights
import scan_disk
from insights import Insights

YEAR = 365 * 86400


class InsightTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.now = time.time()

    def write(self, name, content=b"x" * 100, age_years=0):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        if age_years:
            stamp = self.now - age_years * YEAR
            os.utime(path, (stamp, stamp))
        return path

    def scan(self, inspect=False):
        collector = Insights(now=self.now)
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(scan_disk, "KEEP", 1))
            stack.enter_context(patch.object(insights, "LARGE_LOG", 1))
            stack.enter_context(patch.dict(scan_disk.stats, {key: 0 for key in scan_disk.stats}))
            stack.enter_context(patch.object(scan_disk, "exts", {}))
            stack.enter_context(patch.object(scan_disk, "biggest", []))
            stack.enter_context(patch.object(scan_disk, "denied", []))
            scan_disk.scan(str(self.root), "root", None, collector)
        return collector.finish(inspect)

    def category(self, result, name):
        return next(entry for entry in result["categories"] if entry["id"] == name)

    def test_project_outputs_and_caches_are_found_once(self):
        self.write("web/package.json")
        self.write("web/node_modules/a/index.js", b"a" * 300)
        self.write("web/node_modules/a/node_modules/b/index.js", b"b" * 200)
        self.write("game/Assets/scene.unity")
        self.write("game/ProjectSettings/settings.asset")
        self.write("game/Library/cache.bin", b"c" * 400)
        self.write("app/app.csproj")
        self.write("app/bin/app.dll", b"d" * 50)
        self.write("notes/bin/keep.txt")
        self.write("user/AppData/Local/Temp/t.tmp", b"t" * 70)
        self.write("user/Downloads/setup.exe", b"s" * 80)
        self.write("user/Downloads/photo.jpg")
        self.write("logs/app.log", b"l" * 90)
        result = self.scan()
        build = self.category(result, "build")
        self.assertEqual(build["bytes"], 300 + 200 + 400 + 50)
        self.assertEqual(build["count"], 3)
        self.assertNotIn("notes", " ".join(item[0] for item in build["items"]))
        self.assertEqual(self.category(result, "temp")["bytes"], 70)
        self.assertEqual(self.category(result, "installers")["items"][0][0], str(self.root / "user/Downloads/setup.exe"))
        self.assertEqual(self.category(result, "logs")["bytes"], 90)

    def make_zip(self, name, entries):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as archive:
            for entry, data in entries.items():
                archive.writestr(entry, data)
        return path

    def test_extracted_archives_are_verified_only_when_inspecting(self):
        big = os.urandom(insights.MiB)
        self.make_zip("stuff/photos.zip", {"a.bin": big, "b/c.txt": b"cc", "../evil.txt": b"e"})
        self.write("stuff/photos/a.bin", big)
        self.write("stuff/photos/b/c.txt", b"different size")
        self.make_zip("stuff/docs (1).zip", {"docs/x.bin": big})
        self.write("stuff/docs/x.bin", big)
        self.make_zip("stuff/lonely.zip", {"y.bin": big})

        with patch("zipfile.ZipFile", side_effect=AssertionError("Unexpected zip read")), \
                patch("builtins.open", side_effect=AssertionError("Unexpected read")):
            result = self.scan()
        pairs = {Path(pair["archive"]).name: pair for pair in result["archives"]["pairs"]}
        self.assertEqual(set(pairs), {"photos.zip", "docs (1).zip"})
        self.assertNotIn("checked", pairs["photos.zip"])

        pairs = {Path(pair["archive"]).name: pair for pair in self.scan(inspect=True)["archives"]["pairs"]}
        self.assertEqual((pairs["photos.zip"]["matched"], pairs["photos.zip"]["entries"]), (1, 2))
        self.assertEqual((pairs["docs (1).zip"]["matched"], pairs["docs (1).zip"]["entries"]), (1, 1))

    def test_side_by_side_versions_use_numeric_order_and_skip_dates(self):
        self.write("sdk/tool-1.9.0/bin.dll", b"a" * 100)
        self.write("sdk/tool-1.10.0/bin.dll", b"b" * 300)
        self.write("sdk/tool-1.2.0/bin.dll", b"c" * 50)
        self.write("photos/trip 2023.01.05/a.jpg")
        self.write("photos/trip 2023.02.05/b.jpg")
        result = self.scan()
        groups = result["versions"]["groups"]
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["newest"], "tool-1.10.0")
        self.assertEqual(groups[0]["older_bytes"], 150)

    def test_age_and_kind_buckets(self):
        self.write("media/old.mp4", b"v" * 500, age_years=6)
        self.write("media/new.mp4", b"v" * 200)
        age = self.scan()["age"]
        videos = age["kinds"].index("Videos")
        self.assertEqual(age["bytes"][videos][0], 200)
        self.assertEqual(age["bytes"][videos][-1], 500)
        self.assertEqual(age["top"][videos][-1][0][1], 500)

    def test_compression_is_sampled_only_when_inspecting(self):
        self.write("data/records.csv", b"name,value\n" * 20000)
        self.write("data/movie.mp4", os.urandom(1000))
        result = self.scan()["compression"]
        self.assertEqual(result["types"][0][:3], [".csv", 220000, 1])
        self.assertIsNone(result["types"][0][3])
        self.assertIsNone(result["estimate"])
        self.assertEqual(result["already_bytes"], 1000)
        sampled = self.scan(inspect=True)["compression"]
        self.assertLess(sampled["types"][0][3], 0.1)
        self.assertGreater(sampled["estimate"], 200000)

    def test_inspect_flag_is_parsed(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertTrue(scan_disk.parse_args(["--inspect"]).inspect)
            self.assertFalse(scan_disk.parse_args([]).inspect)


if __name__ == "__main__":
    unittest.main()
