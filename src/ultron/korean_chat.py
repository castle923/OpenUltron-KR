"""The HUD's transcript and plan board, drawn in plain Tk widgets."""

import re
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from ultron.korean_access import ime, ring, speak
from ultron.server import korean_context as context

FOLD, FOLD_CHARS = 12, 700  # what stays visible of a long answer
LIMIT, DROP = 200, 50  # messages kept on screen, removed together
REDACTED = "민감정보 입력 생략"
CITE = re.compile(r"\[\d+\] \S.*")
NAME = {
    context.READY: "○ 준비",
    context.RUN: "▶ 실행 중",
    context.WAIT: "! 승인 대기",
    context.APPLY: "… 적용 중",
    context.DONE: "● 완료",
    context.FAIL: "× 실패",
    context.STOP: "■ 취소",
    context.LATE: "△ 만료",
    context.SKIP: "－ 건너뜀",
}
STEP = re.compile(r"\[\d+/\d+\] |\d+\. (?:\[|" + "|".join(map(re.escape, NAME)) + ")")
ITEM = re.compile(r"\s*(?:[-•*·]|\d+[.)])\s")
# The function keys also work while the Korean input method is composing.
KEYS = {"Up": "up", "Down": "down", "Return": "fold", "space": "fold"}
KEYS.update(F2="copy", c="copy", F3="retry", r="retry", F4="sources", s="sources")
KEYS["End"] = "bottom"


class Chat:
    """One text widget. Each message carries its own tags, so nothing but text is kept."""

    def __init__(self, parent, app):
        self.app = app
        self.text = t = ScrolledText(
            parent,
            wrap="char",
            state="disabled",
            relief="flat",
            padx=12,
            pady=10,
            width=1,  # the window, not 80 characters, decides the width
            height=6,
            cursor="arrow",
            takefocus=1,  # a read-only text is otherwise skipped by Tab
            font="KR",
        )
        self.items = {}  # id -> (role, text, prompt, sources)
        self.order = []
        self.count = 0
        self.asked = self.picked = None
        # Created in this order: a later tag wins over an earlier one.
        for name in "나말 답말 목록 단계 출처 승인 코드 역할 나 울트론 안내 동작 선택".split():
            t.tag_configure(name)
        t.tag_configure("접힘", elide=True)
        t.tag_configure("숨김", elide=True)
        t.tag_bind("동작", "<Button-1>", self.click)
        t.tag_bind("동작", "<Enter>", lambda _: t.configure(cursor="hand2"))
        t.tag_bind("동작", "<Leave>", lambda _: t.configure(cursor="arrow"))
        t.bind("<Key>", self.key)
        # Shown while a new answer waits below the text the user is reading.
        self.more = tk.Button(
            t,
            text="새 답변 ↓",
            command=self.bottom,
            font="KRSmall",
            relief="flat",
            cursor="hand2",
            takefocus=0,
        )
        t.configure(yscrollcommand=self.scrolled)
        t.speak = self.say

        def focus(on):
            ime(t, not on)  # c, r and s are shortcuts here, not Hangul
            if on and self.picked not in self.items:
                self.move(0)

        t.bind("<FocusIn>", lambda _: focus(True))
        t.bind("<FocusOut>", lambda _: focus(False))

    def scrolled(self, first, last):
        self.text.vbar.set(first, last)
        if float(last) > 0.999:
            self.more.place_forget()

    def bottom(self):
        self.text.see("end")
        self.move(len(self.order))

    def say(self):
        if self.picked not in self.items:
            return f"대화 기록 {len(self.order)}건"
        role, text = self.items[self.picked][:2]
        return f"대화 기록 {role} {text}"

    def restyle(self, p):
        t, k = self.text, self.app.scale
        self.more.configure(bg=p["accent"], fg=p["bg"], activebackground=p["text"])
        t.configure(
            bg=p["chat"],
            fg=p["text"],
            selectbackground=p["accent"],
            selectforeground=p["bg"],
        )
        t.tag_configure(
            "나말",
            background=p["mine"],
            justify="right",
            lmargin1=round(110 * k),
            lmargin2=round(110 * k),
            rmargin=10,
            lmargincolor=p["chat"],
        )
        t.tag_configure(
            "답말",
            background=p["theirs"],
            lmargin1=10,
            lmargin2=10,
            rmargin=round(70 * k),
            rmargincolor=p["chat"],
        )
        t.tag_configure("역할", font="KRBold", spacing1=6)
        t.tag_configure("나", foreground=p["me"])
        t.tag_configure("울트론", foreground=p["accent"])
        t.tag_configure("안내", foreground=p["warn"])
        t.tag_configure("목록", lmargin1=18, lmargin2=34)
        t.tag_configure("단계", font="KRBold", lmargin1=18, lmargin2=44)
        t.tag_configure(
            "출처", font="KRSmall", foreground=p["dim"], lmargin1=30, lmargin2=30
        )
        t.tag_configure("승인", font="KRBold", foreground=p["warn"])
        t.tag_configure("코드", font="KRMono", background=p["code"])
        t.tag_configure(
            "동작",
            font="KRSmall",
            foreground=p["accent"],
            underline=True,
            spacing1=4,
            spacing3=6,
        )
        t.tag_configure("선택", background=p["accent"], foreground=p["bg"])

    def add(self, role, text, prompt=None):
        t, text = self.text, str(text)
        stay = role != "나" and t.winfo_viewable() and t.yview()[1] < 0.999  # the user is reading older text
        if role == "나":
            self.asked = None if text == REDACTED else text
        self.count += 1
        i = self.count
        base = ("나말" if role == "나" else "답말", f"m{i}")
        cut = None
        if role != "나":
            ends = [m.end() for m in re.finditer("\n", text)]
            cut = min(ends[FOLD - 1] if len(ends) >= FOLD else len(text), FOLD_CHARS)
            if len(text) - cut < 200:
                cut = None
        shown = "아래 원문" in text  # the answer tells the reader to compare them
        t.configure(state="normal")
        t.insert("end", role + "\n", ("역할", role, *base))
        pos = sources = 0
        code = cited = False
        for line in text.split("\n"):
            if line.startswith("```"):
                code = not code
                kind = "코드"
            elif code:
                kind = "코드"
            elif STEP.match(line):
                kind = "단계"
            elif CITE.fullmatch(line) or cited and line.startswith("“"):
                kind = "출처"
                sources += not line.startswith("“")
            elif "승인" in line:
                kind = "승인"
            else:
                kind = "목록" if ITEM.match(line) else ""
            cited = kind == "출처"
            tags = base + (kind,) * bool(kind)
            if cited:
                tags += (f"s{i}",) + ("숨김",) * (not shown)
            line += "\n"
            head = len(line) if cut is None else max(0, min(len(line), cut - pos))
            if head:
                t.insert("end", line[:head], tags)
            if head < len(line):
                t.insert("end", line[head:], (*tags, f"f{i}", "접힘"))
            pos += len(line)
        self.items[i] = (role, text, prompt, sources)
        if role != "나":
            for act, label in (
                ("copy", "복사"),
                ("retry", "재시도" if prompt else ""),
                ("sources", self.word("s", not shown, i) if sources else ""),
                ("fold", "펼치기" if cut is not None else ""),
            ):
                if label:
                    t.insert("end", label, ("동작", f"a:{act}", f"l{act[0]}{i}", *base))
                    t.insert("end", "   ", base)
            t.insert("end", "\n", base)
        t.insert("end", "\n")
        self.order.append(i)
        if len(self.order) > LIMIT:
            old, self.order = self.order[:DROP], self.order[DROP:]
            t.delete("1.0", t.tag_ranges(f"m{self.order[0]}")[0])
            for n in old:
                del self.items[n]
                t.tag_delete(*(f"{k}{n}" for k in ("m", "s", "f", "lc", "lr", "ls", "lf")))
        if stay:
            self.more.place(relx=1.0, rely=1.0, x=-12, y=-10, anchor="se")
        else:
            t.see("end")
        t.configure(state="disabled")

    def word(self, kind, hidden, i):
        if kind == "f":
            return "펼치기" if hidden else "접기"
        return f"출처 {self.items[i][3]}건 보기" if hidden else "출처 숨기기"

    def key(self, e):
        act = KEYS.get(e.keysym)
        if act and not e.state & 0x4:  # Ctrl+C still copies the mouse selection
            getattr(self, act)()
            return "break"

    def click(self, e):
        tags = self.text.tag_names(f"@{e.x},{e.y}")
        self.pick(next(int(n[1:]) for n in tags if re.fullmatch(r"m\d+", n)))
        getattr(self, next(n[2:] for n in tags if n.startswith("a:")))()

    def up(self):
        self.move(-1)

    def down(self):
        self.move(1)

    def move(self, step):
        if self.order:
            n = len(self.order) - 1
            if self.picked in self.items:
                n = max(0, min(n, self.order.index(self.picked) + step))
            self.pick(self.order[n])

    def pick(self, i):
        t = self.text
        start = t.tag_ranges(f"m{i}")[0]
        t.tag_remove("선택", "1.0", "end")
        t.tag_add("선택", start, f"{start} lineend")
        t.see(start)
        self.picked = i
        if self.app.root.focus_get() is t:
            speak(t)
        self.app.status.set(
            f"선택 · {self.items[i][0]} · Enter 펼치기 · F2 복사 · F3 재시도 · F4 출처"
        )

    def copy(self):
        if self.picked in self.items:
            self.app.root.clipboard_clear()
            self.app.root.clipboard_append(self.items[self.picked][1])
            self.app.status.set("선택한 메시지를 복사했습니다.")

    def retry(self):
        if self.picked in self.items and self.items[self.picked][2]:
            self.app.command(self.items[self.picked][2])

    def fold(self):
        self.flip("f", "접힘")

    def sources(self):
        self.flip("s", "숨김")

    def flip(self, kind, hide):
        t, i = self.text, self.picked
        ranges = t.tag_ranges(f"{kind}{i}") if i in self.items else ()
        if not ranges:
            return
        hidden = hide in t.tag_names(ranges[0])
        for a, b in zip(ranges[::2], ranges[1::2]):
            (t.tag_remove if hidden else t.tag_add)(hide, a, b)
        a, b = map(str, t.tag_ranges(f"l{kind}{i}"))
        tags = t.tag_names(a)
        t.configure(state="normal")
        t.delete(a, b)
        t.insert(a, self.word(kind, not hidden, i), tags)
        t.configure(state="disabled")
        t.see(t.tag_ranges(f"m{i}")[0])


class Board:
    """The plan on one screen: steps, states, progress and the approval buttons."""

    def __init__(self, app, parent, before):
        self.app = app
        self.frame = tk.Frame(parent)
        self.before = before
        self.steps = ()
        self.sig = None

    def clear(self):
        self.steps = ()
        self.refresh(None)

    def refresh(self, plan):
        app = self.app
        if plan:
            self.steps = plan.steps
        ticket = plan.ticket if plan else None
        mine = ticket is not None and ticket is app.pc.request
        sig = (bool(plan), mine, tuple((s.id, s.state) for s in self.steps))
        if sig == self.sig:
            return
        self.sig = sig
        for w in self.frame.winfo_children():
            w.destroy()
        if not self.steps:
            self.frame.pack_forget()
            return
        p = app.colors
        self.frame.configure(
            bg=p["panel"], highlightthickness=1, highlightbackground=p["dim"]
        )

        def label(parent, text, **kw):
            return tk.Label(parent, text=text, bg=p["panel"], fg=p["text"], **kw)

        def button(parent, text, command):
            w = tk.Button(
                parent,
                text=text,
                command=command,
                font="KRSmall",
                relief="flat",
                bg=p["accent"],
                fg=p["bg"],
            )
            ring(w, app, lambda: {"bg": p["accent"], "fg": p["bg"]})
            return w

        done = sum(s.state == context.DONE for s in self.steps)
        head = tk.Frame(self.frame, bg=p["panel"])
        head.pack(fill="x", padx=8, pady=(6, 2))
        label(
            head, f"작업 계획 · {len(self.steps)}단계 중 {done}단계 완료", font="KRBold"
        ).pack(side="left")
        if plan:
            button(head, "전체 취소", app.cancel_current).pack(side="right")
        else:
            button(head, "닫기", self.clear).pack(side="right")
        ttk.Progressbar(head, length=110, maximum=len(self.steps), value=done).pack(
            side="right", padx=8
        )
        for s in self.steps:
            row = tk.Frame(self.frame, bg=p["panel"])
            row.pack(fill="x", padx=8, pady=1)
            if s.state == context.WAIT and mine:
                button(row, "취소", lambda: app.decide(ticket, "취소")).pack(side="right")
                button(row, "승인", lambda: app.decide(ticket, "승인")).pack(
                    side="right", padx=4
                )
            elif s.state == context.WAIT:
                label(row, "승인 화면에서 선택", font="KRSmall").pack(side="right")
            label(
                row,
                f"{s.id}. {NAME[s.state]} · {s.command}",
                font="KRSmall",
                anchor="w",
                justify="left",
                wraplength=430,
            ).pack(side="left")
        tk.Frame(self.frame, bg=p["panel"], height=5).pack()
        self.frame.pack(fill="x", pady=(0, 6), before=self.before)
