"""Offline voice training tests. No models, services, devices, or transcripts."""
import importlib.util
import hashlib
import io
import json
from pathlib import Path
import stat
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import train
import speaker_match as match
import training_result

spec = importlib.util.spec_from_file_location("prepare_speaker", ROOT / "scripts/prepare-speaker.py")
prepare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare)


class TrainingTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.profile = self.root / "profile.json"
        for name, value in [("ROOT", self.root), ("FILE", self.profile)]:
            override = patch.object(match, name, value)
            override.start()
            self.addCleanup(override.stop)
        self.pcm = np.full(32000, 800, dtype="<i2").tobytes()
        self.vector = np.eye(256, dtype=np.float32)[0]

    def exercise(self, count, action="save", vectors=None):
        events = []
        engine = Mock()
        engine.transcribe.side_effect = AssertionError("Transcription is forbidden during training")

        def fake_capture(stop):
            train.emit("speak")
            return self.pcm

        commands = iter(["record"] * count + [action])
        with (patch.dict(sys.modules, engine=engine),
              patch.object(train, "capture", side_effect=fake_capture),
              patch.object(train, "emit", side_effect=lambda event, **data: events.append((event, data))),
              patch.object(match, "embedding", return_value=self.vector, side_effect=vectors)):
            train.run(commands.__next__, threading.Event())
        engine.transcribe.assert_not_called()
        return events

    def test_missing_data(self):
        self.assertFalse(match.available())
        self.assertIn("No profile", training_result.result())
        with patch.object(train, "emit") as notification, patch.object(train, "capture") as mic:
            train.main()
            self.assertEqual(notification.call_args.args[0], "error")
            mic.assert_not_called()
        self.assertFalse(self.profile.exists())

    def test_resume_and_scoring(self):
        self.exercise(2, "cancel")
        self.assertFalse(self.profile.exists())
        first = self.exercise(3)
        self.assertEqual(first[0][1]["index"], 1)
        self.assertEqual(first[-1][0], "saved")
        self.assertTrue(first[-2][1]["canSave"])
        self.assertEqual(stat.S_IMODE(self.profile.stat().st_mode), 0o600)
        self.assertEqual(self.exercise(17)[0][1]["index"], 4)
        before = match.read(details=True)[-1]
        self.assertEqual(before["examples"], 17)
        self.assertEqual(set(before["practice"]), set(train.KINDS))
        self.assertEqual(self.exercise(4)[0][1]["index"], 21)
        self.assertIn("Trained 4/4", training_result.result())
        wrong = np.eye(256, dtype=np.float32)[1]
        events = self.exercise(6, vectors=[wrong] + [self.vector] * 5)
        self.assertEqual(events[0][1]["index"], 25)
        self.assertEqual(events[-2][0], "ready")
        final = match.read(details=True)[-1]
        for key in ("practice", "examples", "original", "recent", "updates"):
            self.assertEqual(final[key], before[key])
        summary = training_result.result()
        for value in ("30 of 30", "Original 9/10", "Trained 9/10", "Numbers 3/3"):
            self.assertIn(value, summary)
        for text in ("saves and starts", "original", "recent", train.LINES[0][1]):
            self.assertNotIn(text, summary)
        snapshot = self.profile.read_bytes()
        self.assertEqual(self.exercise(1, "cancel")[0][1]["index"], 4)
        self.assertEqual(snapshot, self.profile.read_bytes())

    def test_validation_and_retries(self):
        with self.assertRaises(train.Retry):
            train.analyze(bytes(64000), "base")
        with self.assertRaises(train.Retry):
            train.analyze(np.full(32000, 32767, dtype="<i2").tobytes(), "general")
        self.exercise(3)
        old = self.profile.read_bytes()
        events = self.exercise(1, "cancel", vectors=[np.eye(256)[1]])
        self.assertEqual(events[-1][1]["index"], 4)
        self.assertEqual(old, self.profile.read_bytes())
        for key, value in (("index", -1), ("peak", 33), ("counts", {"short": 3}), ("scores", {})):
            data = json.loads(old)
            data["rounds"][key] = value
            self.profile.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                match.read()
            self.assertIn("Cannot read", training_result.result())
        self.profile.write_bytes(old)
        self.profile.chmod(0o644)
        with self.assertRaises(ValueError):
            match.read()
        match.forget()
        self.assertFalse(match.enabled())

    def test_confirmation_and_wake(self):
        self.exercise(20)
        model = match.read(details=True)[-1]
        x = match.unit(.4 * self.vector + .92 * np.eye(256)[1])
        with patch.object(match, "embedding", return_value=self.vector) as extractor:
            self.assertFalse(match.gate(x, 16000, model, True, self.pcm))
            extractor.assert_not_called()
            self.assertTrue(match.gate(x, 16000, model, False, self.pcm, match.samples(self.pcm)[:16000]))
            self.assertEqual(extractor.call_count, 2)

    def test_download_integrity(self):
        with (patch.object(prepare, "urlopen", return_value=io.BytesIO(b"wrong")),
              patch.object(prepare.subprocess, "run") as install):
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                prepare.prepare(self.root)
            install.assert_not_called()
            self.assertFalse((self.root / "identity/wespeaker.onnx").exists())

    def test_staged_runtime_install(self):
        payload = b"synthetic model for checksum checks only"
        root = self.root / "identity"
        root.mkdir(mode=0o700)
        profile = root / "profile.json"
        profile.write_text("placeholder")
        (root / "lib").mkdir()
        (root / "lib/previous").touch()
        fail = True

        def fake_run(args, check):
            self.assertTrue(check)
            if "--target" in args:
                self.assertIn("--require-hashes", args)
                requirements = Path(args[-1]).read_text()
                for name, hashes in prepare.PINS.items():
                    self.assertIn(name + "==2.0.4", requirements)
                    for digest in hashes:
                        self.assertIn("--hash=sha256:" + digest, requirements)
                stage = Path(args[args.index("--target") + 1])
                stage.mkdir()
                (stage / "new").touch()
            elif fail:
                raise OSError("simulated CPU runtime error")

        with (patch.object(prepare, "SHA256", hashlib.sha256(payload).hexdigest()),
              patch.object(prepare, "urlopen", return_value=io.BytesIO(payload)) as download,
              patch.object(prepare.subprocess, "run", side_effect=fake_run),
              patch("builtins.print")):
            with self.assertRaises(OSError):
                prepare.prepare(self.root)
            self.assertTrue((root / "lib/previous").exists())
            fail = False
            prepare.prepare(self.root)
            download.assert_called_once()
            self.assertTrue((root / "lib/new").exists())
            self.assertEqual(profile.read_text(), "placeholder")
