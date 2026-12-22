"""Local speaker tests. A temporary profile is mandatory even on developer PCs."""

import os
import tempfile
import threading
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from ultron.korean_hud import Hud
from ultron.server import korean_pc as pc
from ultron.server import korean_speaker as sp
from ultron.server import korean_voice as voice


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.path = (
            Path(self.enterContext(tempfile.TemporaryDirectory())) / "speaker.dpapi"
        )
        self.profile = sp.Profile(self.path)
        self.unit = np.eye(256, dtype=np.float32)[0]

    def test_storage(self):
        self.assertFalse(self.path.exists())
        with self.assertRaises(sp.Rejected):
            self.profile.verify(None)
        self.profile.enroll([self.unit] * 3)
        self.assertNotIn(self.unit.tobytes(), self.path.read_bytes())
        restored = sp.Profile(self.path)
        self.assertTrue(restored.enabled)
        np.testing.assert_allclose(restored.vector, self.unit)
        restored.toggle()
        with self.assertRaises(sp.Rejected):
            sp.Profile(self.path).verify(None)
        restored.delete()
        self.assertFalse(self.path.exists())
        self.assertIsNone(sp.Profile(self.path).vector)

    def test_corrupt(self):
        self.path.write_bytes(b"not a voiceprint")
        p = sp.Profile(self.path)
        self.assertTrue(p.broken)
        with self.assertRaises(sp.Rejected):
            p.verify(None)

    def test_reregister(self):
        p = self.profile
        p.enroll([self.unit] * 3)
        other = np.roll(self.unit, 1)
        with self.assertRaises(sp.Rejected):
            p.enroll([self.unit, other, self.unit])
        np.testing.assert_allclose(sp.Profile(self.path).vector, self.unit)
        p.enroll([other] * 3)
        np.testing.assert_allclose(sp.Profile(self.path).vector, other)

    def test_low_quality(self):
        rng = np.random.default_rng(42)
        for x in [
            np.zeros(48000),
            rng.normal(0, 0.0001, 48000),
            np.ones(48000),
            rng.normal(0, 0.1, 48000),
            rng.normal(0, 0.1, 8000),
            np.full(48000, np.nan),
        ]:
            with self.assertRaises(sp.Rejected):
                sp.embedding(x.astype(np.float32))

    def test_second_utterance_needs_new_auth(self):
        clips = iter([("울트론", 1), ("이번 실행을 승인합니다", 2)])

        def fake(*_, on_audio, **kwargs):
            text, idx = next(clips)
            on_audio(idx)
            return text

        seen = []

        def check(idx):
            seen.append(idx)
            if idx == 2:
                raise sp.Rejected("other")

        with patch.object(voice, "listen", fake), self.assertRaises(sp.Rejected):
            voice.wake_question(
                threading.Event(), lambda _: None, approving=True, verify=check
            )
        self.assertEqual(seen, [1, 2])


class HudTests(unittest.TestCase):
    def setUp(self):
        self.path = (
            Path(self.enterContext(tempfile.TemporaryDirectory())) / "speaker.dpapi"
        )
        self.enterContext(patch.object(sp, "PROFILE", self.path))
        self.root = tk.Tk()
        self.app = Hud(self.root)
        self.app.read.set(False)
        self.addCleanup(self.app.close)
        self.root.update()

    def wait(self, check):
        end = time.monotonic() + 25
        while not check() and time.monotonic() < end:
            self.root.update()
            time.sleep(0.01)
        self.root.update()
        self.assertTrue(check())

    def test_dialog_consent_toggle_delete(self):
        a = self.app
        unit = np.eye(256, dtype=np.float32)[0]
        with (
            patch.object(voice, "capture", return_value=np.ones(16000)) as capture,
            patch.object(sp, "embedding", return_value=unit),
            patch("ultron.korean_enrollment.embedding", return_value=unit),
        ):
            a.profile_button.invoke()
            self.root.update()
            d = a.dialog
            capture.assert_not_called()
            a.start(None)
            self.assertFalse(a.busy)
            for n in range(3):
                d.buttons[0].invoke()
                self.wait(lambda: d.worker is None)
                self.assertEqual(capture.call_count, n + 1)
            self.assertTrue(a.profile.enabled)
            d.buttons[1].invoke()
            self.wait(lambda: d.worker is None)
            self.assertIn("성공", d.info["text"])
            d.buttons[2].invoke()
            self.assertFalse(sp.Profile(self.path).enabled)
            d.buttons[2].invoke()
            self.assertTrue(sp.Profile(self.path).enabled)
            with patch("tkinter.messagebox.askyesno", side_effect=[False, True]):
                d.buttons[3].invoke()
                self.assertTrue(self.path.exists())
                d.buttons[3].invoke()
                self.assertFalse(self.path.exists())
            d.close()
            self.wait(lambda: a.dialog is None)

    def test_listener_handoff_and_cancel(self):
        a = self.app
        active = threading.Event()

        def capture(stop, **kwargs):
            active.set()
            stop.wait(5)
            active.clear()

        with patch.object(voice, "capture", side_effect=capture) as mic:
            a.toggle_wake()
            self.wait(active.is_set)
            a.manage_voice()
            self.wait(lambda: a.dialog is not None)
            self.assertFalse(active.is_set())
            a.dialog.buttons[0].invoke()
            self.wait(active.is_set)
            with patch.object(a.menu, "tk_popup"):
                a.popup(0, 0)
                a.menu.invoke("녹음 취소 및 닫기")
            self.wait(lambda: a.dialog is None)
            self.assertFalse(active.is_set())
            self.assertFalse(self.path.exists())
            self.assertEqual(mic.call_count, 2)

    def test_blocked(self):
        a = self.app
        with (
            patch.object(voice, "listen", return_value="계산기 실행해 줘"),
            patch.object(a.pc, "handle") as handle,
        ):
            a.toggle()
            self.wait(lambda: not a.busy)
            handle.assert_not_called()
            self.assertFalse(a.history)
            self.assertIn("인증 실패", a.status.get())

    def test_failed_approval_and_echo(self):
        a = self.app
        with (
            patch.object(pc, "select_tool", return_value=("open_app", "calculator")),
            patch.object(pc, "launch") as launch,
        ):
            for cause in (sp.Rejected("다른 화자"), OSError("local failure"), None):
                a.start("계산기 켜 줘")
                self.wait(lambda: not a.busy)
                self.assertIsNotNone(a.pc.request)
                a.last_spoken = "승인" if cause is None else ""
                with (
                    patch.object(voice, "listen", return_value="승인"),
                    patch.object(a.profile, "verify", side_effect=cause),
                ):
                    a.toggle()
                    self.wait(lambda: not a.busy)
                self.assertIsNone(a.pc.request)
                launch.assert_not_called()
            a.start("계산기 켜 줘")
            self.wait(lambda: not a.busy)
            n = len(a.root.tk.call("info", "commands"))
            for _ in range(5):
                a.show_actions()
            # Showing the buttons again must not leave Tcl commands behind.
            self.assertEqual(len(a.root.tk.call("info", "commands")), n)
            a.approve.invoke()
            self.wait(lambda: not a.busy)
            launch.assert_called_once()

    @unittest.skipUnless(
        os.getenv("KR_AUDIO_TEST") == "1", "needs offline model and SAPI voices"
    )
    def test_real_engine_synthetic_voice(self):
        from faster_whisper.audio import decode_audio
        from win32com.client import Dispatch

        path = self.path.with_suffix(".wav")
        if not sp.voice_id.MODEL.exists():  # pytest isolates OPENJARVIS_HOME
            model = Path.home() / ".openjarvis" / "voiceid" / sp.voice_id.MODEL.name
            self.enterContext(patch.object(sp.voice_id, "MODEL", model))

        def audio(line, other=False):
            if other:
                v = Dispatch("SAPI.SpVoice")
                v.Voice = next(x for x in v.GetVoices() if "Zira" in x.GetDescription())
                output = Dispatch("SAPI.SpFileStream")
                output.Open(str(path), 3)
                try:
                    v.AudioOutputStream = output
                    v.Speak(line, 16)
                finally:
                    output.Close()
            else:
                voice.speak(line, path)
            return decode_audio(str(path))

        a = self.app
        a.profile.enroll(
            [sp.embedding(audio(line), enrolling=True) for line in sp.LINES]
        )
        a.profile = sp.Profile(self.path)
        a.profile.verify(audio(sp.TEST_LINE))
        other = audio("Today I will check my local computer for new information.", True)
        with self.assertRaises(sp.Rejected):
            a.profile.verify(other)
        with (
            patch.object(pc, "select_tool", return_value=("open_app", "calculator")),
            patch.object(pc, "launch", return_value="확인") as launch,
        ):
            for approve in (False, True):
                with patch.object(
                    voice, "capture", return_value=audio("계산기 실행해 줘")
                ):
                    a.toggle()
                    self.wait(lambda: not a.busy)
                self.assertIsNotNone(a.pc.request)
                clip = audio("이번 실행을 승인합니다") if approve else other
                # Force the same transcript for the impostor, even if ASR disagrees.
                with (
                    patch.object(voice, "capture", return_value=clip),
                    patch.object(voice, "transcribe", wraps=voice.transcribe) as asr,
                ):
                    if not approve:
                        asr.return_value = "이번 실행을 승인합니다"
                    a.toggle()
                    self.wait(lambda: not a.busy)
                self.assertEqual(launch.call_count, int(approve))
                self.assertIsNone(a.pc.request)
