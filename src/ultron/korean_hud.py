"""Korean, local-only desktop window for OpenUltron."""

import ctypes
import os
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from multiprocessing.connection import Listener
from pathlib import Path
from tkinter import font as tkfont

import win32api
import win32event
import win32gui

from ultron import korean_settings as settings
from ultron.korean_agenda import Notifications, ScheduleDialog
from ultron import korean_access as access
from ultron.korean_chat import Board, Chat, ring
from ultron.korean_desktop import Orb, Tray
from ultron.korean_documents import DocumentDialog
from ultron.korean_enrollment import SpeakerDialog
from ultron.korean_memories import MemoryDialog
from ultron.server import korean_config as cfg
from ultron.server import korean_context as context
from ultron.server import korean_schedule as schedule
from ultron.server import korean_voice as voice
from ultron.server.korean import answer
from ultron.server.korean_docs import DOC, Library
from ultron.server.korean_memory import SECRET, Memory, compact, respond
from ultron.server.korean_pc import APPS, Request, Session
from ultron.server.korean_speaker import Profile, Rejected


def reply(_session, messages):
    return answer(messages), False


def route(text):
    q = compact(text)
    if SECRET.search(q):
        return "보호"
    if re.search("열지마|켜지마|실행하지마|삭제하지마|등록하지마", q):
        return "거절"
    if q in {"저장승인", "삭제승인", "실행승인", "설정승인", "일정승인"}:
        return "승인확인"
    if re.fullmatch(
        r"(?:통합)?설정(?:화면|창)?(?:열어줘|보여줘|열기)|환경진단|진단화면열어줘", q
    ):
        return "설정"
    if re.search(
        r"(?:일정|알림|타이머|기억|실행|저장).*(?:하지마|하지말|말아줘|안해)", q
    ):
        return "거절"
    if re.search(
        r"(?:일정|타이머|기억|프로그램|파일|계산기|메모장|크롬|작업관리자).*(?:뜻|란뭐|무슨뜻|방법을설명|영어로번역|예문)",
        q,
    ):
        return "대화"
    doc = DOC.search(q) and not re.search("파일탐색기|프로그램실행", q)
    if schedule.matches(text) and (
        not doc or schedule.CLOCK.search(text) or schedule.DURATION.search(text)
    ):
        return "일정"
    if doc:
        return "문서"
    return "기본"


THEMES = {
    "남색": dict(
        bg="#0b1320",
        panel="#142336",
        chat="#101b2c",
        text="#edf4ff",
        accent="#64e5ce",
        me="#a4b9ff",
        mine="#243a63",
        theirs="#1b2d45",
        dim="#b5c4da",
        warn="#ffd166",
        code="#0a1220",
        focus="#ffd166",
        edge="#0b1320",
        button="#142336",
        btnfg="#edf4ff",
        btnaccent="#64e5ce",
    ),
    "고대비": dict(
        bg="#000000",
        panel="#000000",
        chat="#000000",
        text="#ffffff",
        accent="#ffff00",
        me="#00ffff",
        mine="#002b36",
        theirs="#1c1c1c",
        dim="#ffffff",
        warn="#ffff00",
        code="#000000",
        focus="#00ffff",
        edge="#ffffff",
        button="#ffffff",
        btnfg="#000000",
        btnaccent="#000000",
    ),
}
FONTS = (
    ("KR", "Malgun Gothic", "normal"),
    ("KRBold", "Malgun Gothic", "bold"),
    ("KRSmall", "Malgun Gothic", "normal"),
    ("KRMono", "Consolas", "normal"),
    ("KRTitle", "Segoe UI", "bold"),
)
GREETING = (
    "안녕하세요. 무엇을 도와드릴까요?\n"
    "이렇게 물어보세요.\n"
    "- 지금 GPU 메모리 얼마나 남았어?\n"
    "- 내일 오후 3시에 회의 등록해줘\n"
    "- 계산기를 열고 메모리 상태를 알려줘\n"
    "F1을 누르면 키보드 사용법을 볼 수 있습니다."
)
GUIDE = (
    "처음 사용하시네요. 모든 처리는 이 PC 안에서만 이루어집니다.\n"
    "- 아래 입력창에 질문을 쓰고 Enter를 누르세요.\n"
    "- 마이크는 꺼진 채로 시작합니다. ‘말하기’를 눌러야 듣습니다.\n"
    "- 음성으로 쓰려면 먼저 ‘목소리’에서 본인 목소리를 등록하세요.\n"
    "- 프로그램 실행, 일정 변경, 기억 저장은 화면에서 승인해야 실행됩니다.\n"
    "- 문서 질문은 ‘문서 관리’에서 폴더를 허용한 뒤 사용할 수 있습니다.\n"
    "- 글자 크기와 고대비 테마는 ‘설정’에서 바꿉니다."
)
HELP = (
    "키보드 사용법\n"
    "- Enter 보내기 · Esc 작업 취소 · F1 이 도움말\n"
    "- Ctrl+L 입력창 · F6 입력창과 대화 기록 사이 이동 · Tab 다음 버튼\n"
    "- Ctrl+M 말하기 시작/끝 · Ctrl+R 재시도 · Ctrl+Shift+C 직전 답변 복사\n"
    "- Ctrl+, 설정 · Ctrl+＋/－ 글자 크기 · Ctrl+0 기본 크기\n"
    "- 대화 기록에서 ↑↓ 메시지 선택 · Enter 펼치기/접기 · F2 복사 · F3 재시도 · F4 출처"
    " · End 새 답변\n"
    "- 버튼은 Tab으로 옮겨 Space나 Enter로 누릅니다. 승인과 취소도 같습니다."
)
HINTS = (
    ("인증 실패", "‘목소리’에서 등록 상태를 확인하거나 키보드로 입력하세요."),
    ("음성 출력", "Windows 설정의 음성에서 한국어 Heami를 확인하거나 ‘답변 읽기’를 끄세요."),
    ("로컬 AI", "Ollama가 실행 중인지 확인하고 설정의 진단에서 ‘다시 점검’을 누르세요."),
    ("마이크", "설정의 ‘음성 · 알림’에서 입력 장치와 Windows 마이크 권한을 확인하세요."),
    ("말소리", "마이크 가까이에서 다시 말하거나 키보드로 입력하세요."),
    ("", "같은 요청을 다시 시도하고, 반복되면 설정의 진단 내용을 확인하세요."),
)
NEXT = object()  # start() argument that continues the current plan


def open_document(app):
    """Show the one selected document. Opening it still needs the dialog's approval."""
    dialog = DocumentDialog(app)
    if dialog.items:
        dialog.list.selection_set(0)
        dialog.preview(None)
        dialog.request("파일 열기")
    return dialog


class Hud:
    def __init__(self, root):
        os.environ["ULTRON_KR_LOCAL"] = "1"
        self.root = root
        self.config_error = ""
        self.last_error = ""
        self.last_ok = time.strftime("%H:%M:%S")
        self.health = "점검 중"
        self.checker = None
        self.events = queue.Queue()
        self.remote = queue.Queue()  # what the dashboard sends
        self.mirror = None  # shows every chat line on the dashboard too
        self.stop = threading.Event()
        self.history = []
        self.context = context.Context()
        self.chain = self.opening = False
        self.patience = 5
        self.pc = Session()
        self.profile = Profile()
        self.memory = Memory()
        self.library = Library()
        self.agenda = schedule.Agenda()
        self.notifications = Notifications(self)
        self.dialog = None
        self.open_after_stop = False
        self.last_spoken = ""
        self.ticket = None
        self.busy = False
        root.title("OpenUltron · 한국어 개인 비서")
        # Pixels per 96-dpi pixel: above 1 when Windows scales the display.
        self.scale = k = root.winfo_fpixels("1i") / 96
        root.geometry(f"{round(660 * k)}x{round(590 * k)}")
        root.configure(padx=24, pady=20)
        # Named fonts: one size change reaches every widget and dialog.
        self.fonts = [
            tkfont.Font(root=root, name=name, family=family, weight=weight)
            for name, family, weight in FONTS
        ]
        root.option_add("*Font", "KR")
        root.bind_class("Button", "<Return>", lambda e: e.widget.invoke())
        # Dialogs and pop-ups get the theme and a spoken name without knowing it.
        root.bind_all("<Map>", lambda e: access.paint(e.widget, self), add=True)
        root.bind_all("<FocusIn>", lambda e: access.speak(e.widget), add=True)
        root.protocol("WM_DELETE_WINDOW", self.window_close)
        self.colors = THEMES["남색"]
        self.skins = [(root, {"bg": "bg"})]
        self.remember = self.answering = False

        def frame(parent=root):
            return self.skin(tk.Frame(parent), bg="bg")

        def label(parent, fg="text", font="KR", **kw):
            return self.skin(tk.Label(parent, font=font, **kw), bg="bg", fg=fg)

        button = self.button
        top = frame()
        top.pack(fill="x")
        label(top, font="KRTitle", text="ULTRON").pack(side="left")
        self.profile_button = button(
            top, "목소리 · " + self.profile.state, self.manage_voice
        )
        self.settings_button = button(top, "설정", self.open_settings)
        self.hide_button = button(top, "트레이로 숨기기", self.hide, "fg")
        label(top, "accent", "KRMono", text="LOCAL   /   qwen3:8b").pack(side="right")
        self.hide_button.pack(side="right", padx=8)
        self.settings_button.pack(side="right")
        self.profile_button.pack(side="left", padx=8)
        self.status = tk.StringVar(value="대기 중  ·  마이크 꺼짐")
        status_row = frame()
        status_row.pack(fill="x", pady=8)
        self.documents = button(
            status_row, "문서 관리", lambda: self.manage_voice(DocumentDialog)
        )
        self.schedule_button = button(status_row, "일정 관리", self.open_schedule)
        self.memory_button = button(status_row, "기억 관리", self.manage_memory)
        self.memory_button.pack(side="right")
        self.schedule_button.pack(side="right", padx=4)
        self.documents.pack(side="right", padx=5)
        state = label(
            status_row,
            "accent",
            textvariable=self.status,
            width=1,
            anchor="w",
            justify="left",
        )
        state.pack(side="left", fill="x", expand=True)
        state.bind("<Configure>", lambda e: state.configure(wraplength=e.width))
        bar = frame()
        bar.pack(fill="x", pady=(0, 6))
        self.topic = tk.StringVar(value="주제 없음")
        tools = [
            button(bar, text, fn, "fg", "KRSmall")
            for text, fn in [
                ("대화 초기화", lambda: self.command("대화 초기화")),
                ("다시 보기", lambda: self.command("방금 결과 다시 보여줘")),
                ("답변 복사", self.copy),
                ("재시도", lambda: self.command("다시 해줘")),
                ("작업 취소", self.cancel_current),
            ]
        ]
        for tool in reversed(tools):
            tool.pack(side="right", padx=2)
        label(
            bar, font="KRSmall", textvariable=self.topic, width=1, anchor="w"
        ).pack(side="left", fill="x", expand=True)
        self.chat = Chat(root, self)
        self.log = self.skin(self.chat.text)
        self.log.pack(fill="both", expand=True)
        self.board = Board(self, root, self.log.frame)
        self.line("울트론", GREETING)
        row = frame()
        row.pack(fill="x", pady=14)
        self.mic = button(row, "●  말하기", self.toggle, padx=14, pady=6)
        self.mic.pack(side="left")
        self.actions = frame(row)
        self.approve = self.skin(
            # One command for good: configure(command=...) leaves the old one in Tcl.
            tk.Button(
                self.actions,
                relief="flat",
                command=lambda: self.decide(self.offer, "승인"),
            ),
            bg="accent",
            fg="bg",
            activebackground="text",
            activeforeground="bg",
        )
        self.approve.pack(side="left", padx=6)
        self.reject = button(
            self.actions, "취소", lambda: self.decide(self.offer, "취소"), "fg"
        )
        self.offer = None  # the request the two buttons answer
        self.reject.pack(side="left")
        self.read = tk.BooleanVar(value=True)
        self.audio_enabled = True
        self.aloud = False  # this turn was asked by voice, so it is answered by voice
        self.read.trace_add("write", self.sync_audio)
        self.skin(
            tk.Checkbutton(row, text="답변 읽기", variable=self.read),
            bg="bg",
            fg="text",
            selectcolor="panel",
            activebackground="bg",
            activeforeground="text",
        ).pack(side="right")
        self.entry = self.skin(
            tk.Entry(root, relief="flat"),
            bg="panel",
            fg="text",
            insertbackground="accent",
        )
        self.send = self.skin(
            tk.Button(
                root, text="보내기", command=self.submit, relief="flat", padx=18, pady=8
            ),
            bg="accent",
            fg="bg",
            activebackground="text",
            activeforeground="bg",
        )
        self.send.pack(side="right")
        self.entry.pack(side="left", fill="x", expand=True, ipady=10, padx=(0, 10))
        self.entry.bind("<Return>", lambda _: self.submit())
        for keys, fn in (
            ("<Escape>", self.cancel_current),
            ("<F1>", lambda: self.line("안내", HELP)),
            ("<Control-l>", self.entry.focus_set),
            ("<F6>", self.swap_focus),
            ("<Control-m>", self.toggle),
            ("<Control-r>", lambda: self.command("다시 해줘")),
            ("<Control-Shift-C>", self.copy),
            ("<Control-comma>", self.open_settings),
            ("<Control-plus> <Control-equal> <Control-KP_Add>", lambda: self.zoom(1)),
            ("<Control-minus> <Control-KP_Subtract>", lambda: self.zoom(-1)),
            ("<Control-Key-0>", lambda: self.zoom(0)),
        ):
            for key in keys.split():
                root.bind(key, lambda _, f=fn: (f(), "break")[1])
        self.entry.speak = lambda: "질문 입력란 " + self.entry.get()
        self.entry.focus_set()
        self.wake = False
        self.cancel = threading.Event()
        self.closed = False
        self.worker = None
        self.pending = None
        self.mode = ""
        self.tray = None
        self.orb = Orb(self)
        self.skin(self.orb.label, bg="panel", fg="accent")
        self.menu = tk.Menu(root, tearoff=False)
        self.restyle()
        try:
            self.tray = Tray(self)
        except Exception:
            self.tray_failed()
        self.agenda.start(self.events.put)
        self.idle()
        self.poll()

    def skin(self, widget, **roles):
        """Remember which palette colours a widget uses, for the theme switch."""
        if isinstance(widget, (tk.Entry, tk.Text)):
            widget.configure(highlightthickness=2)  # a visible keyboard focus ring
            roles = {"highlightbackground": "edge", "highlightcolor": "focus", **roles}
        elif isinstance(widget, (tk.Button, tk.Checkbutton)):
            ring(widget, self, lambda: {k: self.colors[v] for k, v in roles.items()})
        self.skins.append((widget, roles))
        return widget

    def button(self, parent, text, command=None, fg="accent", font="KR", **kw):
        return self.skin(
            tk.Button(
                parent, text=text, command=command, relief="flat", font=font, **kw
            ),
            bg="button",
            fg="btn" + fg,
            activebackground="mine",
            activeforeground="text",
        )

    def restyle(self):
        """Apply the theme and the font size to every widget of the main window."""
        p = self.colors = THEMES[cfg.OPTIONS["theme"]]
        n = cfg.OPTIONS["font"]
        for font, size in zip(self.fonts, (n, n, max(8, n - 2), n, n + 9)):
            font.configure(size=size)
        tkfont.nametofont("TkDefaultFont", root=self.root).configure(
            size=max(9, n - 2)
        )
        access.style(self.root, p)
        for widget, roles in self.skins:
            widget.configure(**{k: p[v] for k, v in roles.items()})
        self.chat.restyle(p)
        self.board.sig = None
        root = self.root
        root.update_idletasks()
        need = (
            max(round(530 * self.scale), root.winfo_reqwidth()),
            max(round(480 * self.scale), root.winfo_reqheight()),
        )
        root.minsize(*need)
        size = [int(v) for v in root.geometry().split("+")[0].split("x")]
        if size[0] > 1 and (size[0] < need[0] or size[1] < need[1]):
            root.geometry(f"{max(size[0], need[0])}x{max(size[1], need[1])}")

    def zoom(self, step):
        lo, hi = cfg.LIMITS["font"]
        cfg.OPTIONS["font"] = (
            max(lo, min(hi, cfg.OPTIONS["font"] + step))
            if step
            else cfg.DEFAULTS["font"]
        )
        self.restyle()
        self.status.set(f"글자 크기 {cfg.OPTIONS['font']}")

    def swap_focus(self):
        (self.entry if self.root.focus_get() is self.log else self.log).focus_set()

    def names(self):
        """Window text is the name Windows gives a screen reader for a Tk control.

        Tk controls are reported as plain panes, so the name also says what it is.
        """
        fixed = {self.entry: "질문 입력란", self.log: "대화 기록"}
        kinds = {"Button": " 버튼", "Checkbutton": " 확인란"}
        for widget, _ in self.skins:
            try:
                name = fixed.get(widget) or widget.cget("text")
                if name:
                    win32gui.SetWindowText(
                        widget.winfo_id(), name + kinds.get(widget.winfo_class(), "")
                    )
            except (tk.TclError, win32gui.error):
                pass

    def initialize(self):
        self.config_error = cfg.load()
        if cfg.OPTIONS["memory"]:
            self.memory = Memory()  # the settings name another folder for it
        if self.config_error:
            self.line("울트론", self.config_error)
        elif not cfg.FILE.exists():
            self.line("안내", GUIDE)
        self.remember = not self.config_error
        settings.restore(self)
        settings.begin(self)
        cfg.record("시작")

    def window_close(self):
        if cfg.OPTIONS["hide"] and self.tray and not self.dialog:
            self.hide()
        else:
            self.close()

    def open_settings(self):
        self.manage_voice(settings.Settings)

    def line(self, role, text):
        # Only an answer to what the user just asked can be retried.
        retry = self.answering and role == "울트론" and self.chat.asked
        self.chat.add(role, text, retry or None)
        if self.mirror:
            self.mirror(role, text)
        # Not the greeting (nothing is set up yet), not what is read aloud anyway.
        if role == "울트론" and not (getattr(self, "audio_enabled", True) or self.aloud):
            access.speak(self.root, f"새 답변 {text}")

    def sync_audio(self, *_):
        self.audio_enabled = self.read.get()

    def show(self):
        self.root.deiconify()
        self.root.lift()
        if self.dialog:
            self.dialog.win.lift()
            self.dialog.win.focus_force()
            return
        self.entry.focus_force()

    def manage_memory(self):
        self.manage_voice(MemoryDialog)

    def open_schedule(self, view="전체", setting=None):
        self.manage_voice(lambda app: ScheduleDialog(app, view, setting))

    def manage_voice(self, dialog=SpeakerDialog):
        if self.dialog:
            self.show()
            return
        if self.busy:
            if self.mode not in ("manual", "wake"):
                self.line("울트론", "답변이 끝나면 관리 화면을 다시 열어 주세요.")
                return
            self.open_after_stop = dialog
            self.microphone()
            return
        self.wake = False
        self.pc.discard(self.pc.request)
        self.actions.pack_forget()
        self.show()
        self.opening = True  # idle() must not continue a plan under a new dialog
        self.idle()
        self.opening = False
        self.dialog = dialog(self)

    def command(self, text):
        if not self.busy and not self.dialog:
            self.start(text)

    def copy(self):
        if self.context.last[0]:
            self.root.clipboard_clear()
            self.root.clipboard_append(self.context.last[0])
            self.status.set("직전 답변을 복사했습니다.")

    def hide(self):
        if self.tray and not self.dialog:
            self.root.withdraw()

    def popup(self, x, y):
        self.menu.delete(0, "end")
        add = self.menu.add_command
        add(label=self.orb.label["text"], state="disabled")
        add(label=f"목소리 관리 · {self.profile.state}", command=self.manage_voice)
        add(label="설정 및 진단", command=self.open_settings)
        add(label="기억 관리", command=self.manage_memory)
        add(label="문서 관리", command=self.documents.invoke)
        add(label="일정 관리", command=self.open_schedule)
        add(label="오늘 일정 보기", command=lambda: self.open_schedule("오늘"))
        add(label="타이머 보기", command=lambda: self.open_schedule("타이머"))
        for setting in ("알림", "방해 금지"):
            add(
                label=setting + (" 끄기" if self.agenda.settings[setting] else " 켜기"),
                command=lambda s=setting: self.open_schedule(setting=s),
            )
        self.menu.add_separator()
        add(label="대화창 열기", command=self.show)
        add(
            label="트레이로 숨기기",
            command=self.hide,
            state="normal" if self.tray else "disabled",
        )
        add(
            label="위젯 숨기기" if self.orb.visible else "위젯 표시",
            command=self.orb.toggle,
        )
        self.menu.add_separator()
        recording = self.dialog and self.dialog.worker is not None
        listening = self.mode in ("manual", "wake") or recording
        add(
            label="녹음 취소 및 닫기"
            if recording
            else ("마이크 끄기" if listening else "마이크 켜기 · 한 번 말하기"),
            command=self.microphone,
            state="normal"
            if listening or not (self.busy or self.dialog)
            else "disabled",
        )
        add(
            label="호출어 감지 끄기" if self.wake else "호출어 감지 켜기",
            command=self.toggle_wake,
            state="disabled" if self.dialog else "normal",
        )
        add(
            label="음성 답변 끄기" if self.read.get() else "음성 답변 켜기",
            command=lambda: self.read.set(not self.read.get()),
        )
        self.menu.add_separator()
        add(label="완전 종료", command=self.close)
        if self.tray:
            try:
                win32gui.SetForegroundWindow(self.tray.hwnd)
            except win32gui.error:
                pass
        self.menu.tk_popup(x, y)

    def tray_failed(self):
        if self.tray:
            self.tray.close()
            self.tray = None
        self.hide_button.configure(state="disabled", text="트레이 연결 실패")
        self.show()

    def refresh_tray(self, operation=win32gui.NIM_MODIFY):
        if self.tray:
            try:
                self.tray.update(self.orb.label["text"], operation)
            except win32gui.error:
                self.tray_failed()

    def display(self, state, title, detail=None):
        self.status.set(detail or title)
        self.topic.set(self.context.summary(self.pc.request, self.agenda.pending))
        self.orb.display(state, title)
        self.names()
        self.refresh_tray()

    def idle(self):
        if self.pc.request:
            self.display("approval", "승인 대기", "승인 대기 · 마이크 꺼짐")
            return
        if self.context.runnable() and not (
            self.busy or self.dialog or self.opening or self.closed
        ):
            self.start(NEXT)
            return
        if self.context.ask:
            self.display(
                "follow", "추가 질문 대기", "추가 질문 대기 · 답하거나 ‘취소’를 입력하세요"
            )
            return
        if self.context.badge:
            self.display(
                "error" if self.context.badge == "작업 오류" else "paused",
                self.context.badge,
                self.context.badge + " · 마이크 꺼짐",
            )
            return
        rows = self.agenda.rows.values()
        title = "대기 중"
        if any(r.snooze for r in rows):
            title = "다시 알림 대기"
        elif any(r.seconds and r.active and r.paused is None for r in rows):
            title = "타이머 진행 중"
        elif any(r.active for r in rows):
            title = "알림 대기"
        unread = sum(r.unread for r in rows)
        self.schedule_button.configure(
            text=f"일정 관리 ({unread})" if unread else "일정 관리"
        )
        self.display(
            "paused",
            "마이크 꺼짐" if title == "대기 중" else title,
            title + " · 마이크 꺼짐",
        )

    def show_actions(self):
        ticket = self.pc.request
        if not ticket:
            self.actions.pack_forget()
            return
        self.offer = ticket
        self.approve.configure(text=f"{APPS[ticket.key]} 승인")
        self.actions.pack(side="left")
        self.show()

    def decide(self, ticket, text):
        if self.pc.request is not ticket or self.busy and self.mode != "wake":
            return
        self.actions.pack_forget()
        if self.busy:
            self.pending = (text,)
            self.interrupt()
        else:
            self.start(text)

    def submit(self):
        text = self.entry.get().strip()
        if text and (not self.busy or self.mode == "wake"):
            self.entry.delete(0, "end")
            if self.busy:
                self.pending = (text,)
                self.interrupt()
            else:
                self.start(text)

    def cancel_current(self, _event=None):
        if self.dialog or self.closed:
            return
        self.wake = False
        self.pending = None
        self.open_after_stop = False
        self.pc.discard(self.pc.request)
        self.actions.pack_forget()
        report = self.context.cancel()
        if report:
            self.line("울트론", "작업을 취소했습니다.\n" + report)
        if self.busy:
            self.interrupt()
            self.display(
                "paused",
                "취소 중",
                "취소 중 · 이미 전송된 로컬 요청의 반환을 기다립니다.",
            )
        else:
            self.idle()

    def interrupt(self):
        self.cancel.set()
        self.stop.set()
        self.mic.configure(state="disabled")

    def microphone(self):
        if self.dialog:
            if self.dialog.worker:
                self.dialog.close()
            return
        if self.mode in ("manual", "wake"):
            self.wake = False
            self.pending = None
            self.interrupt()
        elif not self.busy:
            self.start(None)

    def toggle_wake(self):
        if self.dialog:
            return
        self.wake = not self.wake
        if self.mode == "wake":
            self.interrupt()
        elif self.wake and not self.busy:
            self.start(None, automatic=True)

    def toggle(self):
        if self.mode == "wake":
            self.pending = (None,)
            self.interrupt()
        elif self.mode == "manual":
            self.stop.set()
            self.mic.configure(state="disabled", text="●  말하기")
        elif not self.busy:
            self.start(None)

    def start(self, text, automatic=False, follow=False):
        if self.busy or self.closed or self.dialog:
            return
        if isinstance(text, str) and not self.context.plan:
            self.board.clear()  # the finished plan stays until the next request
        self.busy = True
        self.stop.clear()
        self.cancel.clear()
        self.mode = "wake" if automatic else "manual" if text is None else "chat"
        self.ticket = self.pc.request
        self.patience = cfg.OPTIONS["follow"] if follow else 5
        if not automatic:
            self.actions.pack_forget()
        self.send.configure(state="normal" if automatic else "disabled")
        if follow:
            self.display(
                "follow",
                f"연속 대화 · {self.patience}초",
                "연속 대화 대기 · 호출어 없이 말씀하세요 · 발화마다 화자 인증",
            )
        elif automatic:
            self.display("idle", "호출어 대기 중", "마이크 켜짐  ·  “울트론” 호출 대기")
        elif text is NEXT:
            self.mic.configure(state="disabled")
            self.display("planning", "작업 실행 중")
        elif text is None:
            self.mic.configure(text="■  녹음 끝내기")
            self.display("hearing", "듣는 중", "듣는 중  ·  최대 12초 후 자동 종료")
        else:
            self.mic.configure(state="disabled")
            self.display("thinking", "답변 준비 중")
        self.worker = threading.Thread(
            target=self.process, args=(text, automatic, follow), daemon=True
        )
        self.worker.start()

    def dispatch(self, text, verified, requested, emit, kind=""):
        """One command through the existing handlers. Returns (result, private, kind)."""
        ctx = self.context
        messages = self.history + [{"role": "user", "content": text}]
        q = compact(text)
        kind = kind or route(text)
        plan = ctx.plan
        held = plan.ticket if plan and self.ticket and plan.ticket is self.ticket else None
        if (
            kind == "승인확인"
            and q == "실행승인"
            and self.ticket
            and "?" not in text
            and "？" not in text
        ):
            messages[-1]["content"] = "승인"
            kind = "기본"
        private = True
        if kind in ("보호", "승인확인", "설정", "거절", "대화"):
            self.pc.discard(self.ticket)
            self.memory.pending = None
            self.memory.previous = None
            if kind == "설정":
                emit(("settings", ""))
                result = "설정에서 확인하세요."
            elif kind == "대화":
                result = answer(messages)
            elif kind == "보호":
                result = "민감정보는 저장하거나 모델에 전달하지 않습니다."
            elif kind == "거절":
                ctx.ask = None
                result = "취소했습니다. 변경하지 않았습니다."
            else:
                result = "승인할 대상을 화면에서 확인하세요. 실행하지 않았습니다."
        elif kind == "일정":
            self.memory.previous = None
            emit(("docs", "일정 확인 중"))
            if self.ticket:
                self.pc.discard(self.ticket)
                result = "PC 요청을 취소했습니다. 일정 요청은 다시 입력하세요."
            else:
                result = self.agenda.handle(text, requested)
        elif kind == "문서":
            self.memory.previous = None
            if self.ticket is not None:
                self.pc.discard(self.ticket)
                result = "PC 요청을 취소했습니다. 문서 질문을 다시 입력하세요."
            elif re.search("기억해|저장해", q):
                result = "문서 관리에서 원문을 선택하고 ‘기억 요청’을 누르세요."
            else:
                emit(("docs", "관련 자료 검색 중"))
                query = (
                    re.split(r"찾아|일정에", text)[0] + " 시각은 언제인가요?"
                    if "일정" in q and "등록" in q
                    else text
                )
                result = self.library.answer(query, lambda s: emit(("docs", s)))
                if "일정" in q and "등록" in q and not self.cancel.is_set():
                    result += "\n" + self.agenda.from_document(result, requested)
                if "근거가 없습니다" in result or "검색 결과 없음" in result:
                    emit(("docs", "검색 결과 없음"))
        else:
            emit(("search", ""))
            result, private = respond(
                self.memory,
                self.pc,
                self.ticket,
                messages,
                reply,
                "음성" if verified else "키보드",
            )
            kind = (
                "기억"
                if private
                else "실행"
                if self.ticket or self.pc.request
                else context.kind_of(text, route) or "대화"
            )
        if held:
            ctx.decided(
                context.DONE
                if "확인했습니다" in result or "이미 열려" in result
                else context.LATE
                if "유효한 승인 요청" in result
                else context.STOP
                if "취소" in result
                else context.FAIL,
                held,
            )
        if not private and not self.cancel.is_set():
            self.history = (messages + [{"role": "assistant", "content": result}])[-10:]
        ctx.note(
            kind, text, result, self.library, self.agenda, self.pc.request, requested
        )
        return result, private, kind

    def run_plan(self, emit, verified):
        """Run ready steps in order. Stop at the first step that needs approval."""
        ctx = self.context
        ctx.sweep((self.pc.request, self.agenda.pending, self.memory.pending))
        while not self.cancel.is_set() and (step := ctx.next_step()):
            total = len(ctx.plan.steps)
            step.state = context.RUN
            emit(("plan", f"작업 실행 중 {step.id}/{total}"))
            command = ctx.bind(step, self.agenda)
            try:
                result = (
                    self.dispatch(command, verified, time.time(), emit)[0]
                    if command
                    else "선행 결과가 없어 실행하지 않았습니다."
                )
            except Exception as exc:
                result = f"처리 오류 ({type(exc).__name__})"
            if ctx.plan is None:
                return "작업을 취소했습니다."
            ticket = self.pc.request or self.agenda.pending or self.memory.pending
            ctx.record(step, result, ticket)
            emit(("울트론", f"[{step.id}/{total}] {step.command}\n{result}"))
            if ticket:
                break
        return ctx.report()

    def process(self, text, automatic, follow=False):
        emit = self.events.put
        error = ""
        verified = False

        def verify(audio):
            nonlocal verified
            if self.cancel.is_set():
                raise Rejected("녹음이 취소되었습니다.")
            emit(("verifying", ""))
            try:
                self.profile.verify(audio)
            except Rejected:
                raise
            except Exception as exc:
                raise Rejected("모델 오류로 인증할 수 없습니다.") from exc
            verified = True
            emit(("verified", ""))

        try:
            self.chain = False
            if text is None:
                error = "마이크와 Whisper 설치 상태를 확인해 주세요."
                if automatic:
                    text = voice.wake_question(
                        self.stop,
                        lambda state: emit((state, "")),
                        approving=self.ticket is not None,
                        verify=verify,
                        follow=follow,
                        patience=self.patience * 10,
                    )
                else:
                    clip = []
                    text = voice.listen(
                        self.stop,
                        lambda: emit(("recorded", "")),
                        cancel=self.cancel,
                        on_audio=clip.append,
                    )
                    if text:
                        verify(clip.pop() if clip else None)
                if not text:
                    error = "말소리를 인식하지 못했습니다. 다시 시도해 주세요."
                    return
                if not verified:
                    raise Rejected("이 요청의 화자 인증 정보가 없습니다.")
                if self.last_spoken and text.strip(" .!?") == self.last_spoken.strip(
                    " .!?"
                ):
                    raise Rejected("직전 음성 답변과 같은 요청은 처리하지 않습니다.")
            if self.cancel.is_set():
                return
            ctx = self.context
            requested = time.time()
            out = context.Outcome()
            error = "답변을 만들지 못했습니다. 다시 시도해 주세요."
            if text is NEXT:
                result, private, kind = self.run_plan(emit, verified), True, "계획"
            else:
                emit(
                    ("나", "민감정보 입력 생략" if SECRET.search(compact(text)) else text)
                )
                out = ctx.resolve(
                    text, requested, self.library, self.agenda, self.ticket
                )
                if out.reset:
                    self.history = []
                    self.memory.previous = None
                if out.reply:
                    result, private, kind = out.reply, True, "맥락"
                    if out.open:
                        emit(("opendoc", ""))
                elif out.resume:
                    result, private, kind = self.run_plan(emit, verified), True, "계획"
                elif (
                    self.ticket is None
                    and not out.kind
                    and context.compound(out.text, route)
                ):
                    emit(("plan", "작업 계획 중"))
                    result, private, kind = (
                        ctx.make_plan(out.text, route, requested),
                        True,
                        "계획",
                    )
                    if ctx.plan:
                        emit(("울트론", ctx.outline()))
                        result = self.run_plan(emit, verified)
                    elif not result:  # The model found a single request.
                        result, private, kind = self.dispatch(
                            out.text, verified, requested, emit
                        )
                else:
                    result, private, kind = self.dispatch(
                        out.text, verified, requested, emit, out.kind
                    )
            if self.cancel.is_set():
                return
            self.aloud = bool(out.speak)
            emit(("울트론", result))
            if result.startswith(
                (
                    "로컬 Ollama 연결에 실패",
                    "로컬 모델에서 유효한",
                    "로컬 도구 선택에 실패",
                )
            ):
                error = (
                    "로컬 AI 응답 오류 · 설정의 진단에서 서비스와 모델을 확인하세요."
                )
                return
            spoken = (
                "실행 중인 프로세스 목록은 화면에서 확인해 주세요."
                if result.startswith("실행 중인 프로세스 이름 목록")
                else result
            )
            if kind == "맥락":
                if out.quiet:
                    spoken = "결과를 화면에서 확인하세요."
            elif kind == "계획":
                spoken = "작업 결과를 화면에서 확인하세요."
            elif kind == "문서":
                spoken = "문서 결과를 화면에서 확인하세요."
            elif kind == "일정":
                spoken = "일정 결과를 화면에서 확인하세요."
            elif private:
                spoken = "개인화 결과를 화면에서 확인하세요."
            if kind in context.TOOLS:
                # Personal memory answers are not kept for a later replay.
                ctx.last = (
                    "개인 기억 결과는 다시 표시하지 않습니다. 다시 질문해 주세요."
                    if kind == "기억"
                    else result[: context.KEEP],
                    spoken,
                )
            if (self.audio_enabled or out.speak) and not self.agenda.pending:
                error = "음성 출력 실패  ·  Windows Heami 음성을 확인해 주세요."
                self.last_spoken = spoken
                voice.speak(spoken, cancel=self.cancel)
            self.chain = automatic and verified
            error = ""
        except Rejected as exc:
            self.pc.discard(self.ticket)
            error = f"인증 실패 · {exc}"
        except Exception as exc:
            error += f" ({type(exc).__name__})"
        finally:
            emit(("done", error))

    def finish(self, error):
        if error and not self.cancel.is_set():
            self.last_error = (
                (
                    error.split(" · ")[0]
                    if error.startswith(
                        ("인증 실패", "음성", "로컬", "일정", "문서", "마이크")
                    )
                    else "입력 또는 처리 실패"
                )
                + " · "
                + time.strftime("%H:%M:%S")
            )
            cfg.record("처리 오류")
        elif not self.cancel.is_set():
            self.last_ok = time.strftime("%H:%M:%S")
        self.busy = False
        self.mode = ""
        chain, self.chain = self.chain and cfg.OPTIONS["follow"] > 0, False
        if error and not self.cancel.is_set():
            report = self.context.cancel()
            if report:
                self.line("울트론", "오류로 남은 작업을 중단했습니다.\n" + report)
        self.send.configure(state="normal")
        self.mic.configure(state="normal", text="●  말하기")
        self.show_actions()
        if self.cancel.is_set():
            if self.pc.request is not self.ticket:
                self.pc.discard(self.pc.request)
                self.actions.pack_forget()
            self.memory.pending = None
            self.agenda.pending = None
        if self.open_after_stop:
            dialog = self.open_after_stop
            self.open_after_stop = False
            self.memory.pending = None
            self.agenda.pending = None
            self.manage_voice(dialog)
        elif self.agenda.pending:
            self.pending = None
            self.open_schedule()
        elif self.memory.pending and not self.cancel.is_set():
            self.pending = None
            self.manage_memory()
        elif self.pending is not None:
            pending, self.pending = self.pending, None
            self.start(*pending)
        elif error and not self.cancel.is_set():
            self.wake = False
            hint = next(h for key, h in HINTS if key in error)
            self.line("안내", f"오류 · {error}\n해결 방법 · {hint}")
            self.display(
                "error",
                "인증 실패" if error.startswith("인증 실패") else "오류 · 마이크 꺼짐",
                error,
            )
        elif self.notifications.play():
            return
        elif self.context.runnable() and not self.pc.request:
            self.start(NEXT)
        elif self.wake:
            self.start(None, automatic=True, follow=chain)
        else:
            self.idle()

    def poll(self):
        if self.pc.expire():
            plan = self.context.plan
            if plan and isinstance(plan.ticket, Request):
                self.context.decided(context.LATE, plan.ticket)
            self.actions.pack_forget()
            self.line("울트론", "승인 시간이 지나 실행 요청을 취소했습니다.")
            if not self.busy:
                self.idle()
            elif self.mode == "wake":
                self.interrupt()
        while not self.events.empty():
            role, text = self.events.get()
            if role == "health":
                self.health = text
                cfg.record("진단")
                if isinstance(self.dialog, settings.Settings):
                    self.dialog.refresh()
                if (
                    "확인" in text
                    or self.agenda.error
                    or self.config_error
                    or not self.tray
                    or self.memory.failed
                    or self.profile.broken
                    or self.library.broken
                ):
                    self.settings_button.configure(text="설정 !")
                else:
                    self.settings_button.configure(text="설정")
            elif role == "settings":
                if not self.cancel.is_set():
                    self.open_after_stop = settings.Settings
            elif role == "opendoc":
                if not self.cancel.is_set():
                    self.open_after_stop = open_document
            elif role == "alarm":
                self.notifications.receive(text)
            elif role == "metrics":
                if (
                    self.agenda.settings["알림"]
                    and not self.agenda.settings["방해 금지"]
                ):
                    self.line("울트론", text)
            elif role == "schedule":
                self.context.applied(text)
                self.line("울트론", text)
                if isinstance(self.dialog, ScheduleDialog) and not self.dialog.timer:
                    self.dialog.refresh(text)
                if not self.busy and not self.dialog:
                    self.idle()
                    if text == schedule.ERROR:
                        self.display("error", "일정 처리 오류", text)
            elif role == "show":
                self.show()
            elif role == "popup":
                self.popup(*text)
            elif role == "restart":
                self.refresh_tray(win32gui.NIM_ADD)
            elif role == "done":
                self.finish(text)
            elif self.cancel.is_set():
                continue
            elif role in ("docs", "plan"):
                self.display("planning" if role == "plan" else "thinking", text)
            elif role == "search":
                self.display(
                    "thinking",
                    "기억 검색 중" if self.memory.enabled else "답변 준비 중",
                )
            elif role == "idle":
                if self.pc.request:
                    self.display(
                        "approval",
                        "승인 · 마이크 켜짐",
                        "승인 대기 · “울트론, 이번 실행을 승인합니다” 또는 화면 선택",
                    )
                else:
                    self.display(
                        "idle", "호출어 대기 중", "마이크 켜짐  ·  “울트론” 호출 대기"
                    )
            elif role == "follow":
                self.display("follow", f"질문 대기 · {self.patience}초")
            elif role == "hearing":
                self.display("hearing", "듣는 중")
            elif role == "verifying":
                self.display("verifying", "화자 인증 중")
            elif role == "verified":
                self.display("idle", "인증 성공")
                break
            elif role == "recorded":
                if self.mode == "manual":
                    self.mic.configure(state="disabled", text="●  말하기")
                self.display("thinking", "음성 인식 중")
            else:
                self.mode = "chat"
                self.send.configure(state="disabled")
                self.mic.configure(state="disabled", text="●  말하기")
                self.answering = True
                self.line(role, text)
                self.answering = False
                if role == "나":
                    self.display("thinking", "대화 맥락 확인 중")
                elif self.audio_enabled:
                    self.display("speaking", "답변 재생 중")
        if self.notifications.spoken:
            if self.mode == "wake" and self.orb.state == "idle" and not self.pc.request:
                self.interrupt()
            self.notifications.play()
        while not self.remote.empty() and not self.closed:
            self.hear(self.remote.get())
        if self.closed:
            return
        self.board.refresh(self.context.plan)
        self.timer = self.root.after(60, self.poll)

    def hear(self, text):
        """From the dashboard: one of its buttons, or words typed there (handled as typed here)."""
        button = {
            "/mic": self.toggle,
            "/settings": self.open_settings,
            "/window": self.show,
            "/hide": self.root.withdraw,
            "/close": self.close,
        }.get(text)
        if button:
            button()
        elif self.dialog:
            self.line("울트론", "열려 있는 관리 창을 먼저 닫아 주세요.")
            self.show()
        elif self.busy and self.mode != "wake":
            self.line("울트론", "답변 중입니다. 끝난 뒤 다시 입력해 주세요.")
        elif self.busy:
            self.pending = (text,)
            self.interrupt()
        else:
            self.start(text)

    def close(self):
        if self.closed:
            return
        self.closed = True
        if self.remember:  # window size, both positions and the font size
            try:
                cfg.save(
                    {
                        **cfg.OPTIONS,
                        "window": self.root.geometry(),
                        "orb": f"+{self.orb.win.winfo_x()}+{self.orb.win.winfo_y()}",
                    }
                )
            except (OSError, ValueError):
                pass
        self.notifications.close()
        self.agenda.close()
        if self.dialog:
            dialog = self.dialog
            dialog.close()
            if dialog.worker:
                dialog.worker.join(timeout=0.6)
            dialog.destroy()
        self.pc.close()
        self.interrupt()
        self.root.after_cancel(self.timer)
        self.orb.cancel()
        if self.tray:
            self.tray.close()
        if self.worker:
            self.worker.join(timeout=0.6)
        if self.checker:
            self.checker.join(timeout=1)
        cfg.record("종료")
        self.root.destroy()


BOARD = "ULTRON // LOCAL PERSONAL ASSISTANT"  # the dashboard's window title


def companion(app):
    """Start the dashboard when it sits beside this program, as this program's screen.

    The two talk over a private local pipe: what is typed there is typed here, every
    chat line here is shown there, and closing that window ends the program.
    """
    exe = Path(sys.executable).with_name("Ultron-Dashboard.exe")
    if not exe.is_file():
        return None
    key = os.urandom(16)
    listener = Listener(rf"\\.\pipe\OpenUltron-KR-{os.getpid()}", authkey=key)
    env = {**os.environ, "ULTRON_LINK": listener.address, "ULTRON_KEY": key.hex()}
    try:
        board = subprocess.Popen([str(exe)], env=env)
    except OSError:
        listener.close()
        return None

    def serve():
        try:
            conn = listener.accept()
        except Exception:  # never came, or not ours: this window stays the screen
            return

        def mirror(role, text):
            try:
                conn.send((role, text))
            except OSError:
                pass

        app.mirror = mirror
        app.remote.put("/hide")
        try:
            while True:
                app.remote.put(str(conn.recv()))
        except (EOFError, OSError):
            app.mirror = None
            app.remote.put("/close")

    threading.Thread(target=serve, daemon=True).start()
    return board


def dismiss(board):
    # Asked to close, not killed: it is a one-file program that tidies up after itself.
    window = board and win32gui.FindWindow(None, BOARD)
    if window:
        win32gui.PostMessage(window, 0x10, 0, 0)  # WM_CLOSE


def main():
    mutex = win32event.CreateMutex(None, False, r"Local\OpenUltron-KR-HUD")
    if win32api.GetLastError() == 183:
        return
    board = None
    try:
        try:  # sharp text when Windows scales the display; Tk then sizes fonts itself
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except OSError:
            pass  # already set by the program's manifest
        window = tk.Tk()
        app = Hud(window)
        app.initialize()
        board = companion(app)
        window.mainloop()
    finally:
        dismiss(board)
        mutex.Close()


if __name__ == "__main__":
    main()
