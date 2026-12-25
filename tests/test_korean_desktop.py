"""Windows integration tests. Physical microphone access is opt-in."""

import ctypes
import os
import tempfile
import threading
import time
import tkinter as tk
import unittest
from ctypes import wintypes
from pathlib import Path
from unittest.mock import patch

import win32con as wc
import win32gui as gui

from ultron import korean_desktop as desktop
from ultron.korean_hud import Hud, Tray, voice


class IconId(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD),
        ("window", wintypes.HWND),
        ("uid", wintypes.UINT),
        ("guid", ctypes.c_ubyte * 16),
    ]


def icon_rect(hwnd):
    key = IconId(ctypes.sizeof(IconId), hwnd, 1)
    rect = wintypes.RECT()
    return ctypes.windll.shell32.Shell_NotifyIconGetRect(
        ctypes.byref(key), ctypes.byref(rect)
    )


class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.app = Hud(self.root)
        self.addCleanup(self.app.close)
        self.root.update()

    def until(self, check):
        end = time.monotonic() + 8
        while not check() and time.monotonic() < end:
            self.root.update()
            time.sleep(0.01)
        self.assertTrue(check())

    def menu(self, label):
        a = self.app
        # Tk menus on Windows enter a modal native message loop.
        with patch.object(a.menu, "tk_popup") as popup:
            gui.PostMessage(a.tray.hwnd, Tray.MESSAGE, 1, wc.WM_RBUTTONUP)
            self.until(lambda: popup.called)
        a.menu.invoke(label)
        if not a.closed:
            self.root.update()

    def test_native_tray(self):
        a = self.app
        hwnd = a.tray.hwnd
        self.assertEqual(icon_rect(hwnd), 0)
        a.entry.insert(0, "작성 중")
        a.history.append({"role": "user", "content": "보존"})
        before = a.log.get("1.0", "end")
        for _ in range(10):
            self.menu("트레이로 숨기기")
            self.assertFalse(self.root.winfo_viewable())
            self.menu("대화창 열기")
            self.assertTrue(self.root.winfo_viewable())
            self.assertEqual(a.entry.get(), "작성 중")
            self.assertEqual(a.history[0]["content"], "보존")
            self.assertEqual(a.log.get("1.0", "end"), before)
            self.assertEqual(a.tray.hwnd, hwnd)
            self.assertEqual(
                sum(isinstance(w, tk.Toplevel) for w in self.root.winfo_children()), 1
            )
        self.menu("위젯 숨기기")
        self.assertFalse(a.orb.win.winfo_viewable())
        self.menu("위젯 표시")
        self.assertTrue(a.orb.win.winfo_viewable())
        self.menu("음성 답변 끄기")
        self.assertFalse(a.audio_enabled)
        self.menu("음성 답변 켜기")
        self.assertTrue(a.audio_enabled)
        with patch.object(voice, "capture") as capture:
            self.menu("목소리 관리*")
            self.assertTrue(a.dialog.win.winfo_viewable())
            self.assertIsNone(a.dialog.worker)
            capture.assert_not_called()
            a.dialog.close()
            self.until(lambda: a.dialog is None)
        self.menu("완전 종료")
        self.assertFalse(gui.IsWindow(hwnd))
        self.assertNotEqual(icon_rect(hwnd), 0)

    def test_drag_click_states(self):
        a = self.app
        a.hide()
        self.root.update()
        w = a.orb.win
        x = w.winfo_x()
        w.event_generate("<ButtonPress-1>", x=60, y=30)
        w.event_generate("<B1-Motion>", x=20, y=30)
        w.event_generate("<ButtonRelease-1>", x=20, y=30)
        self.root.update()
        self.assertEqual(w.winfo_x(), x - 40)
        self.assertFalse(self.root.winfo_viewable())
        w.event_generate("<ButtonPress-1>", x=60, y=30)
        w.event_generate("<ButtonRelease-1>", x=60, y=30)
        self.root.update()
        self.assertTrue(self.root.winfo_viewable())
        for state in (
            "idle",
            "follow",
            "hearing",
            "thinking",
            "speaking",
            "error",
            "paused",
        ):
            # one design: the idle shape in every state, only the colour differs
            shape, idle = (desktop.frames(x, 48, 2)[1] for x in (state, "idle"))
            self.assertEqual(shape.getchannel("A").tobytes(), idle.getchannel("A").tobytes())
            self.assertEqual(shape.tobytes() == idle.tobytes(), state == "idle")
            a.display(state, state)
            self.assertEqual(a.orb.label["text"], state)
            self.assertTrue(a.orb.frames[state])
            if state != "paused":
                self.until(lambda: a.orb.index >= 2)
        self.until(lambda: a.orb.timer is None)  # the fade into the still frame

    @patch("ultron.korean_hud.reply", return_value=("확인", False))
    @patch.object(voice, "speak")
    def test_wake_once(self, speak, reply):
        a = self.app
        self.enterContext(patch.object(a.profile, "verify", return_value=None))

        def listen(stop, on_recorded, **kw):
            if not reply.called:
                return "울트론, 질문"
            stop.wait(5)
            return ""

        with patch.object(voice, "listen", side_effect=listen):
            self.menu("호출어 감지 켜기")
            self.until(lambda: len(a.history) == 2 and a.orb.state == "idle")
            self.menu("호출어 감지 끄기")
            self.until(lambda: not a.busy)
        reply.assert_called_once()
        speak.assert_called_once()
        self.assertFalse(a.wake)

    @unittest.skipUnless(
        os.getenv("KR_AUDIO_TEST") == "1", "requires Heami, Whisper and NVIDIA"
    )
    def test_synthetic_wake_to_gpu(self):
        from faster_whisper.audio import decode_audio

        from ultron import voice_id
        from ultron.server import korean
        from ultron.server.korean_speaker import LINES, Profile, embedding

        a = self.app
        if not voice_id.MODEL.exists():  # pytest isolates OPENJARVIS_HOME
            model = Path.home() / ".openjarvis" / "voiceid" / voice_id.MODEL.name
            self.enterContext(patch.object(voice_id, "MODEL", model))
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "question.wav"
            a.profile = Profile(Path(tmp) / "test.dpapi")
            vectors = []
            for line in LINES:
                voice.speak(line, wav)
                vectors.append(embedding(decode_audio(str(wav)), enrolling=True))
            a.profile.enroll(vectors)
            voice.speak("울트론, 지금 지피유 메모리가 얼마나 남았어?", wav)
            sound = (decode_audio(str(wav)) * 32767).astype("<i2").tobytes()
            a.read.set(False)

            # Substitute only the microphone. Keep segmentation, ASR and GPU real.
            with (
                patch.object(voice.sd, "RawInputStream") as stream,
                patch.object(korean, "gpu_memory", wraps=korean.gpu_memory) as gpu,
                patch.object(korean.httpx, "post") as network,
            ):
                samples = iter(sound[i : i + 3200] for i in range(0, len(sound), 3200))

                def read(n):
                    chunk = next(samples, None)
                    if chunk is None:
                        time.sleep(0.01)
                        chunk = b""
                    return chunk.ljust(n * 2, b"\0"), False

                stream.return_value.__enter__.return_value.read.side_effect = read
                a.toggle_wake()
                self.until(lambda: len(a.history) == 2 and a.orb.state == "idle")
                a.toggle_wake()
                self.until(lambda: not a.busy)
                self.assertIn("MiB", a.history[-1]["content"])
                gpu.assert_called_once()
                network.assert_not_called()

    @unittest.skipUnless(
        os.getenv("KR_MIC_TEST") == "1", "requires explicit microphone test"
    )
    @patch("ultron.korean_hud.reply")
    def test_device_cancel(self, reply):
        a = self.app
        original = voice.sd.RawInputStream
        opened = []

        def stream(**kwargs):
            self.assertFalse(any(not mic.closed for mic in opened))
            opened.append(original(**kwargs))
            return opened[-1]

        with (
            patch.object(voice.sd, "RawInputStream", side_effect=stream),
            patch.object(voice, "transcribe", return_value="무시할 입력"),
        ):
            for command in ("마이크 켜기*", "호출어 감지 켜기"):
                self.menu(command)
                self.until(lambda: opened and opened[-1].active)
                self.menu("마이크 끄기")
                self.until(lambda: not a.busy)
                self.assertTrue(opened[-1].closed)
        self.assertEqual(len(opened), 2)
        reply.assert_not_called()


class AdditionalTests(unittest.TestCase):
    @patch("ultron.korean_hud.Tray", side_effect=OSError())
    def test_no_tray(self, tray):
        root = tk.Tk()
        a = Hud(root)
        self.addCleanup(a.close)
        a.hide()
        root.update()
        self.assertTrue(root.winfo_viewable())
        self.assertEqual(a.hide_button["state"], "disabled")

    def test_wake_filter_and_timeout(self):
        phrases = [
            "오늘 울트론 이야기",
            "울트론",
            "",
            "안녕",
            "울트론 취소",
            "울트론!",
            "GPU 메모리 확인",
        ]
        with patch.object(voice, "listen", side_effect=phrases) as listen:
            self.assertEqual(
                voice.wake_question(threading.Event(), lambda _: None), phrases[-1]
            )
            self.assertEqual(listen.call_count, len(phrases))
