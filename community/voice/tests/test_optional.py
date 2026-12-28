"""Synthetic device listings and logs only. No hardware or real settings needed."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import pengvin_report as game
import rgb_control as rgb


class OptionalTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name).resolve()
        self.settings = self.folder / "settings.json"
        for obj, attr, value in ((game, "SETTINGS", self.settings), (rgb, "SETTINGS", self.settings),
                                 (rgb.shutil, "which", None), (rgb.subprocess, "run", None)):
            stub = patch.object(obj, attr, value) if value else patch.object(obj, attr)
            stub.start()
            self.addCleanup(stub.stop)
        rgb.shutil.which.return_value = "fake-cli"

    def configure(self, devices=None, pattern="sample-*.log"):
        self.settings.write_text(json.dumps({
            "rgb": {"enabled": True, "devices": devices or ["Sample Lights"]},
            "game_diagnostics": {"enabled": True, "aliases": ["my game", "test game"],
                                 "log_pattern": str(self.folder / pattern)},
        }))

    def test_disabled(self):
        for data in ("", "{}", "[]", "invalid", '{"rgb":{"enabled":"true"}}'):
            self.settings.write_text(data)
            self.assertIsNone(rgb.answer("set RGB blue"))
            self.assertFalse(game.matches("my game froze"))
            self.assertIn("off", game.report()[0])
        rgb.shutil.which.assert_not_called()
        rgb.subprocess.run.assert_not_called()

    def test_explicit_target(self):
        rgb.subprocess.run.side_effect = [
            subprocess.CompletedProcess([], 0, "0: Sample Lights\n1: Other Lights"),
            subprocess.CompletedProcess([], 0, "ok"),
        ]
        self.configure()
        self.assertIn("blue", rgb.answer("Hey computer, change my R G B to blue."))
        self.assertEqual(rgb.subprocess.run.call_args.args[0], [
            "fake-cli", "--noautoconnect", "--device", "Sample Lights",
            "--mode", "Static", "--color", "0000FF",
        ])

    def test_unsafe_or_ambiguous(self):
        self.configure()
        for phrase in ("set RGB to blue and reboot", "how do I set rgb to red?", "turn my PC off"):
            self.assertIsNone(rgb.answer(phrase))
        for value in ("--profile", "0", "all", "hidden\ncmd"):
            self.configure([value])
            self.assertIsNone(rgb.answer("set rgb red"))
        rgb.subprocess.run.assert_not_called()
        self.configure()
        rgb.subprocess.run.return_value = subprocess.CompletedProcess(
            [], 0, "0: Sample Lights\n1: Sample Lights Extra")
        self.assertIn("left them alone", rgb.answer("set rgb red"))
        rgb.subprocess.run.assert_called_once()

    def test_report(self):
        self.configure()
        self.assertTrue(game.matches("Hey computer, my game froze."))
        self.assertTrue(game.matches("Why did test game crash?"))
        self.assertFalse(game.matches("my other game crashed"))
        self.assertFalse(game.matches("launch my game"))
        old = self.folder / "sample-old.log"
        old.write_text("Out of memory")
        os.utime(old, (1, 1))
        self.assertIn("recent", game.report()[0])
        log = self.folder / "sample-new.log"
        log.write_text("segfault" + "x" * game.LIMIT + " secret_data DEVICE_LOST")
        summary = " ".join(game.report())
        self.assertIn("graphics device", summary)
        for private in ("secret_data", str(log), "memory access", "allocation"):
            self.assertNotIn(private, summary)

    def test_no_special_files_or_recursion(self):
        self.configure()
        (self.folder / "other.txt").write_text("fatal error")
        (self.folder / "sample-link.log").symlink_to(self.folder / "other.txt")
        os.mkfifo(self.folder / "sample-pipe.log")
        self.assertIn("couldn't read", game.report()[0])
        self.configure(pattern="**/*.log")
        self.assertFalse(game.matches("my game crashed"))
