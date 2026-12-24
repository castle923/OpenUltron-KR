"""Screen-only memory management and time-limited confirmation."""

import time
import tkinter as tk
from tkinter import ttk

from ultron.server.korean_memory import ERROR, FIELDS


class MemoryDialog:
    worker = None

    def __init__(self, app):
        self.app = app
        self.mem = m = app.memory
        self.direct = m.pending is not None
        self.timer = None
        self.win = w = tk.Toplevel(app.root, bg="#0b1320", padx=16, pady=14)
        w.title("장기 기억 관리")
        w.transient(app.root)
        w.protocol("WM_DELETE_WINDOW", self.close)
        w.grab_set()
        self.info = tk.Label(
            w, bg="#0b1320", fg="#64e5ce", wraplength=580, justify="left"
        )
        self.info.pack(anchor="w", pady=8)
        self.panel = p = tk.Frame(w, bg="#0b1320")
        top = tk.Frame(p, bg="#0b1320")
        top.pack(fill="x")
        self.query = tk.Entry(top)
        self.query.pack(side="left", fill="x", expand=True)
        self.query.bind("<Return>", lambda _: self.refresh())
        self.filter = ttk.Combobox(
            top, values=["전체", *FIELDS], width=14, state="readonly"
        )
        self.filter.current(0)
        self.filter.pack(side="left", padx=6)
        self.filter.bind("<<ComboboxSelected>>", lambda _: self.refresh())
        ttk.Button(top, text="검색", command=self.refresh).pack(side="left")
        self.toggle = ttk.Button(
            top, command=lambda: self.request("끄기" if m.enabled else "켜기")
        )
        self.toggle.pack(side="right")
        self.list = tk.Listbox(
            p,
            width=70,
            height=10,
            exportselection=False,
            bg="#142336",
            fg="white",
            selectbackground="#236457",
        )
        self.list.pack(fill="both", expand=True, pady=10)
        self.list.bind("<<ListboxSelect>>", self.select)
        self.field = ttk.Combobox(p, values=list(FIELDS), state="readonly")
        self.field.set("메모")
        self.field.pack(anchor="w")
        self.value = tk.Text(p, height=4, width=60, wrap="char")
        self.value.pack(fill="x", pady=8)
        bar = tk.Frame(p)
        bar.pack()
        for action in ("저장", "수정", "삭제", "전체 삭제"):
            ttk.Button(bar, text=action, command=lambda a=action: self.request(a)).pack(
                side="left"
            )
        ttk.Button(bar, text="닫기", command=self.close).pack(side="left")
        self.buttons = tk.Frame(w)
        self.yes = ttk.Button(self.buttons)
        self.yes.pack(side="left")
        self.no = ttk.Button(self.buttons, text="취소")
        self.no.pack(side="left")
        if self.direct:
            self.confirm()
        else:
            self.refresh()

    def refresh(self, msg=""):
        m = self.mem
        self.panel.pack(fill="both", expand=True)
        self.value.delete("1.0", "end")
        self.list.delete(0, "end")
        self.ids = m.find(self.query.get(), self.filter.get())
        for i in self.ids:
            key, val, src = m.rows[i]
            self.list.insert("end", f"{key}  ·  {val[:35]}  ({src})")
        self.toggle.configure(text="기억 끄기" if m.enabled else "기억 켜기")
        state = (
            f"{len(self.ids)}건 표시 / 전체 {len(m.rows)}건"
            if m.enabled
            else "장기 기억 꺼짐"
        )
        self.info.configure(text=ERROR if m.failed else state + "   " + msg)

    def select(self, _):
        if self.list.curselection():
            key, val, _ = self.mem.rows[self.ids[self.list.curselection()[0]]]
            self.field.set(key)
            self.value.delete("1.0", "end")
            self.value.insert("1.0", val)

    def request(self, action):
        i = None
        if action in ("수정", "삭제") and self.list.curselection():
            i = self.ids[self.list.curselection()[0]]
        args = (
            (self.field.get(), self.value.get("1.0", "end"))
            if action in ("저장", "수정")
            else ("", "")
        )
        msg = self.mem.propose(action, *args, index=i)
        if self.mem.pending:
            self.confirm()
        elif msg.endswith("완료"):  # approvals are off: it is already saved
            self.app.history.clear()
            self.refresh(msg)
        else:
            self.info.configure(text=msg)

    def confirm(self):
        t = self.mem.pending
        self.panel.pack_forget()
        self.buttons.pack(pady=10)
        detail = t.field + "  " + t.value
        if t.index is not None:
            old = self.mem.rows[t.index]
            detail = "기존 " + old[0] + " · " + old[1] + "\n" + detail
        if t.action == "전체 삭제":
            detail = (
                f"기억 {len(self.mem.rows)}건을 모두 삭제합니다. 복구할 수 없습니다."
            )
        self.info.configure(text=f"기억 {t.action} · 30초 안에 확인하세요.\n{detail}")
        self.app.display("follow", "기억 " + t.action + " 승인 대기")
        self.yes.configure(
            text=t.action + " 확인", command=lambda: self.decide(t, True)
        )
        self.no.configure(command=lambda: self.decide(t, False))
        self.no.focus_set()
        self.timer = self.win.after(
            max(1, int((t.deadline - time.monotonic()) * 1000)),
            lambda: self.decide(t, False),
        )

    def decide(self, t, yes):
        if t is not self.mem.pending:
            return
        self.win.after_cancel(self.timer)
        self.timer = None
        self.buttons.pack_forget()
        self.app.display("thinking", "기억 처리 중")
        msg = self.mem.decide(t, yes)
        self.app.context.decided(
            "작업 완료"
            if msg.endswith("완료")
            else "사용자 취소"
            if "취소" in msg
            else "작업 실패",
            t,
        )
        if yes:
            self.app.history.clear()
        if self.direct:
            self.app.line("울트론", msg)
            self.destroy()
        else:
            self.refresh(msg)
        self.app.display("error" if msg == ERROR else "idle", msg)

    def close(self):
        self.destroy()

    def destroy(self):
        if self.app.dialog is not self:
            return
        if self.timer:
            self.win.after_cancel(self.timer)
        self.mem.pending = None
        self.win.destroy()
        self.app.dialog = None
        self.app.idle()
