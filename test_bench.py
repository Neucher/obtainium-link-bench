#!/usr/bin/env python3
import contextlib
import io
import json
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent
REPO = "https://github.com/example/demo"


def cli(*args, releases=None):
    def response(url, timeout):
        base = "https://api.github.com/repos/example/demo"
        if url == base:
            data = {"private": False, "full_name": "example/demo"}
        elif url == base + "/releases?per_page=100":
            data = releases
        else:
            raise AssertionError(url)
        return io.BytesIO(json.dumps(data).encode())

    out, err = io.StringIO(), io.StringIO()
    with patch.object(sys, "argv", ["bench", *args]), patch("urllib.request.urlopen", response), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            runpy.run_path(str(ROOT / "bench.py"), run_name="__main__")
            code = 0
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue().strip(), err.getvalue()


class BenchTest(unittest.TestCase):
    def setUp(self):
        self.releases = json.loads((ROOT / "fixture-releases.json").read_text())

    def github(self, *args):
        return cli("github", REPO, *args, releases=self.releases)

    def test_release_and_uri(self):
        code, uri, warnings = self.github("--package", "org.example.app")
        self.assertEqual(code, 0, warnings)
        self.assertTrue(uri.startswith("obtainium://app/%7B"))
        entry = json.loads(unquote(uri.split("/", 3)[3]))
        self.assertEqual(entry["id"], "org.example.app")
        settings = json.loads(entry["additionalSettings"])
        self.assertEqual(settings, {"includePrereleases": False, "apkFilterRegEx": r"^demo-arm64-v8a\.apk$"})
        self.assertIn('"tag":"v1"', warnings)

    def test_preview_and_no_identity(self):
        code, out, err = self.github("--prereleases")
        self.assertEqual((code, out), (0, ""))
        self.assertIn("demo-preview.apk", err)

    def test_ambiguous_and_choice(self):
        asset = self.releases[-1]["assets"][0]
        for key in ("name", "browser_download_url"):
            asset[key] = asset[key].replace("universal", "debug-arm64")
        self.assertEqual(self.github()[:2], (1, ""))
        self.assertEqual(self.github("--asset", asset["name"])[0], 0)
        self.assertEqual(self.github("--asset", "missing.apk")[:2], (1, ""))

    def test_conflicting_provenance(self):
        self.releases[-1]["assets"][0]["browser_download_url"] = REPO
        self.assertEqual(self.github("--package", "org.example.app")[:2], (1, ""))

    def test_export_projection_and_roundtrip(self):
        path = ROOT / "fixture-export.json"
        before = path.read_bytes()
        code, out, err = cli("validate", str(path), "--format", "json")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), json.loads(before)["apps"][0])
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(cli("validate", str(path), "--package", "org.example.other")[:2], (1, ""))

    def test_bad_entries(self):
        entry = json.loads((ROOT / "fixture-export.json").read_text())["apps"][0]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "data.json"
            for invalid in ([entry, entry], {"schemaVersion": 3, "apps": [entry]},
                            entry | {"additionalSettings": {}}, entry | {"overrideSource": "HTML"},
                            entry | {"additionalSettings": '{"customAppId":"org.example.other"}'},
                            entry | {"url": "https://nightly.link/example/demo"}):
                with self.subTest(invalid=invalid):
                    path.write_text(json.dumps(invalid))
                    self.assertEqual(cli("validate", str(path))[:2], (1, ""))


if __name__ == "__main__":
    unittest.main()
