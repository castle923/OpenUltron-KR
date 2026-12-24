import tempfile
import time
import unittest
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from ultron.server import korean_schedule as s

BASE = datetime(2026, 12, 16, 10).timestamp()
CASES = [
    ("내일 오후 3시에 회의 있다고 알려 줘.", 17, 15, 0),
    ("오늘 저녁 7시에 운동할 시간이라고 알려 줘.", 16, 19, 0),
    ("다음 주 월요일 오전 10시에 회의 등록해 줘.", 21, 10, 0),
    ("이번 주 금요일 오후 5시에 보고서 제출 일정 등록해 줘.", 18, 17, 0),
    ("12월 25일 오후 2시에 약속이 있다고 기억해 줘.", 25, 14, 0),
    ("매일 오전 8시에 오늘 일정을 알려 줘.", 17, 8, 0),
    ("매주 월요일 오전 9시에 주간 회의 알려 줘.", 21, 9, 0),
    ("평일 오후 6시에 퇴근 준비 알려 줘.", 16, 18, 0),
    ("매달 마지막 날 오전 10시에 정산하라고 알려 줘.", 31, 10, 0),
    ("주말 아침 여덟 시 반 알림", 19, 8, 30),
    ("내일 오전 12시 알람", 17, 0, 0),
    ("모레 오후 12시 알림", 18, 12, 0),
    ("모레 자정에 알람", 18, 0, 0),
    ("오늘 정오에 알림", 16, 12, 0),
    ("오늘 점심 한 시에 약속 알려줘", 16, 13, 0),
    ("내일 밤 열 시 반 알림", 17, 22, 30),
    ("오늘 14:32 알림", 16, 14, 32),
    ("매월 31일 18시 알림", 31, 18, 0),
    ("매일 오전 열한 시에 시스템 상태 알려줘", 16, 11, 0),
    ("이번 주 일요일 아침 7시 20분에 알림", 20, 7, 20),
    ("내일 오후 3시 회의 30분 전에 알려줘", 17, 15, 0),
    ("월말 오후 세 시에 정산 알려줘", 31, 15, 0),
]
CASES += [
    (f"다음 주 {day}요일 오후 4시 알림", 21 + i, 16, 0)
    for i, day in enumerate("월화수목금토일")
]
COMMANDS = [(cmd, datetime(2026, 12, d, h, m).timestamp()) for cmd, d, h, m in CASES]
COMMANDS += [
    ("다음 달 1일 오전 9시에 월간 계획 알려 줘.", datetime(2027, 1, 1, 9).timestamp()),
    ("2028년 2월 29일 오전 8시 알림", datetime(2028, 2, 29, 8).timestamp()),
    ("2027년 1월 1일 자정 알림", datetime(2027, 1, 1).timestamp()),
]
COMMANDS += [
    (cmd, BASE + seconds)
    for cmd, seconds in [
        ("10분 뒤에 알려 줘.", 600),
        ("30분 후에 세탁기 확인하라고 알려 줘.", 1800),
        ("두 시간 뒤에 작업 진행 상황 확인하라고 알려 줘.", 7200),
        ("5분 타이머 시작해 줘.", 300),
        ("라면 타이머 3분 맞춰 줘.", 180),
        ("25분 집중 타이머 시작해 줘.", 1500),
        ("10초 후에 알림", 10),
        ("30초 뒤에 알려줘", 30),
        ("1분 타이머", 60),
        ("한 시간 후에 알려줘", 3600),
        ("두 시간 반 뒤에 알려줘", 9000),
        ("2시간 30분 뒤에 알림", 9000),
        ("15시간 타이머", 54000),
        ("세 시간 뒤에 알려줘", 10800),
        ("네 시간 후에 알림", 14400),
        ("다섯 분 타이머", 300),
        ("90초 타이머", 90),
        ("한 시간 반 후에 알려줘", 5400),
        ("1분 10초 타이머", 70),
        ("열두 시간 뒤에 알려줘", 43200),
    ]
]


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.a = s.Agenda(Path(tmp.name) / "test.dpapi")
        self.now = time.time()

    def accept(self):
        t = self.a.pending
        self.assertTrue(self.a.decide(t, True))
        self.assertFalse(self.a.decide(t, True))
        return self.a.apply(self.a.jobs.get_nowait())

    def test_commands(self):
        for cmd, expected in COMMANDS:
            with self.subTest(cmd=cmd):
                self.assertTrue(s.matches(cmd))
                self.assertEqual(s.parse(cmd, BASE).start, expected)
                with (
                    patch.object(time, "time", return_value=BASE),
                    patch.object(s, "intent", return_value=("기타", "")),
                ):
                    self.a.handle(cmd, BASE)
                    self.assertEqual(self.a.pending.new.start, expected)
                    self.assertFalse(self.a.rows)

    def test_bad_input(self):
        for cmd in [
            "오늘 오전 8시",
            "내일 3시",
            "2027년 2월 29일 정오",
            "4월 31일 정오",
            "0초 타이머",
            "다음 주 정오",
            "매달 마지막 날에 정산하라고 알려 줘.",
            "내일 오전 13시",
        ]:
            with self.assertRaises(ValueError, msg=cmd):
                s.parse(cmd, BASE)

    def test_encryption_restart_damage(self):
        a = self.a
        r = s.make("가상회의", self.now + 60)
        a.propose("등록", new=r)
        self.assertFalse(a.path.exists())
        self.accept()
        self.assertNotIn(r.title.encode(), a.path.read_bytes())
        self.assertEqual(s.Agenda(a.path).rows[r.id], r)
        a.path.write_bytes(b"damage")
        b = s.Agenda(a.path)
        self.assertTrue(b.error)
        with self.assertRaises(ValueError):
            b.save({})
        self.assertEqual(b.path.read_bytes(), b"damage")

    def test_approval(self):
        a = self.a
        r = s.make("A", self.now + 300)
        a.propose("등록", new=r)
        old = a.pending
        a.propose("등록", new=r)
        self.assertFalse(a.decide(old, True))
        with patch.object(time, "monotonic", return_value=a.pending.deadline):
            self.assertFalse(a.decide(a.pending, True))
        self.assertFalse(a.rows)
        a.propose("등록", new=r)
        self.accept()
        a.propose("등록", new=replace(r, id="other"))
        self.assertIsNone(a.pending)
        a.handle("모든 일정을 삭제해 줘.", self.now)
        self.assertFalse(a.decide(a.pending, False))
        self.assertTrue(a.rows)
        a.handle("모든 일정을 삭제해 줘.", self.now)
        self.accept()
        self.assertFalse(a.rows)

    def test_no_question(self):
        with patch.dict(s.OPTIONS, approve=True):
            self.assertIn("적용", self.a.propose("등록", new=s.make("A", self.now + 300)))
            self.assertIsNone(self.a.pending)
            self.a.apply(self.a.jobs.get_nowait())
            self.assertTrue(self.a.rows)

    def test_timer_controls(self):
        a = self.a
        a.handle("라면 타이머 30초 맞춰 줘", self.now)
        self.assertEqual(a.pending.new.title, "라면")
        self.accept()
        a.handle("타이머 잠시 멈춰 줘.", self.now)
        self.accept()
        self.assertFalse(a.tick(self.now + 400, time.monotonic() + 400)[0])
        a.handle("다시 시작해 줘.", self.now)
        self.accept()
        self.assertIn("남은 시간", a.handle("타이머 얼마나 남았어?", self.now))
        a.handle("라면 타이머 취소해 줘.", self.now)
        self.accept()
        self.assertFalse(a.rows)

    def test_clock_jump(self):
        a = self.a
        r = s.make("T", self.now + 60, seconds=60)
        a.save({r.id: r})
        a.reset_deadlines(self.now, 100)
        self.assertFalse(a.tick(self.now + 3600, 110)[0])
        self.assertEqual(len(a.tick(self.now + 3650, 160)[0]), 1)
        self.assertFalse(s.Agenda(a.path).tick(self.now + 4000, 200)[0])

    def test_missed(self):
        a = self.a
        r = s.make("R", BASE, rule="매일")
        a.save({r.id: r})
        b = s.Agenda(a.path)
        now = BASE + 86400 * 1100 + 10
        self.assertTrue(b.tick(now, 0)[0][0].missed)
        self.assertEqual(b.rows[r.id].start, BASE + 86400 * 1101)
        self.assertFalse(s.Agenda(a.path).tick(now, 1)[0])

    def test_months(self):
        for rule, expected in [("월말", 29), ("매월", 31)]:
            d = s.following(datetime(2028, 1, 31), rule, 31)
            self.assertEqual(d, datetime(2028, 2 if expected == 29 else 3, expected))
        for rule, days in [("매일", 1), ("평일", 3), ("주말", 1), ("매주", 7)]:
            r = s.make("X", BASE + 2 * 86400, rule=rule, count=2)
            n = s.advance(r, r.start)
            self.assertEqual(n.start, r.start + days * 86400)
            self.assertFalse(s.advance(n, n.start).active)
            self.assertFalse(s.advance(replace(r, until=r.start + 100), r.start).active)

    def test_document(self):
        a = self.a
        a.from_document("2099년 2월 1일 정오", self.now)
        self.assertIsNone(a.pending)
        a.from_document(
            "[1] 회의록 · 2줄\n“2099년 2월 1일 오후 3시 메모장 실행”", self.now
        )
        self.assertEqual(a.pending.new.task, "알림")
        self.assertIn("회의록", a.pending.new.origin)
        self.assertFalse(a.rows)

    def test_update_and_snooze(self):
        a = self.a
        a.propose("등록", new=s.parse("내일 오후 3시 회의", self.now))
        self.accept()
        for cmd in [
            "내일 회의를 오후 4시로 변경해 줘.",
            "다음 회의 30분 전에 알려 줘.",
        ]:
            a.handle(cmd, self.now)
            self.accept()
        r = a.rows[a.last_id]
        self.assertEqual(datetime.fromtimestamp(r.due).strftime("%H:%M"), "15:30")
        for delay in [5, 10]:
            a.propose(f"{delay}분", a.tick(r.due, 0)[0])
            self.accept()
            r = a.rows[r.id]
            self.assertAlmostEqual(r.snooze, time.time() + delay * 60, delta=1)
            r = replace(r, start=r.snooze, advance=0)
        self.assertEqual(len(a.tick(r.start, 0)[0]), 1)
        self.assertFalse(a.tick(r.start, 0)[0])

    def test_suppressed_and_named(self):
        a = self.a
        a.handle("집중 타이머 30초 맞춰 줘", self.now)
        self.accept()
        a.handle("라면 타이머 취소해줘", self.now)
        self.assertIsNone(a.pending)
        a.propose("방해 금지")
        self.accept()
        deadline = a.deadlines[a.last_id]
        self.assertFalse(a.tick(self.now + 29.99, deadline - 0.01)[0])
        self.assertTrue(a.tick(self.now + 30, deadline)[0][0].missed)
        self.assertTrue(s.Agenda(a.path).settings["방해 금지"])

    def test_duplicate_queue_and_failure(self):
        a = self.a
        for _ in range(2):
            a.handle("30초 타이머", self.now)
            self.assertTrue(a.decide(a.pending, True))
        for _ in range(2):
            a.apply(a.jobs.get_nowait())
        self.assertEqual(len(a.rows), 1)
        with (
            patch.object(s.os, "replace", side_effect=PermissionError),
            self.assertRaises(PermissionError),
        ):
            a.save({})
        self.assertEqual(a.rows, s.Agenda(a.path).rows)

    def test_voice_and_pc_isolation(self):
        import tkinter as tk

        from ultron.korean_hud import Hud
        from ultron.server import korean_docs as docs
        from ultron.server import korean_memory as mem
        from ultron.server import korean_pc as pc
        from ultron.server import korean_speaker as sp
        from ultron.server import korean_voice as voice

        d = self.a.path.parent
        with (
            patch.object(s, "STORE", self.a.path),
            patch.object(mem, "DB", d / "mem.db"),
            patch.object(docs, "INDEX", d / "docs.dpapi"),
            patch.object(sp, "PROFILE", d / "speaker.dpapi"),
            patch.object(voice, "speak") as tts,
            patch.object(pc, "launch") as launch,
        ):
            a = Hud(tk.Tk())
            try:
                a.root.update()
                a.ticket = None
                cmd = "30초 타이머 시작해 줘"
                with patch.object(voice, "listen", return_value=cmd):
                    a.process(None, False)
                    self.assertIsNone(a.agenda.pending)
                    a.last_spoken = cmd
                    with patch.object(a.profile, "verify"):
                        a.process(None, False)
                        self.assertIsNone(a.agenda.pending)
                a.ticket = a.pc.request = pc.Request("notepad", time.monotonic() + 30)
                a.process(cmd, False)
                self.assertIsNone(a.pc.request)
                self.assertIsNone(a.agenda.pending)
                launch.assert_not_called()
                a.notifications.spoken = "일정 알림"
                a.busy = True
                tts.reset_mock()
                self.assertFalse(a.notifications.play())
                tts.assert_not_called()
                a.busy = False
                a.notifications.close()
                with patch.object(a.menu, "tk_popup"):
                    a.popup(0, 0)
                    a.menu.invoke("일정 관리")
                self.assertIsNotNone(a.dialog)
                a.dialog.close()
            finally:
                a.close()
            self.assertFalse(a.agenda.thread.is_alive())
