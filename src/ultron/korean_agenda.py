"""Schedule editor and Windows notifications. Tk calls stay on the HUD thread."""

import threading
import time
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import ttk

import win32gui

from ultron.server import korean_voice
from ultron.server.korean_config import OPTIONS
from ultron.server.korean_schedule import (
    REPEATS,
    Change,
    filter_rows,
    make,
    show,
    stamp,
)


class ScheduleDialog:
    worker = None

    def __init__(self, app, view="전체", setting=None):
        self.app = app
        self.ag = ag = app.agenda
        self.direct = ag.pending is not None or setting is not None
        self.timer = self.clock = None
        self.win = w = tk.Toplevel(app.root, bg="#0b1320", padx=16, pady=12)
        w.title("일정과 타이머 · Windows 현지 시각")
        w.transient(app.root)
        w.protocol("WM_DELETE_WINDOW", self.close)
        w.grab_set()
        self.info = tk.Label(
            w, bg="#0b1320", fg="#64e5ce", wraplength=660, justify="left"
        )
        self.info.pack(anchor="w", pady=6)
        self.panel = p = tk.Frame(w, bg="#0b1320")

        def bar():
            f = tk.Frame(p, bg="#0b1320")
            f.pack(fill="x", pady=4)
            return f

        f = bar()
        self.view = ttk.Combobox(
            f,
            state="readonly",
            width=10,
            values=[
                "전체",
                "오늘",
                "내일",
                "예정",
                "지난",
                "반복",
                "타이머",
                "미확인",
                "놓친",
            ],
        )
        self.view.set(view)
        self.view.pack(side="left")
        self.view.bind("<<ComboboxSelected>>", lambda _: self.refresh())
        self.query = ttk.Entry(f)
        self.query.pack(side="left", fill="x", expand=True, padx=4)
        self.query.bind("<Return>", lambda _: self.refresh())
        ttk.Button(f, text="검색", command=self.refresh).pack(side="left")
        self.list = tk.Listbox(
            p,
            width=86,
            height=7,
            bg="#142336",
            fg="white",
            exportselection=False,
            selectbackground="#236457",
        )
        self.list.pack(fill="both", expand=True)
        self.list.bind("<<ListboxSelect>>", self.select)
        self.remaining = tk.Label(
            p, bg="#0b1320", fg="white", anchor="w", wraplength=640
        )
        self.remaining.pack(fill="x")
        self.entries = {}
        for names in [
            ("제목", "내용"),
            ("시작", "종료"),
            ("반복 종료일", "횟수", "분 전"),
        ]:
            f = bar()
            for name in names:
                tk.Label(f, text=name, bg="#0b1320", fg="white").pack(side="left")
                e = ttk.Entry(f, width=15)
                e.pack(side="left", fill="x", expand=True, padx=5)
                self.entries[name] = e
        f = bar()
        self.rule = ttk.Combobox(f, values=REPEATS, state="readonly", width=8)
        self.rule.pack(side="left")
        self.task = ttk.Combobox(
            f, values=["알림", "오늘 일정", "시스템 상태"], state="readonly", width=12
        )
        self.task.pack(side="left")
        for name in ["새 입력", "등록", "수정", "삭제", "전체 삭제"]:
            ttk.Button(
                f, text=name, width=10, command=lambda n=name: self.request(n)
            ).pack(side="left", padx=2)
        f = bar()
        for name in ["일시 정지", "재개", "중지", "확인", "5분", "10분"]:
            ttk.Button(
                f,
                text=name + (" 후" if name.endswith("분") else ""),
                width=10,
                command=lambda n=name: self.request(n),
            ).pack(side="left", padx=2)
        f = bar()
        self.settings = {}
        for name in ag.settings:
            b = ttk.Button(f, command=lambda n=name: self.request(n))
            self.settings[name] = b
            b.pack(side="left", padx=2)
        ttk.Button(f, text="닫기", command=self.close).pack(side="right")
        self.confirm = tk.Frame(w)
        self.yes = ttk.Button(self.confirm)
        self.yes.pack(side="left")
        self.no = ttk.Button(self.confirm, text="취소")
        self.no.pack(side="left")
        self.edit()
        self.refresh()
        self.update_clock()
        if setting:
            self.request(setting)
        elif ag.pending:
            self.ask()

    def edit(self, r=None):
        start = (
            datetime.fromtimestamp(r.start)
            if r
            else datetime.now() + timedelta(minutes=10)
        )
        values = [
            r.title if r else "",
            r.note if r else "",
            start.strftime("%Y-%m-%d %H:%M:%S"),
            datetime.fromtimestamp(r.start + r.length).strftime("%Y-%m-%d %H:%M:%S")
            if r and r.length
            else "",
            datetime.fromtimestamp(r.until).strftime("%Y-%m-%d")
            if r and r.until
            else "",
            r.count if r else 0,
            r.advance // 60 if r else OPTIONS["lead"],
        ]
        for e, v in zip(self.entries.values(), values, strict=True):
            e.delete(0, "end")
            e.insert(0, str(v))
        self.rule.set(r.rule if r else REPEATS[0])
        self.task.set(r.task if r else "알림")

    def current(self):
        if self.list.curselection():
            return self.rows[self.list.curselection()[0]]
        return None

    def select(self, _):
        if r := self.current():
            self.edit(r)

    def update_clock(self):
        r = self.current()
        msg = "시작·종료는 YYYY-MM-DD HH:MM, 반복 종료일은 YYYY-MM-DD · 횟수 0은 무제한"
        if r:
            msg = f"{r.zone} · " + (
                "마지막 알림 " + show(r.last) if r.last else "아직 알림 없음"
            )
            if r.seconds and r.active:
                msg += f" · 남은 시간 {self.ag.left(r):.0f}초"
            if r.origin:
                msg += " · " + r.origin
        self.remaining.configure(text=msg)
        self.clock = self.win.after(1000, self.update_clock)

    def refresh(self, msg=""):
        self.panel.pack(fill="both", expand=True)
        self.list.delete(0, "end")
        self.rows = [
            r
            for r in filter_rows(self.ag.rows.values(), self.view.get(), time.time())
            if self.query.get().lower() in (r.title + " " + r.note).lower()
        ]
        if self.rows:
            self.list.insert(
                "end", *(("● " if r.unread else "") + r.label() for r in self.rows)
            )
        for name, b in self.settings.items():
            b.configure(text=name + (" 켜짐" if self.ag.settings[name] else " 꺼짐"))
        self.info.configure(
            text=self.ag.error
            or f"일정 {len(self.rows)}건 · 반복 수정은 남은 전체에 적용됩니다.  {msg}"
        )

    def request(self, action):
        r = self.current()
        if action == "새 입력":
            self.list.selection_clear(0, "end")
            self.edit()
            return
        old = ()
        new = None
        if action == "전체 삭제":
            old = tuple(self.ag.rows.values())
        elif action not in self.settings and action != "등록":
            if not r or self.ag.rows.get(r.id) != r:
                self.refresh("목록에서 대상 하나를 다시 선택하세요.")
                return
            old = (r,)
        if action in ("5분", "10분", "확인") and not r.unread:
            self.info.configure(text="미확인 알림을 선택하세요.")
            return
        if action == "수정" and r.seconds:
            self.info.configure(
                text="타이머는 취소하고 원하는 시간으로 다시 등록하세요."
            )
            return
        if action in ("등록", "수정"):
            title, note, start, end, until, count, before = [
                e.get().strip() for e in self.entries.values()
            ]
            try:
                if ":" not in start or end and ":" not in end:
                    raise ValueError
                start = stamp(datetime.fromisoformat(start))
                length = int(stamp(datetime.fromisoformat(end)) - start) if end else 0
                if end and length <= 0:
                    raise ValueError
                new = make(
                    title,
                    start,
                    note=note,
                    length=length,
                    rule=self.rule.get(),
                    task=self.task.get(),
                    count=int(count or 0),
                    advance=60 * int(before or 0),
                    until=stamp(
                        datetime.strptime(until, "%Y-%m-%d").replace(
                            hour=23, minute=59, second=59
                        )
                    )
                    if until
                    else 0,
                )
            except (ValueError, OverflowError, OSError):
                self.info.configure(
                    text="제목, 민감정보, 시각과 반복 조건을 확인하세요."
                )
                return
        msg = self.ag.propose(action, old, new)
        if self.ag.pending:
            self.ask()
        elif OPTIONS["approve"]:  # already handed over; the list follows the result
            self.refresh(msg)
        else:
            self.info.configure(text=msg)

    def ask(self):
        t = self.ag.pending
        self.panel.pack_forget()
        self.confirm.pack(pady=10)
        details = [f"일정 {t.action} · 30초 안에 확인하세요."]
        if t.action in self.settings:
            details.append(
                t.action + (" 끄기" if self.ag.settings[t.action] else " 켜기")
            )
        if t.old:
            details.append(
                t.old[0].label() if len(t.old) == 1 else f"대상 {len(t.old)}건"
            )
            if any(r.rule != "한 번" for r in t.old):
                details.append("남은 반복 전체에 적용됩니다.")
        if t.new:
            n = t.new
            details.extend(
                [
                    n.label(),
                    n.note,
                    n.origin,
                    "프로그램 실행은 알림 후 다시 요청하고 승인하세요."
                    if any(x in n.title for x in ("실행", "켜", "열어"))
                    else "",
                    f"{n.zone} · {n.task} · 알림 {show(n.due)}",
                ]
            )
            if n.length:
                details.append("종료 " + show(n.start + n.length))
            if n.until:
                details.append("반복 종료 " + show(n.until))
            if n.count:
                details.append(f"최대 {n.count}회")
        self.info.configure(text="\n".join(s for s in details if s))
        self.yes.configure(
            text=t.action + " 확인", command=lambda: self.decide(t, True)
        )
        self.no.configure(command=lambda: self.decide(t, False))
        self.no.focus_set()
        self.app.display("follow", "일정 등록 대기" if t.new else "일정 변경 대기")
        self.timer = self.win.after(
            max(1, int((t.deadline - time.monotonic()) * 1000)),
            lambda: self.decide(t, False),
        )

    def decide(self, t, yes):
        if t is not self.ag.pending:
            return
        self.win.after_cancel(self.timer)
        self.timer = None
        ok = self.ag.decide(t, yes)
        late = time.monotonic() >= t.deadline
        self.app.context.decided(
            "적용 중" if ok else "승인 만료" if late else "사용자 취소", t
        )
        self.confirm.pack_forget()
        if self.direct:
            self.destroy()
        else:
            self.refresh("처리 중" if ok else "변경 취소")
        if not ok:
            self.app.line("울트론", "일정 변경을 취소했습니다.")

    def close(self):
        self.destroy()

    def destroy(self):
        if self.app.dialog is not self:
            return
        for timer in [self.clock, self.timer]:
            if timer:
                self.win.after_cancel(timer)
        self.ag.pending = None
        self.win.destroy()
        self.app.dialog = None
        self.app.idle()


class Notifications:
    def __init__(self, app):
        self.app = app
        self.popup = None
        self.spoken = None

    def receive(self, rows):
        a = self.app
        settings = a.agenda.settings
        if isinstance(a.dialog, ScheduleDialog) and not a.dialog.timer:
            a.dialog.refresh()
        if not a.busy and not a.dialog:
            a.idle()
        if not settings["알림"] or settings["방해 금지"]:
            return
        title = "놓친 알림" if any(r.missed for r in rows) else "알림 발생"
        text = f"{title} {len(rows)}건 · 일정 관리에서 확인하세요."
        if any(r.task == "오늘 일정" and not r.missed for r in rows):
            today = filter_rows(a.agenda.rows.values(), "오늘", time.time())
            a.line("울트론", "오늘 일정\n" + "\n".join(r.label() for r in today[:20]))
        a.line("울트론", text)
        if not a.busy and not a.dialog:
            a.display("follow", title)
        if a.tray:
            try:
                win32gui.Shell_NotifyIcon(
                    win32gui.NIM_MODIFY,
                    (
                        a.tray.hwnd,
                        1,
                        win32gui.NIF_INFO,
                        0,
                        0,
                        "",
                        text,
                        5000,
                        "OpenUltron-KR",
                        1,
                    ),
                )
            except win32gui.error:
                pass
        if self.popup:
            self.popup.destroy()
        w = self.popup = tk.Toplevel(a.root, bg="#0b1320", padx=16, pady=14)
        w.title("OpenUltron · 알림")
        w.attributes("-topmost", True)
        w.protocol("WM_DELETE_WINDOW", self.close)
        tk.Label(w, text=text, bg="#0b1320", fg="#64e5ce").pack(pady=6)
        row = tk.Frame(w)
        row.pack()

        def view():
            self.close()
            a.open_schedule("미확인")

        ttk.Button(row, text="내용 보기", command=view).pack(side="left")

        def apply(action):
            if self.popup is not w:
                return
            a.agenda.jobs.put(Change(action, tuple(rows), None, time.monotonic() + 30))
            self.close()

        choices = [("확인", "확인")] + [
            (f"{n}분 후", f"{n}분") for n in dict.fromkeys([OPTIONS["snooze"], 5, 10])
        ]
        for label, action in choices:
            ttk.Button(row, text=label, command=lambda s=action: apply(s)).pack(
                side="left"
            )
        ttk.Button(row, text="닫기", command=self.close).pack(side="left")
        if settings["음성 알림"]:
            self.spoken = (
                "설정한 타이머가 종료되었습니다."
                if all(r.seconds for r in rows)
                else "새 일정 알림이 있습니다."
            )
        if (
            self.spoken
            and a.mode == "wake"
            and a.orb.state == "idle"
            and not a.pc.request
        ):
            a.interrupt()

    def play(self):
        a = self.app
        if not self.spoken or a.dialog or a.busy or a.closed or a.pc.request:
            return False
        text, self.spoken = self.spoken, None
        if (
            not a.agenda.settings["음성 알림"]
            or a.agenda.settings["방해 금지"]
            or not a.agenda.settings["알림"]
        ):
            return False
        a.busy = True
        a.mode = "alarm"
        a.cancel.clear()
        a.last_spoken = text
        a.display("speaking", "음성 알림")

        def run():
            err = ""
            try:
                korean_voice.speak(text, cancel=a.cancel)
            except Exception:
                err = "음성 알림 오류"
            finally:
                a.events.put(("done", err))

        a.worker = threading.Thread(target=run, daemon=True)
        a.worker.start()
        return True

    def close(self):
        self.spoken = None
        if self.popup:
            self.popup.destroy()
            self.popup = None
            if not self.app.closed and not self.app.busy and not self.app.dialog:
                self.app.idle()
