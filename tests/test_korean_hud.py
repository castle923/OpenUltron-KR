import os
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from ultron import korean_hud
from ultron.korean_hud import Hud, voice


class CompanionTests(unittest.TestCase):
    def test_optional(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(korean_hud.sys, "executable", str(Path(folder) / "a.exe")):
                self.assertIsNone(korean_hud.companion(None))  # no dashboard beside it
                Path(folder, "Ultron-Dashboard.exe").write_bytes(b"")
                self.assertIsNone(korean_hud.companion(None))  # one that cannot start
        korean_hud.dismiss(None)


class HudTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = Hud(self.root)
        self.addCleanup(self.app.close)

    def wait(self):
        deadline = time.monotonic() + 30
        while self.app.busy and time.monotonic() < deadline:
            self.root.update()
            time.sleep(0.01)
        self.assertFalse(self.app.busy)
        self.assertEqual(self.app.mic["state"], "normal")

    @patch("ultron.korean_hud.reply", return_value=("안녕하세요", False))
    @patch.object(voice, "speak")
    def test_dashboard(self, speak, reply):
        self.app.read.set(False)
        seen = []
        self.app.mirror = lambda role, text: seen.append((role, text))
        def until(done):
            deadline = time.monotonic() + 30
            while not done() and time.monotonic() < deadline:
                self.root.update()
                time.sleep(0.01)

        self.app.remote.put("안녕")  # typed on the dashboard
        until(lambda: len(seen) == 2)
        self.assertEqual(seen, [("나", "안녕"), ("울트론", "안녕하세요")])
        self.wait()
        self.app.remote.put("/close")  # the dashboard was closed
        until(lambda: self.app.closed)
        self.assertTrue(self.app.closed)

    @patch("ultron.korean_hud.reply", return_value=("안녕하세요", False))
    @patch.object(voice, "speak")
    def test_keyboard(self, speak, reply):
        self.app.read.set(False)
        self.app.entry.insert(0, "안녕")
        self.app.send.invoke()
        self.wait()
        speak.assert_not_called()
        self.assertIn("안녕하세요", self.app.log.get("1.0", "end"))

    @patch.object(voice, "listen", side_effect=OSError())
    def test_mic_error(self, listen):
        self.app.mic.invoke()
        self.wait()
        self.assertIn("마이크", self.app.status.get())
        self.assertFalse(self.app.history)

    @patch.object(voice, "listen", return_value="")
    def test_silence(self, listen):
        self.app.mic.invoke()
        self.wait()
        self.assertIn("인식하지 못", self.app.status.get())
        self.assertFalse(self.app.history)

    @unittest.skipUnless(
        os.getenv("KR_AUDIO_TEST") == "1", "Windows Heami + Whisper + NVIDIA"
    )
    def test_synthetic_speech(self):
        self.enterContext(patch.object(self.app.profile, "verify", return_value=None))
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "question.wav"
            target = Path(directory) / "answer.wav"
            synth = voice.speak
            synth("울트론, 지금 지피유 메모리가 얼마나 남았어?", source)
            with (
                patch.object(
                    voice,
                    "listen",
                    side_effect=lambda *_, **kw: voice.transcribe(str(source)),
                ),
                patch.object(
                    voice,
                    "speak",
                    side_effect=lambda text, **kw: synth(text, target, **kw),
                ),
            ):
                self.app.mic.invoke()
                self.wait()
            print(self.app.history)
            self.assertIn("MiB", self.app.history[-1]["content"])
            self.assertGreater(target.stat().st_size, 1000)
