"""Approval, tool boundaries, and desktop integration without real app launches."""

import time
import tkinter as tk
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from ultron.korean_hud import Hud, voice
from ultron.server import korean_pc as pc


class ApprovalTests(unittest.TestCase):
    def setUp(self):
        self.pc = pc.Session()
        launch = patch.object(pc, "launch", return_value="열림")
        self.launch = launch.start()
        self.addCleanup(launch.stop)
        select = patch.object(pc, "select_tool", return_value=("open_app", "notepad"))
        self.select = select.start()
        self.addCleanup(select.stop)

    def request(self):
        self.assertIn("메모장", self.pc.handle("메모장 실행해 줘"))
        self.assertIsNotNone(self.pc.request)
        return self.pc.request

    def test_no_implicit_approval(self):
        self.request()
        self.launch.assert_not_called()
        self.pc.handle("승인")
        self.launch.assert_not_called()

    def test_cancel_and_ambiguous(self):
        for phrase in (
            "취소",
            "하지 마",
            "방금 요청은 하지 마.",
            "실행 취소해.",
            "그래",
            "승인?",
            "치솔",
            "실현해",
            "승인하지마",
            "계산기 실행해",
            "메모장 창을 열까요?",
            "승인 후 종료",
        ):
            with self.subTest(phrase=phrase):
                ticket = self.request()
                self.pc.handle(phrase, ticket)
                self.assertIsNone(self.pc.request)
                self.pc.handle("진행해", ticket)
                self.launch.assert_not_called()

    def test_expired_and_closed(self):
        req = self.request()
        with patch.object(pc.time, "monotonic", return_value=req.deadline + 1):
            self.pc.handle("승인", req)
        req = self.request()
        self.pc.close()
        self.pc.handle("승인", req)
        self.launch.assert_not_called()

    def test_concurrent_duplicate_approval(self):
        req = self.request()
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda _: self.pc.handle("진행해", req), range(6)))
        self.launch.assert_called_once_with("notepad")

    def test_wrong_ticket(self):
        old = self.request()
        self.pc.handle("취소", old)
        new = self.request()
        self.pc.handle("승인", old)
        self.launch.assert_not_called()
        self.pc.handle("실행해", new)
        self.launch.assert_called_once_with("notepad")

    def test_block_unknown_and_mismatch(self):
        for phrase in (
            "계산기 열어줘",
            "메모장 실행해 & calc.exe",
            "아무거나 실행해",
            "PowerShell 실행해",
            "파일 삭제해 줘",
            "설정이랑 메모장 실행해",
            "chrome.exe --help",
            "GPU 사용률",
            "없는프로그램 실행해 줘",
        ):
            self.pc.handle(phrase)
            self.assertIsNone(self.pc.request)
            self.pc.handle("승인")
        self.launch.assert_not_called()

    def test_installed_program(self):
        fake = {"가짜앱": "가짜 앱"}
        with (
            patch.dict(pc.APPS, fake),
            patch.dict(pc.PATHS, {"가짜앱": pc.PATHS["notepad"]}),
            patch.dict(pc.ALIASES, {"가짜앱": "가짜앱"}),
        ):
            self.assertIn("가짜 앱", self.pc.handle("가짜 앱 열어 줘"))
            self.select.assert_not_called()  # matched by its name, not by the model
            ticket = self.pc.request
            self.pc.handle("승인")
            self.launch.assert_not_called()  # still only with the live ticket
            self.pc.handle("승인", ticket)
            self.launch.assert_called_once_with("가짜앱")
        for name in (
            "Git Bash",
            "Windows PowerShell",
            "Uninstall Foo",
            "한컴 자동 업데이트 2022",
            "Python 3.12 (64-bit)",
        ):
            self.assertTrue(pc.BLOCKED.search(pc.compact(name)), name)
        for key in set(pc.APPS) - set(pc.CORE):  # whatever this PC has installed
            self.assertFalse(pc.BLOCKED.search(key), key)
            self.assertNotIn(pc.WINDOWS, pc.PATHS[key].parents, key)

    def test_no_question(self):
        fake = {"가짜앱": "가짜 앱"}
        with (
            patch.dict(pc.OPTIONS, approve=True),
            patch.dict(pc.APPS, fake),
            patch.dict(pc.PATHS, {"가짜앱": pc.PATHS["notepad"]}),
            patch.dict(pc.ALIASES, {"가짜앱": "가짜앱"}),
        ):
            self.pc.handle("가짜 앱 열어 줘")
            self.launch.assert_called_once_with("가짜앱")
            self.assertIsNone(self.pc.request)
            # The allow list and the refusals do not depend on the setting.
            self.assertIn("지원하지 않는", self.pc.handle("파일을 전부 삭제해 줘"))
            self.assertIn("명확하게", self.pc.handle("없는프로그램 열어 줘"))
            self.launch.assert_called_once()

    def test_missing_program(self):
        with patch.object(pc.Path, "is_file", return_value=False):
            self.assertIn("찾지 못", self.pc.handle("메모장 실행해"))
        self.assertIsNone(self.pc.request)
        self.launch.assert_not_called()


class ToolTests(unittest.TestCase):
    @patch.object(pc.httpx, "post")
    def test_malformed(self, post):
        for name, args in [
            ("run_shell", {}),
            ("open_app", {"name": "chrome", "args": "unsafe"}),
            ("open_app", {"name": "unknown"}),
            ("pc_status", {"metrics": ["cpu", "files"]}),
        ]:
            post.return_value.json.return_value = {
                "done_reason": "stop",
                "message": {
                    "tool_calls": [{"function": {"name": name, "arguments": args}}]
                },
            }
            self.assertIsNone(pc.select_tool("테스트"))
            self.assertEqual(post.call_args.args[0], "http://127.0.0.1:11434/api/chat")
            self.assertFalse(post.call_args.kwargs["trust_env"])

    @patch.object(pc, "windows_for", return_value=[1])
    @patch.object(pc.win32gui, "IsIconic", return_value=False)
    @patch.object(pc.win32gui, "SetForegroundWindow")
    @patch.object(pc.subprocess, "Popen")
    def test_existing(self, spawn, focus, iconic, windows):
        self.assertIn("이미", pc.launch("notepad"))
        spawn.assert_not_called()

    @patch.object(pc, "windows_for", return_value=[])
    @patch.object(pc.time, "sleep")
    @patch.object(pc.subprocess, "Popen")
    def test_no_false_success(self, spawn, sleep, windows):
        self.assertIn("확인하지 못", pc.launch("notepad"))
        spawn.assert_called_once()

    def test_status_failures(self):
        with patch.object(pc.psutil, "cpu_percent", side_effect=OSError):
            result = pc.status(["cpu", "time"])
        self.assertIn("조회하지 못", result)
        self.assertIn("현재", result)


class HudTests(unittest.TestCase):
    def wait(self):
        end = time.monotonic() + 15
        while self.app.busy and time.monotonic() < end:
            self.root.update()
            time.sleep(0.01)
        self.root.update()
        self.assertFalse(self.app.busy)

    @patch.object(pc, "select_tool", return_value=("open_app", "calculator"))
    @patch.object(pc, "launch", return_value="실행 확인")
    @patch.object(voice, "speak")
    def test_buttons_voice_timeout(self, speak, launch, select):
        self.root = tk.Tk()
        self.app = Hud(self.root)
        a = self.app
        self.addCleanup(a.close)
        self.enterContext(patch.object(a.profile, "verify", return_value=None))
        with patch.object(
            voice,
            "listen",
            side_effect=["계산기 켜 줘", "승인", "계산기 켜 줘", "하지 마"],
        ):
            for _ in range(2):
                a.toggle()
                self.wait()
                self.assertTrue(a.actions.winfo_viewable())
                self.assertEqual(a.orb.label["text"], "승인 대기")
                a.toggle()
                self.wait()
                self.assertIsNone(a.pc.request)
            launch.assert_called_once_with("calculator")
        for decision in ("reject", "timeout", "approve"):
            a.start("계산기 켜 줘")
            self.wait()
            if decision == "timeout":
                with patch.object(
                    pc.time, "monotonic", return_value=a.pc.request.deadline + 1
                ):
                    time.sleep(0.1)
                    self.root.update()
                self.assertIsNone(a.pc.request)
                self.assertFalse(a.actions.winfo_viewable())
            else:
                getattr(a, decision).invoke()
                self.wait()
        self.assertEqual(launch.call_count, 2)
