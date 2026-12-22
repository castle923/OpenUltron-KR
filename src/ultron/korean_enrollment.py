"""Consent-driven voice enrollment. The HUD suspends its listener while this is open."""

import queue
import threading
import time
import tkinter as tk
from tkinter import messagebox

from ultron.server import korean_voice as voice
from ultron.server.korean_speaker import (
    LINES,
    TEST_LINE,
    THRESHOLD,
    Rejected,
    embedding,
)


class SpeakerDialog:
    def __init__(self, app):
        self.app = app
        self.profile = app.profile
        self.samples = []
        self.stop = threading.Event()
        self.events = queue.Queue()
        self.worker = None
        self.closing = False
        self.win = tk.Toplevel(app.root, bg="#0b1320", padx=20, pady=18)
        self.win.title("내 목소리 관리")
        self.win.transient(app.root)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.win.grab_set()
        self.title = tk.Label(
            self.win, bg="#0b1320", fg="#64e5ce", font=("Malgun Gothic", 14, "bold")
        )
        self.title.pack(anchor="w")
        tk.Label(
            self.win,
            bg="#0b1320",
            fg="#edf4ff",
            justify="left",
            text=(
                "직접 눌러 최대 7초 녹음합니다. 읽고 ‘녹음 끝내기’를 누르세요.\n"
                "세 문장 통과 시 등록 교체 및 인증 켜짐 · 원음은 저장하지 않습니다.\n"
                "Windows 계정으로 특징값을 암호화합니다. 재생 음성에 취약할 수 있어요."
            ),
        ).pack(anchor="w", pady=12)
        self.prompt = tk.Label(
            self.win, bg="#142336", fg="#edf4ff", pady=16, wraplength=610
        )
        self.prompt.pack(fill="x")
        self.info = tk.Label(self.win, bg="#0b1320", fg="#64e5ce", wraplength=600)
        self.info.pack(pady=12)
        row = tk.Frame(self.win, bg="#0b1320")
        row.pack(fill="x")
        self.buttons = []
        for name, action in (
            ("등록 녹음", self.record),
            ("인증 시험", lambda: self.record(True)),
            ("인증 켜기", self.toggle),
            ("등록 삭제", self.delete),
            ("닫기", self.close),
        ):
            b = tk.Button(row, text=name, command=action, padx=9, relief="flat")
            b.pack(side="left", padx=4)
            self.buttons.append(b)
        self.refresh("마이크 꺼짐 · 녹음 전 주변을 조용하게 해 주세요.")
        self.timer = self.win.after(60, self.poll)

    def refresh(self, info):
        self.app.profile_button.configure(text="목소리 · " + self.profile.state)
        self.title.configure(
            text=f"{self.profile.state}   ·   등록 진행 {len(self.samples)} / 3"
        )
        self.prompt.configure(text=LINES[len(self.samples)])
        self.info.configure(text=info)
        has = self.profile.vector is not None
        self.buttons[0].configure(
            text="다음 문장 녹음"
            if self.samples
            else ("재등록 녹음" if has else "등록 녹음")
        )
        self.buttons[2].configure(
            text="인증 끄기" if self.profile.enabled else "인증 켜기"
        )
        for i, b in enumerate(self.buttons):
            enabled = i in (0, 4) or (
                not self.samples and (has or (i == 3 and self.profile.broken))
            )
            b.configure(state="normal" if enabled else "disabled")

    def record(self, testing=False):
        if self.worker:
            self.stop.set()
            self.buttons[0].configure(state="disabled")
            self.info.configure(text="녹음 종료 중")
            return
        self.stop.clear()
        if testing:
            self.prompt.configure(text=TEST_LINE)
        self.info.configure(text="● 마이크 켜짐 · 지금 위 문장을 읽어 주세요.")
        self.buttons[0].configure(text="녹음 끝내기")
        for b in self.buttons[1:4]:
            b.configure(state="disabled")
        self.app.display("hearing", "목소리 녹음 중")
        self.win.update_idletasks()
        self.worker = threading.Thread(
            target=self.analyze, args=(testing,), daemon=True
        )
        self.worker.start()

    def analyze(self, testing):
        try:
            audio = voice.capture(self.stop, seconds=7)
            if self.closing:
                return
            self.events.put(("checking", None))
            if testing:
                self.profile.verify(audio, testing=True)
                self.events.put(("match", None))
            else:
                self.events.put(("sample", embedding(audio, enrolling=True)))
        except Rejected as e:
            self.events.put(("error", str(e)))
        except Exception:
            self.events.put(
                ("error", "마이크와 화자 모델을 확인하세요. 등록 정보는 유지됩니다.")
            )

    def poll(self):
        if self.closing:
            if self.worker and self.worker.is_alive():
                self.timer = self.win.after(60, self.poll)
            else:
                self.destroy()
            return
        while not self.events.empty():
            kind, data = self.events.get()
            if kind == "checking":
                self.info.configure(text="마이크 꺼짐 · 음질과 목소리 확인 중")
                self.app.display("thinking", "목소리 확인 중")
                self.buttons[0].configure(state="disabled")
                continue
            self.worker = None
            if kind == "error":
                self.app.display("error", "목소리 확인 실패")
                self.refresh(data)
            elif kind == "match":
                self.app.display("idle", "인증 성공")
                self.refresh(
                    f"인증 성공 · 시험 기준 {THRESHOLD:.2f}은 개인별 검증 전입니다."
                )
            else:
                self.samples.append(data)
                self.app.idle()
                if len(self.samples) < len(LINES):
                    self.refresh("음질 통과 · 다음 문장을 준비하세요.")
                else:
                    try:
                        self.profile.enroll(self.samples)
                        msg = "등록 완료 · 다른 문장으로 인증 시험을 해 보세요."
                    except Rejected as e:
                        msg = str(e)
                    except Exception:
                        msg = "저장 실패 · 기존 등록 정보를 유지합니다."
                    self.samples.clear()
                    self.refresh(msg)
        self.timer = self.win.after(60, self.poll)

    def toggle(self):
        try:
            self.profile.toggle()
            self.refresh(
                "인증이 꺼지면 음성 명령과 음성 승인이 차단됩니다."
                if not self.profile.enabled
                else "인증을 켰습니다."
            )
        except Exception:
            self.refresh("인증 설정을 저장하지 못했습니다.")

    def delete(self):
        deadline = time.monotonic() + 30
        if not messagebox.askyesno(
            "등록 삭제",
            "이 계정의 목소리 특징값을 삭제할까요? 30초 이내에 확인하세요.\n"
            "다시 등록할 때까지 음성 명령과 승인이 차단됩니다.",
            parent=self.win,
            default="no",
        ):
            return
        try:
            if time.monotonic() >= deadline:
                self.refresh("삭제 승인이 만료됐습니다.")
                return
            self.profile.delete()
            self.refresh("등록 정보를 삭제했습니다.")
        except OSError:
            self.refresh("삭제하지 못했습니다. 파일 접근 권한을 확인하세요.")

    def close(self):
        self.stop.set()
        self.closing = True
        self.info.configure(text="녹음을 취소하고 닫는 중")
        for b in self.buttons:
            b.configure(state="disabled")

    def destroy(self):
        self.win.after_cancel(self.timer)
        self.samples.clear()
        self.win.destroy()
        self.app.dialog = None
        self.app.idle()
