"""Document manager. Only the Tk event loop may approve an external action."""

import queue
import subprocess
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from ultron.server import korean_config as cfg
from ultron.server import korean_voice
from ultron.server.korean_docs import blocked
from ultron.server.korean_memory import SECRET, compact
from ultron.server.korean_pc import PATHS, Request


class DocumentDialog:
    worker = None  # Not a microphone session.

    def __init__(self, app):
        self.app = app
        self.lib = app.library
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.job = self.timer = self.ticket = None
        self.closing = False
        self.win = w = tk.Toplevel(app.root, bg="#0b1320", padx=15, pady=12)
        w.title("문서 관리 · 로컬 검색")
        w.transient(app.root)
        w.protocol("WM_DELETE_WINDOW", self.close)
        w.grab_set()
        self.info = tk.Label(
            w, bg="#0b1320", fg="#64e5ce", wraplength=710, justify="left"
        )
        self.info.pack(anchor="w", pady=5)

        def bar():
            f = tk.Frame(w, bg="#0b1320")
            f.pack(fill="x", pady=4)
            return f

        def button(f, label, fn):
            ttk.Button(f, text=label, command=fn, width=12).pack(side="left", padx=2)

        f = bar()
        self.folder = ttk.Combobox(f, state="readonly", width=40)
        self.folder.pack(side="left", expand=True, fill="x")
        button(f, "폴더 추가", self.add)
        button(f, "폴더 제거", self.remove)
        f = bar()
        button(
            f,
            "색인 / 갱신",
            lambda: self.start(
                "문서 색인 중", lambda: self.lib.index(self.stop, self.events.put)
            ),
        )
        button(f, "작업 취소", self.stop.set)
        button(f, "선택 색인 삭제", self.drop)
        button(f, "색인 초기화", self.reset)
        button(
            f,
            "제외 내역",
            lambda: self.display("\n".join(self.lib.errors[:100]) or "제외 내역 없음"),
        )
        f = bar()
        self.entry = ttk.Entry(f)
        self.entry.pack(side="left", expand=True, fill="x")
        self.entry.bind("<Return>", lambda _: self.search())
        button(f, "검색", self.search)
        button(f, "선택 요약", lambda: self.ask(False))
        button(f, "2개 비교", lambda: self.ask(True))
        self.list = tk.Listbox(
            w,
            width=90,
            height=7,
            selectmode="extended",
            exportselection=False,
            bg="#142336",
            fg="white",
            selectbackground="#236457",
        )
        self.list.pack(fill="both", expand=True, pady=5)
        self.list.bind("<<ListboxSelect>>", self.preview)
        self.text = ScrolledText(
            w,
            height=10,
            width=80,
            bg="#142336",
            fg="white",
            wrap="word",
            padx=9,
            pady=8,
        )
        self.text.pack(fill="both", expand=True)
        f = bar()
        for label in ("파일 열기", "위치 열기", "선택 읽기", "기억 요청"):
            button(f, label, lambda a=label: self.request(a))
        button(f, "닫기", self.close)
        self.confirmbar = bar()
        self.confirmbar.pack_forget()
        self.refresh()
        self.display(
            "폴더 추가 → 색인 / 갱신 → 검색 → 결과 선택 순으로 진행하세요.\n"
            "비교하려면 Ctrl을 누르고 두 문서를 선택하세요.\n"
            "읽거나 기억할 내용은 원문에서 마우스로 선택하세요."
        )
        self.poll()

    def display(self, msg):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", msg)
        self.text.configure(state="disabled")

    def refresh(self, msg=""):
        self.folder.configure(values=self.lib.roots)
        self.folder.set(self.lib.roots[0] if self.lib.roots else "")
        self.list.delete(0, "end")
        self.items = []
        for key, i, _ in self.lib.hits:
            if self.lib.valid(key):
                self.items.append((key, i))
                self.list.insert("end", self.lib.label(key, i))
        if self.lib.broken:
            msg = "색인 손상 · 초기화 전까지 원본 유지"
        self.info.configure(
            text=f"폴더 {len(self.lib.roots)}개 · 문서 {len(self.lib.docs)}개  {msg}"
        )

    def idle(self):
        return not self.job and not self.ticket and not self.closing

    def change(self, fn):
        try:
            fn()
            self.refresh()
            self.display("변경 완료 · 원본 문서는 유지됩니다.")
        except Exception:
            self.info.configure(
                text="폴더 권한, 제외 경로, 중복 또는 색인 상태를 확인하세요."
            )

    def add(self):
        if self.idle():
            folder = filedialog.askdirectory(
                parent=self.win, mustexist=True, title="검색을 허용할 로컬 폴더 선택"
            )
            if folder:
                self.change(lambda: self.lib.add(folder))

    def remove(self):
        root = self.folder.get()
        if (
            self.idle()
            and root
            and messagebox.askyesno(
                "허용 해제",
                f"{root}\n폴더 권한과 색인을 삭제할까요? 원본은 유지합니다.",
                parent=self.win,
                default="no",
            )
        ):
            self.change(lambda: self.lib.remove(root))

    def reset(self):
        if self.idle() and messagebox.askyesno(
            "색인 초기화",
            "모든 문서 색인을 지울까요? 원본과 개인 기억은 유지합니다.",
            parent=self.win,
            default="no",
        ):
            self.change(lambda: self.lib.save(self.lib.roots, {}, reset=True))

    def selected(self):
        return [
            (k, i, 1)
            for k, i in [self.items[n] for n in self.list.curselection()]
            if self.lib.valid(k)
        ]

    def drop(self):
        if not self.idle():
            return
        items = self.selected()
        if len(items) == 1:
            key = items[0][0]
            if messagebox.askyesno(
                "개별 색인 삭제",
                f"{key}\n원본은 유지하고 색인만 삭제할까요? 갱신 시 다시 추가됩니다.",
                default="no",
                parent=self.win,
            ):
                self.change(
                    lambda: self.lib.save(
                        self.lib.roots,
                        {k: v for k, v in self.lib.docs.items() if k != key},
                    )
                )

    def preview(self, _):
        if self.idle():
            items = self.selected()
            self.display(
                "\n\n".join(
                    self.lib.label(k, i) + "\n" + self.lib.docs[k]["chunks"][i][1]
                    for k, i, _ in items[:2]
                )
                or "원본 변경 · 갱신하세요."
            )

    def start(self, state, fn):
        if not self.idle():
            return
        self.stop.clear()
        self.app.display("thinking", state)
        self.info.configure(text=state)

        def run():
            try:
                result = fn()
                self.events.put(("done", result))
            except Exception:
                self.events.put(
                    ("error", "문서 처리 오류 · 경로, 색인, Ollama를 확인하세요.")
                )

        self.job = threading.Thread(target=run, daemon=True)
        self.job.start()

    def search(self):
        q = self.entry.get().strip()
        if SECRET.search(compact(q)):
            self.info.configure(text="민감정보 검색 불가")
            return

        def run():
            self.lib.search(q or "최근 문서", limit=50)
            return self.lib.listing()

        self.start("문서 검색 중", run)

    def ask(self, multi):
        if not self.idle():
            return
        hits = self.selected()
        if len(hits) != (2 if multi else 1):
            self.info.configure(text="비교는 두 항목, 요약은 한 항목을 선택하세요.")
            return
        self.lib.hits = hits
        q = "두 문서의 차이와 공통점을 비교해 줘" if multi else "이 문서를 요약해 줘"
        self.start("문서 분석 중", lambda: self.lib.answer(q, self.events.put))

    def request(self, action):
        if not self.idle():
            return
        items = self.selected()
        if len(items) != 1:
            self.info.configure(text="검색 결과 한 개를 선택하세요.")
            return
        key, i, _ = items[0]
        content = ""
        if action in ("선택 읽기", "기억 요청"):
            try:
                content = self.text.get("sel.first", "sel.last").strip()
            except tk.TclError:
                content = ""
            if (
                not content
                or content not in self.lib.docs[key]["chunks"][i][1]
                or blocked(content)
            ):
                self.info.configure(text="선택한 원문에서 안전한 문장을 지정하세요.")
                return
            if action == "기억 요청":
                msg = self.app.memory.propose("저장", "메모", content, source="문서")
                if self.app.memory.pending:
                    self.destroy()
                    self.app.manage_memory()
                else:
                    self.info.configure(text=msg)
                return
        t = self.ticket = Request(action, time.monotonic() + 30)
        if cfg.OPTIONS["approve"]:  # the owner's setting: no question
            return self.decide(t, key, content, True)
        self.info.configure(
            text=f"{action} · {key}\n{content[:100]}\n30초 안에 선택하세요."
        )
        self.app.display("follow", "문서 승인 대기")
        for title, yes in [("승인", True), ("취소", False)]:
            ttk.Button(
                self.confirmbar,
                text=title,
                command=lambda y=yes: self.decide(t, key, content, y),
            ).pack(side="left")
        self.confirmbar.pack()

    def decide(self, t, key, content, yes):
        if self.ticket is not t or not t:
            return
        self.ticket = None
        for b in self.confirmbar.winfo_children():
            b.destroy()
        self.confirmbar.pack_forget()
        self.app.idle()
        if not yes or time.monotonic() >= t.deadline or not self.lib.valid(key):
            self.info.configure(text="문서 요청 취소 또는 만료")
            return
        self.info.configure(text=t.key)
        try:
            if t.key == "선택 읽기":
                self.app.last_spoken = content
                self.start(
                    "음성 답변 재생",
                    lambda: korean_voice.speak(content, cancel=self.stop),
                )
            elif t.key == "위치 열기":
                subprocess.Popen([str(PATHS["explorer"]), "/select,", key], shell=False)
            elif Path(key).suffix.lower() in (
                ".txt",
                ".md",
                ".markdown",
                ".csv",
                ".json",
            ):
                subprocess.Popen([str(PATHS["notepad"]), key], shell=False)
            else:
                self.display(
                    "\n\n".join(
                        loc + "\n" + s for loc, s in self.lib.docs[key]["chunks"]
                    )
                )
        except OSError:
            self.info.configure(text="열기 실패 · 프로그램과 권한을 확인하세요.")

    def poll(self):
        if self.ticket and time.monotonic() >= self.ticket.deadline:
            self.decide(self.ticket, "", "", False)
        while not self.events.empty():
            event = self.events.get()
            if isinstance(event, str):
                self.info.configure(text=event)
                if event.endswith("중"):
                    self.app.display("thinking", event)
            else:
                state, msg = event
                self.job = None
                self.refresh()
                self.display(msg or "재생 완료")
                if msg == "검색 결과 없음":
                    state = "empty"
                self.app.display(
                    "error" if state == "error" else "paused",
                    {"error": "문서 처리 오류", "empty": "검색 결과 없음"}.get(
                        state, "처리 완료"
                    ),
                )
        if self.closing and not self.job:
            self.destroy()
        else:
            self.timer = self.win.after(90, self.poll)

    def close(self):
        self.stop.set()
        self.ticket = None
        self.closing = True
        if not self.job:
            self.destroy()
        else:
            self.info.configure(text="작업 종료 대기 중")

    def destroy(self):
        if self.app.dialog is self:
            self.win.after_cancel(self.timer)
            self.win.destroy()
            self.app.dialog = None
            self.app.idle()
