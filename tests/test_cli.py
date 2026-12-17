import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
import warnings
import zipfile


class ReleaseCheck(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.archive = self.root / "release.zip"
        self.manifest = self.root / "required.txt"

    def archive_with(self, pairs):
        with zipfile.ZipFile(self.archive, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, data in pairs:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", UserWarning)
                    archive.writestr(name, data)

    def check(self, required, *flags):
        self.manifest.write_text(required, encoding="utf-8")
        return subprocess.run(
            [sys.executable, "-m", "archive_build_check", str(self.archive),
             "--manifest", str(self.manifest), *flags], capture_output=True, text=True
        )

    def result(self, required, expected, *flags):
        run = self.check(required, "--json", *flags)
        self.assertEqual(run.returncode, expected, run.stdout + run.stderr)
        self.assertEqual(run.stderr, "")
        return json.loads(run.stdout)

    def test_clean_zip(self):
        self.archive_with([("src/واجهة.py", b""), ("assets/logo.png", b"x" * 1024)])
        self.assertEqual(self.result("# comment\n\nsrc/واجهة.py\nassets/logo.png\n", 0)["checked"], 2)

    def test_missing_directory_is_not_a_file(self):
        self.archive_with([("assets/", b"")])
        self.assertEqual(self.result("assets", 1)["issues"][0]["code"], "missing")

    def test_case_mismatch(self):
        self.archive_with([("Assets/Logo.png", b"png")])
        result = self.result("assets/logo.png", 1)
        self.assertEqual(result["issues"], [
            {"path": "assets/logo.png", "code": "case-mismatch", "found": ["Assets/Logo.png"]}
        ])

    def test_pointer_and_document_are_distinguished(self):
        pointer = b"version https://git-lfs.github.com/spec/v1\noid sha256:" + b"a" * 64 + b"\nsize 92130\n"
        self.archive_with([("logo.png", pointer), ("manual.md", pointer + b"Explanation.\n")])
        self.assertEqual(self.result("logo.png\nmanual.md", 1)["issues"],
                         [{"path": "logo.png", "code": "git-lfs-pointer"}])

    def test_explicit_wrapper(self):
        self.archive_with([("app-1/src/main.py", b""), ("unrelated.md", b"")])
        self.assertTrue(self.result("src/main.py", 0, "--root", "app-1")["ok"])

    def test_auto_wrapper(self):
        self.archive_with([("app-1/src/main.py", b""), ("app-1/README", b"")])
        self.assertEqual(self.result("src/main.py", 0, "--root", "auto")["root"], "app-1")

    def test_auto_wrapper_refuses_multiple_roots(self):
        self.archive_with([("app-1/src/main.py", b""), ("docs/readme", b"")])
        self.assertIn("single top-level folder", self.result("src/main.py", 2, "--root", "auto")["error"])

    def test_duplicate_entries(self):
        self.archive_with([("same", b"a"), ("same", b"b")])
        self.assertEqual(self.result("same", 1)["issues"][0]["code"], "duplicate-entry")

    def test_case_collision(self):
        self.archive_with([("readme", b"a"), ("README", b"b")])
        self.assertEqual(self.result("README", 1)["issues"][0]["code"], "case-collision")

    def test_symlink_entry_is_not_a_required_file(self):
        info = zipfile.ZipInfo("needed")
        info.create_system = 3
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        with zipfile.ZipFile(self.archive, "w") as archive:
            archive.writestr(info, "target")
        self.assertEqual(self.result("needed", 1)["issues"][0]["code"], "not-a-file")

    def test_invalid_manifest(self):
        self.archive_with([("ok", b"")])
        self.assertIn("line 2", self.result("ok\n../outside", 2)["error"])

    def test_empty_manifest_is_input_error(self):
        self.archive_with([("ok", b"")])
        self.assertIn("no required paths", self.result("# empty\n", 2)["error"])

    def test_bad_zip(self):
        self.archive.write_bytes(b"not a zip")
        self.assertIn("not a zip file", self.result("ok", 2)["error"])

    def test_unsafe_entry_is_ignored_and_never_written(self):
        self.archive_with([("../does-not-exist", b"x"), ("ok", b"")])
        self.assertTrue(self.result("ok", 0)["ok"])
        self.assertFalse((self.root.parent / "does-not-exist").exists())

    def test_text_summary(self):
        self.archive_with([("ok", b"")])
        result = self.check("ok")
        self.assertEqual(result.returncode, 0)
        self.assertIn("PASS: 1 required file", result.stdout)
