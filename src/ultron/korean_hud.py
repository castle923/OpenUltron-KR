"""Korean, local-only desktop window for OpenUltron."""

import os
import queue
import threading
import tkinter as tk
from tkinter.scrolledtext import ScrolledText

from ultron.server import korean_voice as voice
from ultron.server.ultron_brain import reply

BG, PANEL, WHITE, MINT = "#0b1320", "#142336", "#edf4ff", "#64e5ce"


class Hud:
    def __init__(self, root):
        os.environ["ULTRON_KR_LOCAL"] = "1"
        self.root = root
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.history = []
        self.busy = False
        root.title("OpenUltron · 한국어 개인 비서")
        root.geometry("660x590")
        root.minsize(530, 480)
        root.configure(bg=BG, padx=24, pady=20)
        root.option_add("*Font", "{Malgun Gothic} 11")
        root.protocol("WM_DELETE_WINDOW", self.close)
        top = tk.Frame(root, bg=BG)
        top.pack(fill="x")
        tk.Label(top, text="ULTRON", font=("Segoe UI", 20, "bold"),
                 bg=BG, fg=WHITE).pack(side="left")
        tk.Label(top, text="LOCAL   /   qwen3:8b", font=("Consolas", 11),
                 bg=BG, fg=MINT).pack(side="right")
        self.status = tk.StringVar(value="대기 중  ·  마이크 꺼짐")
        tk.Label(root, textvariable=self.status, fg=MINT, bg=BG).pack(anchor="w", pady=10)
        self.log = ScrolledText(root, bg=PANEL, fg=WHITE, wrap="char", state="disabled",
                                relief="flat", padx=18, pady=15, spacing2=5, height=6)
        self.log.tag_configure("나", foreground="#a4b9ff")
        self.log.tag_configure("울트론", foreground=MINT)
        self.log.pack(fill="both", expand=True)
        self.line("울트론", "안녕하세요. 무엇을 도와드릴까요?\n“지금 GPU 메모리 얼마나 남았어?”라고 물어보세요.")
        row = tk.Frame(root, bg=BG)
        row.pack(fill="x", pady=14)
        self.mic = tk.Button(row, text="●  말하기", command=self.toggle, bg=PANEL, fg=MINT,
                             relief="flat", padx=14, pady=6)
        self.mic.pack(side="left")
        self.read = tk.BooleanVar(value=True)
        tk.Checkbutton(row, text="답변 읽기", variable=self.read, bg=BG, fg=WHITE,
                       selectcolor=PANEL, activebackground=BG, activeforeground=WHITE
                       ).pack(side="right")
        self.send = tk.Button(root, text="보내기", command=self.submit, bg=MINT,
                              fg=BG, relief="flat", padx=18, pady=8)
        self.send.pack(side="right")
        self.entry = tk.Entry(root, bg=PANEL, fg=WHITE, insertbackground=MINT, relief="flat")
        self.entry.pack(side="left", fill="x", expand=True, ipady=10, padx=(0, 10))
        self.entry.bind("<Return>", lambda _: self.submit())
        self.entry.focus_set()
        self.poll()

    def line(self, role, text):
        self.log.configure(state="normal")
        self.log.insert("end", role + "\n", role)
        self.log.insert("end", text + "\n\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def submit(self):
        text = self.entry.get().strip()
        if text and not self.busy:
            self.entry.delete(0, "end")
            self.start(text)

    def toggle(self):
        if self.busy:
            self.stop.set()
            self.mic.configure(state="disabled", text="●  말하기")
            self.status.set("음성을 인식하고 있습니다.")
        else:
            self.start(None)

    def start(self, text):
        self.busy = True
        self.stop.clear()
        self.send.configure(state="disabled")
        if text is None:
            self.mic.configure(text="■  녹음 끝내기")
            self.status.set("듣는 중  ·  최대 12초 후 자동 종료")
        else:
            self.mic.configure(state="disabled")
            self.status.set("답변을 준비하고 있습니다.")
        threading.Thread(target=self.process, args=(text, self.read.get()), daemon=True).start()

    def process(self, text, read):
        emit = self.events.put
        status = "대기 중  ·  마이크 꺼짐"
        try:
            if text is None:
                status = "마이크와 Whisper 설치 상태를 확인해 주세요."
                text = voice.listen(self.stop, lambda: emit(("recorded", "")))
                if not text:
                    status = "말소리를 인식하지 못했습니다. 다시 시도해 주세요."
                    return
            emit(("나", text))
            status = "답변을 만들지 못했습니다. 다시 시도해 주세요."
            messages = self.history + [{"role": "user", "content": text}]
            result, _ = reply("local", messages)
            self.history = (messages + [{"role": "assistant", "content": result}])[-10:]
            emit(("울트론", result))
            if read:
                status = "음성 출력 실패  ·  Windows Heami 음성을 확인해 주세요."
                voice.speak(result)
            status = "대기 중  ·  마이크 꺼짐"
        except Exception as exc:
            status += f" ({type(exc).__name__})"
        finally:
            emit(("done", status))

    def poll(self):
        while not self.events.empty():
            role, text = self.events.get()
            if role == "recorded":
                self.mic.configure(state="disabled", text="●  말하기")
                self.status.set("음성을 인식하고 있습니다.")
            elif role == "done":
                self.busy = False
                self.status.set(text)
                self.send.configure(state="normal")
                self.mic.configure(state="normal", text="●  말하기")
            else:
                self.mic.configure(state="disabled", text="●  말하기")
                self.line(role, text)
                self.status.set("답변 준비 중" if role == "나" else "답변 재생 중")
        self.timer = self.root.after(60, self.poll)

    def close(self):
        self.stop.set()
        self.root.after_cancel(self.timer)
        self.root.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    Hud(window)
    window.mainloop()
