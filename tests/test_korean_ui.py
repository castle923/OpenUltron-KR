"""Goals 12 and 13. The chat view, plan board, orb states, keyboard use, dialogs.

All state is temporary and no test can launch a Windows application.
"""

import itertools
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

import win32gui
from PIL import ImageStat, ImageTk

from ultron import korean_chat as chat
from ultron import korean_hud as hud
from ultron.server import korean_config as cfg
from ultron.server import korean_context as kc
from ultron.server import korean_docs as docs
from ultron.server import korean_memory as memory
from ultron.server import korean_pc as pc
from ultron.server import korean_schedule as agenda
from ultron.server import korean_speaker as speaker

ANSWER = (
    "설계 마감일은 금요일입니다.\n[1] sample/계획서.txt · 1\n“설계 마감일은 금요일입니다.”"
    "\n\n담당자는 개발팀입니다.\n[2] sample/계획서.txt · 2\n“담당자는 개발팀입니다.”"
)
STATES = "paused idle hearing verifying thinking planning approval speaking error".split()


def luminance(colour):
    parts = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def clipped(root):
    """Widgets that reach outside their parent."""
    root.update()
    bad = []

    def walk(w):
        for c in w.winfo_children():
            if isinstance(c, (tk.Toplevel, tk.Menu)) or not c.winfo_ismapped():
                continue
            if (
                c.winfo_x() < 0
                or c.winfo_y() < 0
                or c.winfo_x() + c.winfo_width() > w.winfo_width()
                or c.winfo_y() + c.winfo_height() > w.winfo_height()
            ):
                bad.append(str(c))
            walk(c)

    walk(root)
    return bad


class UiTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.enterContext(patch.object(cfg, "FILE", self.d / "settings.json"))
        self.enterContext(patch.dict(cfg.OPTIONS, cfg.DEFAULTS))
        for mod, key, file in [
            (agenda, "STORE", "schedule.dpapi"),
            (speaker, "PROFILE", "speaker.dpapi"),
            (memory, "DB", "memory.sqlite3"),
            (docs, "INDEX", "docs.dpapi"),
        ]:
            self.enterContext(patch.object(mod, key, self.d / file))
        self.enterContext(patch.object(hud.settings, "begin"))  # no device checks
        self.a = self.desktop()

    def desktop(self):
        a = hud.Hud(tk.Tk())
        self.addCleanup(a.close)
        # The user's real clipboard is never read or replaced.
        self.clip = []
        self.enterContext(patch.object(a.root, "clipboard_clear", self.clip.clear))
        self.enterContext(patch.object(a.root, "clipboard_append", self.clip.append))
        a.root.update()
        a.read.set(False)
        return a

    def wait(self, fn, seconds=8):
        end = time.monotonic() + seconds
        while not fn() and time.monotonic() < end:
            self.a.root.update()
            time.sleep(0.01)
        self.a.root.update()
        self.assertTrue(fn())

    def focus(self, widget):
        """Tk delivers key events to the focused widget only."""
        widget.focus_force()
        self.wait(lambda: self.a.root.focus_get() is widget)
        return widget

    def answer(self, text, prompt="질문"):
        a = self.a
        a.line("나", prompt)
        a.answering = True
        a.line("울트론", text)
        a.answering = False
        return a.chat.order[-1]

    def tags(self, needle):
        t = self.a.log
        return t.tag_names(t.search(needle, "1.0", elide=True))

    def test_contrast(self):
        pairs = [
            ("text", "bg"), ("text", "panel"), ("text", "chat"), ("text", "mine"),
            ("text", "theirs"), ("text", "code"), ("accent", "bg"), ("accent", "theirs"),
            ("accent", "panel"), ("me", "mine"), ("dim", "theirs"), ("warn", "theirs"),
            ("bg", "accent"), ("btnfg", "button"), ("btnaccent", "button"), ("bg", "focus"),
        ]  # fmt: skip
        for theme, need in (("남색", 4.5), ("고대비", 7)):
            p = hud.THEMES[theme]
            self.assertEqual(p.keys(), hud.THEMES["남색"].keys())
            for fg, bg in pairs:
                with self.subTest(theme=theme, fg=fg, bg=bg):
                    self.assertGreaterEqual(contrast(p[fg], p[bg]), need)

    def test_bubbles_and_line_kinds(self):
        a = self.a
        self.answer(
            "계획입니다.\n- 항목 하나\n1. [상태 · 조회] CPU 확인\n```\nprint(1)\n```\n"
            "2단계 승인 대기 · 계산기 실행해 줘",
            "질문입니다",
        )
        self.assertIn("나말", self.tags("질문입니다"))
        self.assertNotIn("답말", self.tags("질문입니다"))
        self.assertIn("답말", self.tags("계획입니다"))
        self.assertIn("목록", self.tags("- 항목 하나"))
        self.assertIn("단계", self.tags("1. [상태"))
        self.assertIn("코드", self.tags("print(1)"))
        self.assertIn("승인", self.tags("2단계 승인 대기"))
        # The role is written out, not only coloured.
        text = a.log.get("1.0", "end")
        self.assertIn("나\n질문입니다", text)
        self.assertIn("울트론\n계획입니다", text)

    def test_sources_fold_and_actions(self):
        a = self.a
        i = self.answer(ANSWER, "마감일 찾아줘")
        t = a.log
        self.assertIn("숨김", self.tags("[1] sample"))
        self.assertIn("숨김", self.tags("“담당자는"))
        self.assertNotIn("숨김", self.tags("담당자는 개발팀"))
        self.assertIn("출처 2건 보기", t.get("1.0", "end"))
        a.chat.pick(i)
        a.chat.sources()
        self.assertNotIn("숨김", self.tags("[1] sample"))
        self.assertIn("출처 숨기기", t.get("1.0", "end"))
        a.chat.sources()
        self.assertIn("숨김", self.tags("[2] sample"))
        # An answer that tells the reader to compare the originals shows them.
        self.answer("자료마다 수치나 날짜가 다릅니다. 아래 원문을 비교하세요.\n\n" + ANSWER)
        self.assertEqual(len(t.tag_ranges("숨김")), 4)  # only the first answer's two
        long = "\n".join(f"{n}번째 줄입니다. 가나다라마바사 아자차카타파하." for n in range(40))
        i = self.answer(long)
        self.assertIn("접힘", self.tags("30번째 줄"))
        self.assertNotIn("접힘", self.tags("3번째 줄"))
        self.assertIn("30번째 줄", t.get("1.0", "end"))  # folded, not dropped
        a.chat.pick(i)
        a.chat.fold()
        self.assertNotIn("접힘", self.tags("30번째 줄"))
        self.assertIn("접기", t.get("1.0", "end"))
        a.chat.fold()
        self.assertIn("접힘", self.tags("30번째 줄"))
        self.assertEqual(a.chat.items[i][1], long)
        # One very long paragraph folds too.
        self.answer("가" * 2000)
        self.assertIn("펼치기", t.get(t.tag_ranges(f"m{a.chat.order[-1]}")[0], "end"))

    def test_copy_retry_by_key_and_click(self):
        a = self.a
        i = self.answer(ANSWER, "마감일 찾아줘")
        self.focus(a.log)
        a.chat.pick(i)
        with patch.object(a, "start") as start:
            a.log.event_generate("<Key-F2>")
            self.assertEqual(self.clip, [ANSWER])
            a.log.event_generate("<Key-F3>")
            start.assert_called_once_with("마감일 찾아줘")
            # A click on the word does the same.
            self.clip.clear()
            a.log.see("end")
            a.root.update()
            x, y, w, h = a.log.bbox(a.log.tag_ranges(f"lc{i}")[0])
            a.log.event_generate("<Motion>", x=x + 2, y=y + h // 2)
            a.log.event_generate("<Button-1>", x=x + 2, y=y + h // 2)
            self.assertEqual(self.clip, [ANSWER])
            # Lines that answer nothing, and hidden input, cannot be retried.
            a.line("울트론", "알림입니다")
            self.assertEqual(a.log.tag_ranges(f"lr{a.chat.order[-1]}"), ())
            self.answer("확인했습니다", chat.REDACTED)
            self.assertEqual(a.log.tag_ranges(f"lr{a.chat.order[-1]}"), ())
            a.chat.pick(a.chat.order[-1])
            a.chat.retry()
            start.assert_called_once()
        # Arrow keys move between messages.
        last = a.chat.order[-1]
        a.chat.pick(last)
        a.log.event_generate("<Key-Up>")
        self.assertEqual(a.chat.picked, a.chat.order[-2])
        a.log.event_generate("<Key-Down>")
        self.assertEqual(a.chat.picked, last)
        self.assertIn("선택", a.status.get())

    def test_scroll_stays_and_history_is_bounded(self):
        a = self.a
        for n in range(60):
            a.line("울트론", f"{n}번 답변입니다.\n둘째 줄입니다.")
        a.root.update()
        a.log.yview_moveto(0)
        a.root.update()
        top = a.log.index("@0,0")
        a.line("울트론", "읽는 동안 도착한 답변")
        a.root.update()
        self.assertEqual(a.log.index("@0,0"), top)
        a.line("나", "새 질문")
        a.root.update()
        self.assertEqual(a.log.yview()[1], 1.0)
        for n in range(chat.LIMIT + 10):
            self.answer(ANSWER, f"질문 {n}")
        self.assertLessEqual(len(a.chat.order), chat.LIMIT)
        self.assertEqual(len(a.chat.items), len(a.chat.order))
        self.assertNotIn("0번 답변입니다.", a.log.get("1.0", "end"))
        names = [n for n in a.log.tag_names() if n[0] in "msfl" and n[-1].isdigit()]
        self.assertLessEqual(len(names), 7 * chat.LIMIT)
        self.assertEqual(a.log.tag_ranges("m1"), ())

    def test_orb_states(self):
        a = self.a
        seen = {}
        for state in STATES:
            a.display(state, state)
            self.wait(lambda: a.orb.index >= 1)
            frames = a.orb.frames[state]
            self.assertEqual(len(frames) > 1, state != "paused")
            image = ImageTk.getimage(frames[0])
            seen[state] = ImageStat.Stat(image.convert("RGB"), image.getchannel("A")).mean
            self.assertEqual(a.orb.label["text"], state)  # the state in words
        for (s1, c1), (s2, c2) in itertools.combinations(seen.items(), 2):
            with self.subTest(pair=(s1, s2)):
                self.assertGreater(sum((x - y) ** 2 for x, y in zip(c1, c2)) ** 0.5, 12)
        # Reduced motion: one still frame per state and no timer left running.
        cfg.OPTIONS["motion"] = False
        hud.settings.apply(a)
        for state in STATES:
            a.display(state, state)
            self.assertEqual(len(a.orb.frames[state]), 1)
            self.assertIsNone(a.orb.timer)

    def test_plan_board(self):
        a = self.a
        self.assertFalse(a.board.frame.winfo_ismapped())

        def buttons():
            return {
                w["text"]: w
                for row in a.board.frame.winfo_children()
                for w in row.winfo_children()
                if isinstance(w, tk.Button)
            }

        def rows():
            return " ".join(
                w["text"]
                for row in a.board.frame.winfo_children()
                for w in row.winfo_children()
                if isinstance(w, tk.Label)
            )

        with (
            patch.object(pc, "select_tool", return_value=("open_app", "calculator")),
            patch.object(
                pc, "launch", return_value="계산기 창이 열린 것을 확인했습니다."
            ) as launch,
        ):
            for approve in (True, False):
                a.start("계산기 실행해 줘")
                self.wait(lambda: not a.busy and a.pc.request)
                steps = [
                    kc.Step(1, "상태", "CPU 사용률 알려줘", (), "조회", kc.DONE),
                    kc.Step(2, "실행", "계산기 실행해 줘", (), "승인 필요", kc.WAIT),
                ]
                a.context.plan = kc.Plan("계획", steps, time.time(), ticket=a.pc.request)
                self.wait(a.board.frame.winfo_ismapped)
                self.assertIn("2단계 중 1단계 완료", rows())
                self.assertIn("● 완료 · CPU 사용률 알려줘", rows())
                self.assertIn("! 승인 대기 · 계산기 실행해 줘", rows())
                self.assertEqual(set(buttons()), {"전체 취소", "승인", "취소"})
                launch.assert_not_called()
                ticket = a.pc.request
                buttons()["승인" if approve else "취소"].invoke()
                a.decide(ticket, "승인")  # a second click on a spent request
                self.wait(lambda: not a.busy and not a.context.plan)
                self.assertEqual(launch.call_count, approve)
                self.assertIn("● 완료" if approve else "■ 취소", rows().split("2. ")[1])
                self.assertEqual(set(buttons()), {"닫기"})  # the result stays visible
                launch.reset_mock()
            # The whole plan can be cancelled from the board.
            a.start("계산기 실행해 줘")
            self.wait(lambda: not a.busy and a.pc.request)
            steps = [kc.Step(1, "실행", "계산기 실행해 줘", (), "승인 필요", kc.WAIT)]
            a.context.plan = kc.Plan("계획", steps, time.time(), ticket=a.pc.request)
            self.wait(lambda: "전체 취소" in buttons())
            buttons()["전체 취소"].invoke()
            self.wait(lambda: not a.context.plan and "닫기" in buttons())
            self.assertIsNone(a.pc.request)
            launch.assert_not_called()
            buttons()["닫기"].invoke()
            self.assertFalse(a.board.frame.winfo_ismapped())

    def test_keyboard_only(self):
        a = self.a
        e = self.focus(a.entry)
        e.event_generate("<F1>")
        self.assertIn("Ctrl+M 말하기", a.log.get("1.0", "end"))
        e.event_generate("<F6>")
        self.assertIs(a.root.focus_get(), a.log)
        a.log.event_generate("<F6>")
        self.assertIs(a.root.focus_get(), e)
        a.log.event_generate("<Control-l>")
        self.assertIs(a.root.focus_get(), e)
        size = cfg.OPTIONS["font"]
        e.event_generate("<Control-plus>")
        e.event_generate("<Control-equal>")
        self.assertEqual(cfg.OPTIONS["font"], size + 2)
        self.assertEqual(a.fonts[0].cget("size"), size + 2)
        e.event_generate("<Control-minus>")
        self.assertEqual(cfg.OPTIONS["font"], size + 1)
        e.event_generate("<Control-Key-0>")
        self.assertEqual(cfg.OPTIONS["font"], cfg.DEFAULTS["font"])
        for _ in range(30):
            e.event_generate("<Control-plus>")
        self.assertEqual(cfg.OPTIONS["font"], cfg.LIMITS["font"][1])
        e.event_generate("<Control-Key-0>")
        with patch.object(a, "start") as start:
            e.event_generate("<Control-r>")
            start.assert_called_once_with("다시 해줘")
            e.event_generate("<Control-m>")
            self.assertEqual(start.call_args.args, (None,))
        a.context.last = ("직전 답변", "직전 답변")
        e.event_generate("<Control-Shift-C>")
        self.assertEqual(self.clip, ["직전 답변"])
        e.event_generate("<Control-comma>")
        self.assertIsInstance(a.dialog, hud.settings.Settings)
        a.dialog.close()
        # Every control can be reached with Tab and pressed with Enter.
        controls = [w for w, _ in a.skins if isinstance(w, (tk.Button, tk.Checkbutton))]
        self.assertGreaterEqual(len(controls), 15)
        for w in [*controls, a.entry, a.log]:
            self.assertNotEqual(str(w.cget("takefocus")), "0")
        with patch.object(a, "start") as start:
            a.entry.insert(0, "안녕")
            self.focus(a.send).event_generate("<Return>")
            start.assert_called_once_with("안녕")
        # Focus is shown by swapping the colours, and undone on leaving.
        p = a.colors
        self.focus(a.mic)
        self.assertEqual((a.mic["bg"], a.mic["fg"]), (p["focus"], p["bg"]))
        self.focus(a.entry)
        self.assertEqual((a.mic["bg"], a.mic["fg"]), (p["button"], p["btnaccent"]))
        self.assertEqual(int(a.entry["highlightthickness"]), 2)
        self.assertEqual(a.entry["highlightcolor"], p["focus"])

    def test_theme_font_and_layout(self):
        a = self.a
        for theme, font in (("고대비", 11), ("남색", 20), ("고대비", 20), ("남색", 9)):
            cfg.OPTIONS.update(theme=theme, font=font)
            a.restyle()
            a.root.update()
            p = hud.THEMES[theme]
            with self.subTest(theme=theme, font=font):
                for widget, roles in a.skins:
                    for option, role in roles.items():
                        self.assertEqual(str(widget.cget(option)), p[role])
                self.assertEqual(a.log["bg"], p["chat"])
                self.assertGreaterEqual(a.root.winfo_width(), a.root.winfo_reqwidth())
                self.assertEqual(clipped(a.root), [])
        # Screen scale: the same layout at 125, 150 and 200 %.
        base = float(a.root.tk.call("tk", "scaling"))
        self.addCleanup(a.root.tk.call, "tk", "scaling", base)
        for scale in (1.25, 1.5, 2):
            a.root.tk.call("tk", "scaling", base * scale)
            cfg.OPTIONS["font"] = 11
            a.restyle()
            with self.subTest(scale=scale):
                self.assertEqual(clipped(a.root), [])
                self.assertGreaterEqual(a.root.winfo_width(), a.root.winfo_reqwidth())

    def test_names_for_screen_readers(self):
        a = self.a
        a.display("paused", "마이크 꺼짐")
        for widget, name in [
            (a.send, "보내기 버튼"),
            (a.mic, "●  말하기 버튼"),
            (a.entry, "질문 입력란"),
            (a.log, "대화 기록"),
            (a.settings_button, "설정 버튼"),
            (a.orb.label, "마이크 꺼짐"),
        ]:
            self.assertEqual(win32gui.GetWindowText(widget.winfo_id()), name)
        a.display("hearing", "듣는 중")
        self.assertEqual(win32gui.GetWindowText(a.orb.label.winfo_id()), "듣는 중")

    def test_first_run_guide_and_remembered_window(self):
        a = self.a
        self.assertIn("이렇게 물어보세요", a.log.get("1.0", "end"))  # the empty state
        self.assertNotIn("처음 사용하시네요", a.log.get("1.0", "end"))
        a.initialize()
        self.assertIn("처음 사용하시네요", a.log.get("1.0", "end"))
        self.assertFalse(cfg.FILE.exists())
        a.root.geometry("900x620+140+90")
        a.root.update()
        cfg.OPTIONS["font"] = 13
        a.close()
        self.assertTrue(cfg.FILE.exists())
        self.assertFalse(cfg.load())
        self.assertEqual(cfg.OPTIONS["window"], "900x620+140+90")
        b = self.a = self.desktop()
        b.initialize()
        b.root.update()
        self.assertNotIn("처음 사용하시네요", b.log.get("1.0", "end"))
        self.assertEqual(b.root.geometry(), "900x620+140+90")
        self.assertEqual(b.fonts[0].cget("size"), 13)

    def test_window_is_not_saved_without_initialize(self):
        self.a.close()
        self.assertFalse(cfg.FILE.exists())

    def test_error_names_a_way_out(self):
        a = self.a
        a.read.set(True)
        with (
            patch.object(hud, "reply", return_value=("안녕하세요", False)),
            patch.object(hud.voice, "speak", side_effect=OSError),
        ):
            a.start("안녕")
            self.wait(lambda: not a.busy)
        text = a.log.get("1.0", "end")
        self.assertIn("오류 · 음성 출력 실패", text)
        self.assertIn("해결 방법 · ", text)
        self.assertIn("‘답변 읽기’를 끄세요", text)
        self.assertEqual(a.orb.state, "error")

    def test_options(self):
        self.assertTrue(cfg.validate({})["motion"])
        self.assertEqual(cfg.validate({"font": 20, "motion": False})["font"], 20)
        for bad in ({"font": 21}, {"motion": 1}, {"theme": "분홍"}):
            with self.assertRaises(ValueError):
                cfg.validate(bad)

    # Goal 13

    def dialogs(self):
        a = self.a
        for show in (
            a.open_settings,
            a.open_schedule,
            lambda: a.manage_voice(hud.DocumentDialog),
            a.manage_memory,
            a.manage_voice,
        ):
            show()
            self.wait(lambda: a.dialog)
            yield a.dialog.win
            a.dialog.close()
            self.wait(lambda: not a.dialog)

    def test_new_answer_notice(self):
        a = self.a
        more = a.chat.more
        for n in range(60):
            a.line("울트론", f"{n}번 답변입니다.\n둘째 줄입니다.")
        a.root.update()
        self.assertFalse(more.place_info())  # at the end: nothing to announce
        a.log.yview_moveto(0)
        a.root.update()
        a.line("울트론", "읽는 동안 도착한 답변")
        a.root.update()
        self.assertTrue(more.place_info())
        self.assertLess(a.log.yview()[1], 1)
        self.focus(a.log).event_generate("<End>")
        a.root.update()
        self.assertEqual(a.log.yview()[1], 1.0)
        self.assertFalse(more.place_info())
        self.assertEqual(a.chat.picked, a.chat.order[-1])
        a.log.yview_moveto(0)
        a.line("울트론", "또 도착한 답변")
        a.root.update()
        more.invoke()
        a.root.update()
        self.assertFalse(more.place_info())

    def test_dialogs_follow_the_theme(self):
        a = self.a
        cfg.OPTIONS["theme"] = "고대비"
        a.restyle()
        p = a.colors
        style = hud.access.ttk.Style(a.root)
        self.assertEqual(style.theme_use(), "clam")
        self.assertEqual(style.lookup("TButton", "background", ["focus"]), p["focus"])
        self.assertEqual(style.lookup("TButton", "foreground", ["focus"]), p["bg"])
        self.assertEqual(style.lookup("TEntry", "bordercolor", ["focus"]), p["focus"])
        self.assertGreaterEqual(
            contrast(style.lookup("TLabel", "foreground"), style.lookup("TLabel", "background")), 7
        )
        self.assertGreaterEqual(
            contrast(style.lookup("TButton", "foreground"), style.lookup("TButton", "background")), 7
        )
        seen = 0
        for win in self.dialogs():

            def walk(w):
                nonlocal seen
                for c in w.winfo_children():
                    kind = c.winfo_class()
                    if kind in hud.access.PLAIN and c.winfo_ismapped():
                        seen += 1
                        bg = str(c.cget("bg"))
                        with self.subTest(dialog=win.title(), widget=str(c)):
                            self.assertFalse(bg.startswith("System"))
                            self.assertNotIn(bg, ("#0b1320", "#142336"))
                            if "fg" in c.keys():
                                self.assertGreaterEqual(contrast(str(c.cget("fg")), bg), 7)
                            if kind in ("Entry", "Text", "Listbox"):
                                self.assertEqual(str(c.cget("highlightcolor")), p["focus"])
                                self.assertEqual(int(str(c.cget("highlightthickness"))), 2)
                    walk(c)

            self.assertEqual(str(win.cget("bg")), p["bg"])
            walk(win)
        self.assertGreater(seen, 20)
        cfg.OPTIONS["theme"] = "남색"
        a.restyle()
        self.assertEqual(style.lookup("TButton", "background", ["focus"]), a.colors["focus"])

    def test_focus_is_reported_with_a_name(self):
        a = self.a
        self.answer("서울입니다.")
        said = lambda: win32gui.GetWindowText(a.root.winfo_id())
        title = a.root.title()
        self.assertEqual(said(), "새 답변 서울입니다.")  # a new answer is announced
        a.audio_enabled = True  # ...unless it is read aloud anyway
        a.line("울트론", "두 번째")
        self.assertEqual(said(), "새 답변 서울입니다.")
        a.audio_enabled = False
        a.aloud = True  # ...or the question came by voice
        a.line("울트론", "셋째")
        self.assertEqual(said(), "새 답변 서울입니다.")
        a.aloud = False
        self.focus(a.send)
        self.assertEqual(said(), "보내기 버튼")
        a.entry.insert(0, "안녕")
        self.focus(a.entry)
        self.assertEqual(said(), "질문 입력란 안녕")
        a.entry.delete(0, "end")
        self.focus(a.log)
        self.assertEqual(said(), "대화 기록 울트론 셋째")
        a.log.event_generate("<Up>")
        self.assertEqual(said(), "대화 기록 울트론 두 번째")
        self.assertEqual(a.root.title(), title)  # the title bar is another window
        self.assertEqual(win32gui.GetWindowText(a.send.winfo_id()), "보내기 버튼")
        a.open_settings()
        self.wait(lambda: a.dialog)
        win = a.dialog.win
        names, w = [], win
        for _ in range(12):
            w = w.tk_focusNext()
            names.append(hud.access.describe(w))
        self.assertIn("화면 · 접근성 탭", names)
        self.assertIn("색상 테마 선택 상자 남색", names)
        self.assertIn("글자 크기(9~20) 숫자 입력란 11", names)
        self.assertIn("위젯 움직임 확인란 선택됨", names)
        self.assertIn("X 버튼으로 트레이에 숨기기 확인란 선택 안 됨", names)
        self.assertIn("설정 저장 버튼", names)
        w = win.tk_focusNext()
        w.focus_force()
        self.wait(lambda: win.focus_get() is w)
        self.assertEqual(win32gui.GetWindowText(win.winfo_id()), "화면 · 접근성 탭")
        a.dialog.close()

    def test_settings_fit_a_small_screen(self):
        a = self.a
        with patch.object(tk.Toplevel, "winfo_screenheight", return_value=420):
            a.open_settings()
            self.wait(lambda: a.dialog and a.dialog.win.winfo_viewable())
        win = a.dialog.win
        win.update()
        bottom = lambda: win.winfo_rooty() + win.winfo_height()
        self.assertLessEqual(win.winfo_height(), 420)
        save = a.dialog.save
        self.assertTrue(save.winfo_ismapped())
        self.assertLessEqual(save.winfo_rooty() + save.winfo_height(), bottom())
        tabs = w = win.tk_focusNext()
        bottom = lambda: tabs.winfo_rooty() + tabs.winfo_height()
        below = 0
        while (w := w.tk_focusNext()) is not save:  # Tab scrolls a control into view
            below += w.winfo_rooty() + w.winfo_height() > bottom()
            self.focus(w)
            self.assertGreaterEqual(w.winfo_rooty(), tabs.winfo_rooty(), str(w))
            self.assertLessEqual(w.winfo_rooty() + w.winfo_height(), bottom(), str(w))
        self.assertTrue(below)  # the page really was taller than the window
        a.dialog.close()

    def test_dialogs_keep_their_buttons_on_a_small_screen(self):
        self.enterContext(
            patch.object(tk.Toplevel, "winfo_screenheight", return_value=520)
        )
        for win in self.dialogs():
            win.update()
            self.assertLessEqual(win.winfo_height(), 430, win.title())
            queue, buttons = [win], []
            for w in queue:
                if w.winfo_class() != "Canvas":  # a scrolling page shows what it can
                    queue += [c for c in w.winfo_children() if c.winfo_manager()]
                if w.winfo_class() in ("Button", "TButton"):
                    buttons.append(w)
            self.assertTrue(buttons)
            for b in buttons:
                self.assertTrue(b.winfo_viewable(), f"{win.title()} {b.cget('text')}")
                self.assertGreater(b.winfo_height(), 15, f"{win.title()} {b.cget('text')}")
            cut = [c for c in clipped(win) if "canvas" not in c]  # that one scrolls
            self.assertEqual(cut, [], win.title())

    def test_letter_shortcuts_survive_the_korean_keyboard(self):
        a = self.a
        imm = hud.ctypes.windll.imm32
        imm.ImmGetContext.restype = hud.ctypes.c_void_p
        active = lambda: bool(imm.ImmGetContext(hud.ctypes.c_void_p(a.root.winfo_id())))
        self.focus(a.entry)
        if not active():
            self.skipTest("이 PC에는 입력기가 없습니다.")
        self.focus(a.log)
        self.assertFalse(active())  # c, r and s arrive as letters
        self.focus(a.entry)
        self.assertTrue(active())  # Hangul can be typed again

    def test_display_scale(self):
        self.a.close()
        root = tk.Tk()
        base = float(root.tk.call("tk", "scaling"))

        def reset():  # the scale belongs to the display, not to one Tk root
            r = tk.Tk()
            r.tk.call("tk", "scaling", base)
            r.destroy()

        self.addCleanup(reset)
        # Twice the size needs a large screen; a small one is tested at 125 %.
        k = 2 if root.winfo_screenwidth() >= 1400 else 1.25
        root.tk.call("tk", "scaling", base * k)
        self.a = a = hud.Hud(root)
        self.addCleanup(a.close)
        a.read.set(False)
        a.root.update()
        self.assertAlmostEqual(a.scale, k, places=1)
        self.assertAlmostEqual(a.orb.size, 104 * k, delta=1)
        self.assertGreaterEqual(a.orb.win.winfo_width(), 144 * k - 1)
        self.assertGreaterEqual(a.root.winfo_width(), 650 * k)
        self.assertEqual(clipped(a.root), [])
        a.display("thinking", "답변 준비 중")
        self.wait(lambda: "thinking" in a.orb.frames)
        self.assertEqual(
            ImageTk.getimage(a.orb.frames["thinking"][0]).size, (a.orb.size,) * 2
        )
        a.open_schedule()
        self.wait(lambda: a.dialog)
        self.assertAlmostEqual(
            int(str(a.dialog.info.cget("wraplength"))), 660 * k, delta=1
        )
        self.assertEqual(clipped(a.dialog.win), [])
        a.dialog.close()


if __name__ == "__main__":
    unittest.main()
