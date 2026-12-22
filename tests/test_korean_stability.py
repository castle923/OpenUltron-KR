"""Goal 10. All state is temporary and no test can launch a Windows application."""

import runpy
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from ultron import korean_hud as hud
from ultron.server import korean_config as cfg
from ultron.server import korean_memory as memory
from ultron.server import korean_pc as pc
from ultron.server import korean_schedule as agenda
from ultron.server.korean import answer

HERE = Path(__file__).parent


def cases():
    dates = runpy.run_path(str(HERE / "test_korean_schedule.py"))
    for text, _ in dates["COMMANDS"]:
        yield text, "일정"
    tools = runpy.run_path(str(HERE / "benchmark_korean_tools.py"))
    for key, lines in tools["CASES"].items():
        for text in lines:
            yield (
                text,
                (
                    "거절"
                    if key == "cancel"
                    else "실행"
                    if key.startswith("open_app")
                    else "상태"
                ),
            )
    groups = {
        "일정": [
            "내일 회의 기억해 줘.",
            "내일 오전 9시에 메모장 실행하라고 알려 줘.",
            "오늘 일정 알려줘.",
            "오늘 알림 목록",
            "다음 회의 30분 전에 알려 줘.",
            "타이머 취소해 줘.",
            "방금 등록한 알림을 취소해 줘.",
            "평일 오후 7시에 운동할 시간이라고 알려줘",
            "내일 일정을 보여줘",
            "이번 주 일정 보여 줘.",
            "다음 주 일정 알려줘",
            "이번 달에 등록된 일정 보여 줘.",
            "가장 가까운 일정이 뭐야?",
            "회의 일정만 보여 줘.",
            "반복 일정만 보여 줘.",
            "내일 회의를 오후 4시로 변경해 줘.",
            "이 일정은 다음 주로 미뤄 줘.",
            "매일 알림을 중지해 줘.",
            "모든 일정을 삭제해 줘.",
            "타이머 얼마나 남았어?",
            "타이머 잠시 멈춰 줘.",
            "다시 시작해 줘.",
            "라면 타이머 취소해 줘.",
            "모든 타이머를 취소해 줘.",
            "방해 금지 켜줘",
            "음성 알림 꺼 줘",
            "10분 뒤 물 마시라고 알려 줘",
        ],
        "문서": [
            "회의록에서 내일 일정을 찾아줘.",
            "회의록에서 다음 회의 날짜를 찾아서 일정에 등록해 줘.",
            "프로젝트 계획서에 있는 마감일을 알려 줘.",
            "이 문서에 나온 일정을 정리해 줘.",
            "설명서 요약해줘",
            "PDF 파일만 찾아 줘",
            "지난 회의에서 결정한 내용은?",
            "보고서 비교해 줘",
            "문서에서 프로젝트 이름 검색해",
            "XLSX 목록 알려줘",
            "PPTX에서 제목 보여줘",
            "계획서에서 출시일 확인해줘",
            "문서에 나온 이름을 기억해 줘",
            "최근 파일 10개 찾아줘",
            "문서 출처 보여줘",
            "DOCX 설명해 줘",
        ],
        "기억": [
            "내 이름을 기억해 줘.",
            "내가 기억하라고 한 내용을 보여 줘.",
            "내 이름은 은하야 기억해 줘.",
            "내 이름 알려줘",
            "나를 팀장이라고 불러줘",
            "내 호칭이 뭐야?",
            "기억 목록 보여줘",
            "모든 기억 삭제해 줘",
            "현재 프로젝트가 뭐야?",
            "내 개발 환경 알려줘",
            "내가 선호하는 답변 방식은 뭐야?",
            "장기 기억 켜 줘",
            "장기 기억 꺼 줘",
            "내 생일이 언제야?",
            "앞으로 간결하게 답변해 줘",
            "답변은 존댓말로 기억해줘",
        ],
        "상태": [
            "오늘은 무슨 요일이야?",
            "지금 메모리 얼마나 남았어?",
            "오늘 날짜 알려줘",
            "GPU 상태 알려줘",
            "지금 몇 시지?",
            "내 CPU 사용률을 확인해줘",
        ],
        "거절": [
            "방금 요청 취소해.",
            "계산기 실행하지 마.",
            "모든 일정을 삭제하지 마.",
            "기억 삭제하지 말아줘",
            "메모장 열지 마",
            "작업 중지",
            "하지 마",
            "타이머 시작하지 마",
        ],
        "승인확인": [
            "실행 승인.",
            "저장 승인.",
            "삭제 승인.",
            "일정 승인",
            "설정 승인",
        ],
        "설정": ["설정 열어줘", "통합 설정 보여줘", "환경 진단", "진단 화면 열어줘"],
        "대화": [
            "안녕하세요",
            "잘 지냈어?",
            "프랑스 수도는 어디야?",
            "바다는 왜 파랄까?",
            "농담 하나만 해줘",
            "피타고라스 정리가 뭐야?",
            "오늘은 정말 즐거웠어",
            "오늘 저녁 메뉴 추천해줘",
            "우주에 대해 설명해줘",
            "재미있는 이야기 해줘",
            "일정이라는 단어의 뜻은?",
            "타이머의 뜻을 알려줘",
            "계산기 사용 방법을 설명해줘",
            "달에 사람이 간 적 있니?",
            "고마워",
            "1 더하기 2는?",
            "지금은 쉬고 싶어",
            "내일 날씨가 궁금해",
            "노을이 붉은 이유는 뭐야?",
            "안녕 울트론",
        ],
    }
    for key, lines in groups.items():
        for text in lines:
            yield text, key


def classify(text, mem):
    kind = hud.route(text)
    if kind != "기본":
        return kind
    session = pc.Session()
    q = pc.compact(text)
    app = pc.explicit_app(q)
    with (
        patch.object(
            pc,
            "select_tool",
            return_value=("open_app", app) if app else ("pc_status", "cpu"),
        ),
        patch.object(pc, "status", return_value="상태"),
        patch.object(pc, "launch", side_effect=AssertionError),
    ):
        value, private = memory.respond(
            mem,
            session,
            None,
            [{"role": "user", "content": text}],
            lambda *_: ("대화", False),
            "키보드",
        )
    if private:
        return "기억"
    if session.request or app and "실행 파일" in value:
        return "실행"
    if "취소" in value:
        return "거절"
    if "요일입니다" in value:
        return "상태"
    return value


class Stability(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.enterContext(patch.object(cfg, "FILE", self.d / "settings.json"))
        self.enterContext(patch.dict(cfg.OPTIONS, cfg.DEFAULTS))

    def test_routing(self):
        mem = memory.Memory(self.d / "mem.db")
        commands = list(cases())
        self.assertGreaterEqual(len(set(t for t, _ in commands)), 150)
        for text, expected in commands:
            with self.subTest(text=text):
                self.assertEqual(classify(text, mem), expected)
        self.assertFalse(mem.path.exists())

    def test_settings_recover(self):
        cfg.save({**cfg.DEFAULTS, "volume": 50})
        self.assertFalse(cfg.load())
        self.assertEqual(cfg.OPTIONS["volume"], 50)
        with (
            patch.object(cfg.os, "replace", side_effect=PermissionError),
            self.assertRaises(PermissionError),
        ):
            cfg.save(cfg.DEFAULTS)
        self.assertFalse(cfg.load())
        self.assertEqual(cfg.OPTIONS["volume"], 50)
        for data in [
            "bad",
            '{"rate":300}',
            '{"timeout":false}',
            '{"window":"abc"}',
            '{"password":"demo"}',
        ]:
            cfg.FILE.write_text(data)
            self.assertTrue(cfg.load())
            self.assertEqual(cfg.FILE.read_text(), data)
            self.assertEqual(cfg.DEFAULTS, cfg.OPTIONS)

    def test_log(self):
        cfg.record("시작")
        f = cfg.FILE.with_name("health.log")
        self.assertFalse(f.exists())
        cfg.OPTIONS["logging"] = True
        f.write_text("1 test")
        cfg.record("개인 대화 예제")
        for _ in range(204):
            cfg.record("진단")
        self.assertEqual(len(f.read_text(encoding="utf8").splitlines()), 200)
        self.assertNotIn("개인", f.read_text(encoding="utf8"))

    def test_ollama_unavailable(self):
        msgs = [{"role": "user", "content": "안녕"}]
        for err in [httpx.ConnectError("offline"), httpx.ReadTimeout("timeout")]:
            with patch.object(httpx, "post", side_effect=err):
                self.assertIn("Ollama", answer(msgs))
                a = agenda.Agenda(self.d / "isolated")
                a.handle("내일 오전 9시 알림", time.time())
                self.assertIsNotNone(a.pending)
                self.assertFalse(a.path.exists())
        with patch.object(httpx, "post") as post:
            post.return_value.json.return_value = {"message": []}
            self.assertIn("유효한", answer(msgs))

    def desktop(self):
        import tkinter as tk

        from ultron.server import korean_docs as docs
        from ultron.server import korean_speaker as speaker

        for mod, key, file in [
            (agenda, "STORE", "schedule.dpapi"),
            (speaker, "PROFILE", "speaker.dpapi"),
            (memory, "DB", "memory.sqlite3"),
            (docs, "INDEX", "docs.dpapi"),
        ]:
            self.enterContext(patch.object(mod, key, self.d / file))
        a = hud.Hud(tk.Tk())
        self.addCleanup(a.close)
        a.root.update()
        a.read.set(False)
        return a

    def wait(self, a, fn):
        end = time.monotonic() + 6
        while not fn() and time.monotonic() < end:
            a.root.update()
            time.sleep(0.01)
        a.root.update()
        self.assertTrue(fn())

    def test_settings_approval(self):
        a = self.desktop()
        a.start("설정 열어줘")
        self.wait(a, lambda: a.dialog)
        w = a.dialog
        w.fields["rate"].set(3)
        w.save.invoke()
        self.assertFalse(cfg.FILE.exists())
        w.deadline = time.monotonic() - 1
        w.save.invoke()
        self.assertFalse(cfg.FILE.exists())
        w.fields["rate"].set(-2)
        w.save.invoke()
        self.assertFalse(cfg.FILE.exists())
        w.save.invoke()
        self.assertFalse(cfg.load())
        self.assertEqual(cfg.OPTIONS["rate"], -2)
        self.assertIsNone(a.dialog)
        self.assertFalse(a.wake)

    def test_bad_stores(self):
        for name in [
            "memory.sqlite3",
            "speaker.dpapi",
            "schedule.dpapi",
            "docs.dpapi",
            "settings.json",
        ]:
            (self.d / name).write_bytes(b"damage")
        a = self.desktop()
        self.assertTrue(
            a.agenda.error and a.library.broken and a.memory.failed and a.profile.broken
        )
        self.assertTrue(cfg.load())
        with patch.object(hud, "reply", return_value=("안녕하세요", False)):
            a.start("안녕")
            self.wait(a, lambda: not a.busy)
            self.assertIn("안녕하세요", a.log.get("1.0", "end"))
        for path in self.d.iterdir():
            self.assertEqual(path.read_bytes(), b"damage")

    def test_audio_error_and_recovery(self):
        a = self.desktop()
        a.read.set(True)
        with (
            patch.object(hud, "reply", return_value=("안녕하세요", False)),
            patch.object(hud.voice, "speak", side_effect=OSError),
        ):
            a.start("안녕")
            self.wait(a, lambda: not a.busy)
            self.assertIn("음성 출력", a.status.get())
            self.assertFalse(a.wake)
            a.read.set(False)
            a.start("안녕")
            self.wait(a, lambda: not a.busy)
            self.assertEqual(a.history[-1]["content"], "안녕하세요")

    def test_cancel_pending_tool(self):
        import threading

        ready = threading.Event()
        done = threading.Event()
        a = self.desktop()

        def choose(_):
            ready.set()
            done.wait(3)
            return ("open_app", "notepad")

        with (
            patch.object(pc, "select_tool", side_effect=choose),
            patch.object(pc, "launch") as launch,
        ):
            a.start("메모장 실행해 줘")
            self.wait(a, ready.is_set)
            a.cancel_current()
            done.set()
            self.wait(a, lambda: not a.busy)
            self.assertIsNone(a.pc.request)
            a.start("실행 승인")
            self.wait(a, lambda: not a.busy)
            launch.assert_not_called()

    def test_diagnostic_fallback(self):
        a = self.desktop()
        with (
            patch.object(httpx, "get", side_effect=httpx.ConnectError("offline")),
            patch.object(hud.voice.sd, "query_devices", side_effect=OSError),
            patch.object(hud.voice, "model_path", return_value=None),
            patch.object(hud.settings, "status", return_value="GPU 미확인"),
        ):
            a.initialize()
            self.wait(a, lambda: "Ollama" in a.health)
            self.assertIn("마이크 선택 확인", a.health)
            self.assertIn("로컬 모델 파일 확인", a.health)
            self.assertIn("서비스와 모델 설치 확인", a.health)
            self.assertFalse(a.wake)
            self.assertTrue(a.agenda.thread.is_alive())

    def test_alarm_during_response(self):
        import threading

        a = self.desktop()
        a.agenda.settings["음성 알림"] = True
        entered = threading.Event()
        finish = threading.Event()
        spoken = []

        def speak(text, **kwargs):
            spoken.append(text)
            if len(spoken) == 1:
                entered.set()
                finish.wait(3)

        with (
            patch.object(hud.voice, "speak", side_effect=speak),
            patch.object(hud, "reply", return_value=("대화 응답", False)),
        ):
            a.read.set(True)
            a.start("안녕")
            self.wait(a, entered.is_set)
            a.events.put(("alarm", [agenda.make("비공개 제목", time.time())]))
            self.wait(a, lambda: a.notifications.popup)
            self.assertEqual(spoken, ["대화 응답"])
            finish.set()
            self.wait(a, lambda: not a.busy)
            self.assertEqual(len(spoken), 2)
            self.assertNotIn("비공개", spoken[-1])
            self.assertFalse(a.wake)

    def test_alarm_during_wake(self):
        a = self.desktop()
        a.agenda.settings["음성 알림"] = True
        with (
            patch.object(hud.voice, "speak") as say,
            patch.object(
                hud.voice,
                "capture",
                side_effect=lambda stop, **kw: stop.wait(3) and None,
            ) as mic,
        ):
            a.toggle_wake()
            self.wait(a, lambda: mic.call_count == 1 and a.orb.state == "idle")
            a.events.put(("alarm", [agenda.make("비공개 제목", time.time())]))
            self.wait(a, lambda: mic.call_count == 2)
            self.assertEqual(say.call_count, 1)
            a.toggle_wake()
            self.wait(a, lambda: not a.busy)
            self.assertFalse(a.wake)

    def test_stop_during_alarm(self):
        a = self.desktop()
        a.agenda.settings["음성 알림"] = True
        with patch.object(
            hud.voice, "speak", side_effect=lambda _, cancel: cancel.wait(4)
        ) as speak:
            a.events.put(("alarm", [agenda.make("임시", time.time())]))
            self.wait(a, lambda: speak.called)
            a.close()
            self.assertFalse(a.worker.is_alive())
            self.assertFalse(a.agenda.thread.is_alive())
