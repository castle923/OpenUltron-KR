"""Local desktop preferences and redacted component checks."""

import shutil
import tempfile
import threading
import time
import tkinter as tk
from tkinter import ttk

import httpx
import psutil
import pythoncom
import win32api
from win32com.client import Dispatch

from ultron.korean_access import scroll
from ultron.server import korean_config as cfg
from ultron.server import korean_voice as voice
from ultron.server.korean_pc import status
from ultron.server.korean_speaker import check_model


def microphones():
    return {
        i: d["name"]
        for i, d in enumerate(voice.sd.query_devices())
        if d["max_input_channels"]
    }


def diagnose(app):
    results = []

    def check(name, fn, hint):
        try:
            ok = bool(fn())
        except Exception:
            ok = False
        results.append(name + " · " + ("정상" if ok else hint))

    def writable():
        cfg.FILE.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=cfg.FILE.parent):
            return True

    check("사용자 저장소", writable, "폴더 쓰기 권한 확인")
    check("Whisper small", voice.model_path, "로컬 모델 파일 확인")
    check_model.cache_clear()
    check("WeSpeaker", lambda: check_model() is None, "모델 경로와 무결성 확인")
    check(
        "입력",
        lambda: voice.sd.query_devices(
            None if cfg.OPTIONS["mic"] == -1 else cfg.OPTIONS["mic"], "input"
        ),
        "마이크 선택 확인",
    )
    check("출력", lambda: voice.sd.query_devices(kind="output"), "기본 출력 장치 확인")
    pythoncom.CoInitialize()
    try:
        check(
            "Heami",
            lambda: any(
                "Heami" in v.GetDescription()
                for v in Dispatch("SAPI.SpVoice").GetVoices()
            ),
            "Windows 한국어 음성 설치 확인",
        )
    finally:
        pythoncom.CoUninitialize()
    models = set()

    def ollama():
        data = (
            httpx.get("http://127.0.0.1:11434/api/tags", trust_env=False, timeout=2)
            .raise_for_status()
            .json()
        )
        models.update(m["name"] for m in data["models"])
        return True

    check(
        "Ollama",
        ollama,
        "로컬 서비스 확인" if shutil.which("ollama") else "설치 및 서비스 확인",
    )
    for model in ["qwen3:8b", "bge-m3:latest"]:
        check(model, lambda m=model: m in models, "서비스와 모델 설치 확인")
    results.append(status(["cpu", "ram", "gpu", "vram"]))
    app.events.put(("health", "\n".join(results)))


def begin(app):
    if app.checker and app.checker.is_alive():
        return

    def run():
        try:
            diagnose(app)
        except Exception:
            app.events.put(
                ("health", "점검 오류 · 장치와 서비스 상태를 확인하고 다시 점검하세요.")
            )

    app.checker = threading.Thread(target=run, daemon=True)
    app.checker.start()


def report(a):
    p = psutil.Process()
    data = {
        "설정": a.config_error,
        "기억": a.memory.failed,
        "문서": a.library.broken,
        "일정": a.agenda.error,
        "화자": a.profile.broken,
        "트레이": not a.tray,
    }
    state = " · ".join(k + (" 확인 필요" if v else " 정상") for k, v in data.items())
    return (
        f"OpenUltron-KR 1.0 RC · 실행 중 · {time.strftime('%H:%M:%S')}\n"
        f"HUD {p.memory_info().rss / 2**20:.0f} MiB · 스레드 {p.num_threads()}"
        f" · 핸들 {p.num_handles()}\n"
        f"{state}\n최근 오류 · {a.last_error or '없음'}"
        f"\n최근 정상 처리 · {a.last_ok}\n{a.health}"
    )


def apply(a):
    v = cfg.OPTIONS
    a.read.set(v["read"])
    a.restyle()
    o = a.orb
    o.win.attributes("-topmost", v["top"])
    if o.visible != v["visible"]:
        o.toggle()
    # Size or motion may have changed: render the frames again.
    o.size = round(v["size"] * o.k)
    o.cancel()
    o.frames.clear()
    o.index = 0
    o.canvas.configure(height=o.size + 6)
    o.canvas.coords(o.image, round(72 * o.k), o.size // 2 + 3)
    if o.visible and o.state:
        o.animate()


def restore(a):
    v = cfg.OPTIONS
    apply(a)
    for win, key in [(a.root, "window"), (a.orb.win, "orb")]:
        if v[key]:
            win.geometry(v[key])
            win.update_idletasks()
            if not win32api.MonitorFromPoint(
                (win.winfo_x() + 40, win.winfo_y() + 20), 0
            ):
                win.geometry("+80+80")


class Settings:
    worker = None

    def __init__(self, app):
        self.app = app
        self.timer = None
        self.win = w = tk.Toplevel(app.root)
        w.title("OpenUltron · 설정과 진단")
        w.transient(app.root)
        w.protocol("WM_DELETE_WINDOW", self.close)
        w.grab_set()
        tabs = ttk.Notebook(w)
        self.fields = {}

        def page(title):
            outer, frame = scroll(tabs, padding=14)
            tabs.add(outer, text=title)
            return frame

        def field(frame, key, title, choices=None):
            row = ttk.Frame(frame)
            row.pack(fill="x", pady=4)
            ttk.Label(row, text=title, width=27).pack(side="left")
            val = cfg.OPTIONS[key]
            if isinstance(val, bool):
                var = tk.BooleanVar(value=val)
                control = ttk.Checkbutton(row, variable=var, text="사용")
            else:
                var = tk.StringVar(value=str(val))
                if choices:
                    control = ttk.Combobox(
                        row,
                        textvariable=var,
                        values=choices,
                        state="readonly",
                        width=27,
                    )
                elif key in cfg.LIMITS:
                    lo, hi = cfg.LIMITS[key]
                    control = ttk.Spinbox(
                        row, textvariable=var, from_=lo, to=hi, width=12
                    )
                else:
                    control = ttk.Entry(row, textvariable=var, width=30)
            control.pack(side="left")
            self.fields[key] = var

        general = page("화면 · 접근성")
        field(general, "theme", "색상 테마", ["남색", "고대비"])
        for key, label in [
            ("font", "글자 크기(9~20)"),
            ("motion", "위젯 움직임"),
            ("size", "원형 위젯 크기"),
            ("visible", "위젯 표시"),
            ("top", "위젯 항상 위"),
            ("hide", "X 버튼으로 트레이에 숨기기"),
        ]:
            field(general, key, label)
        ttk.Label(
            general,
            text="창 크기와 위치, 글자 크기는 종료할 때 자동으로 기억합니다."
            "\n글자 크기는 Ctrl+＋/－, 키보드 사용법은 F1로 볼 수 있습니다."
            "\n완전 종료는 트레이 메뉴에서 선택하세요.",
        ).pack(anchor="w", pady=10)
        ai = page("AI")
        for key, label in [
            ("tokens", "Qwen 답변 최대 토큰"),
            ("timeout", "일반 대화 제한 시간(초)"),
        ]:
            field(ai, key, label)
        ttk.Label(
            ai,
            text="모든 AI 처리는 이 PC의 Ollama(qwen3:8b, bge-m3)에서만 합니다.",
        ).pack(anchor="w", pady=10)
        audio = page("음성 · 알림")
        try:
            devices = microphones()
        except Exception:
            devices = {}
        self.devices = devices
        labels = {
            -1: "-1  Windows 기본 장치",
            **{i: f"{i}  {n}" for i, n in devices.items()},
        }
        field(audio, "mic", "입력 장치", list(labels.values()))
        self.fields["mic"].set(labels.get(cfg.OPTIONS["mic"], "연결 해제 · 다시 선택"))
        try:
            output = voice.sd.query_devices(kind="output")["name"]
        except Exception:
            output = "기본 장치를 확인하세요."
        ttk.Label(audio, text="Windows 기본 출력  " + output, wraplength=500).pack(
            anchor="w", pady=8
        )
        for key, label in [
            ("rate", "Heami 속도"),
            ("volume", "Heami 음량"),
            ("read", "답변 읽기"),
            ("lead", "새 일정 기본 사전 알림(분)"),
            ("snooze", "빠른 다시 알림(분)"),
            ("follow", "연속 대화 대기(초 · 0은 끔)"),
        ]:
            field(audio, key, label)
        self.fields["read"].set(app.read.get())
        self.fields["visible"].set(app.orb.visible)
        ttk.Label(
            audio,
            text="마이크와 호출어는 시작할 때 꺼집니다. 트레이에서 직접 켜세요."
            "\n연속 대화는 호출어 감지 중에만 동작하고 발화마다 화자 인증합니다.",
        ).pack(pady=5)
        privacy = page("개인정보")
        field(privacy, "logging", "진단 이벤트 기록")
        field(privacy, "approve", "승인 없이 바로 실행")
        field(privacy, "memory", "장기 기억 폴더(비우면 기본)")
        field(privacy, "keep", "기억 보관(개월 · 0은 계속)")
        ttk.Label(
            privacy,
            text="‘승인 없이 바로 실행’을 켜면 프로그램 열기, 일정·기억 저장과 삭제, 문서 열기를"
            " 묻지 않고 실행합니다.\n기억 폴더는 다시 시작한 뒤 적용되고 기존 기억은 옮기지 않습니다."
            " 폴더의 드라이브가 연결되지 않으면 기억을 쓰지 않습니다.\n보관 기간이 지난 기억은"
            " 삭제하고 날짜·분류·앞 20자만 남깁니다(“삭제 기록 보여 줘”).",
            wraplength=520,
        ).pack(anchor="w", pady=4)
        ttk.Label(
            privacy,
            text="진단 기록은 발생 시각과 종류만 최근 7일, 최대 200건까지 갱신합니다."
            "\n일정 제목과 개인정보는 알림 음성으로 읽지 않습니다.\n저장 위치  "
            + str(cfg.FILE.parent),
            wraplength=520,
        ).pack(anchor="w", pady=8)
        for label, fn in [
            (f"목소리 인증 · {app.profile.state}", app.manage_voice),
            (
                "장기 기억 · " + ("켜짐" if app.memory.enabled else "꺼짐"),
                app.manage_memory,
            ),
            (f"문서 허용 폴더 · {len(app.library.roots)}개", app.documents.invoke),
            ("일정 · 음성 알림 · 방해 금지", app.open_schedule),
        ]:
            ttk.Button(privacy, text=label, command=lambda f=fn: self.open(f)).pack(
                fill="x", pady=4
            )
        diag = page("진단")
        self.info = ttk.Label(diag, wraplength=540, justify="left")
        self.info.pack(anchor="w")
        self.refresh()
        ttk.Button(diag, text="다시 점검", command=lambda: begin(app)).pack(side="left")
        ttk.Button(diag, text="진단 내용 복사", command=self.copy).pack(side="right")
        self.note = ttk.Label(
            w,
            text=app.config_error or "변경 사항은 저장 확인 후 적용됩니다.",
            wraplength=530,
        )
        # Packed before the pages: on a small screen the pages give way, not these.
        row = ttk.Frame(w)
        row.pack(side="bottom", fill="x")
        self.save = ttk.Button(row, text="설정 저장", command=self.request)
        self.save.pack(side="right", padx=14, pady=10)
        ttk.Button(row, text="취소", command=self.close).pack(side="right")
        self.note.pack(side="bottom", padx=12)
        tabs.pack(padx=14, pady=10, fill="both", expand=True)

    def open(self, fn):
        self.close()
        fn()

    def refresh(self):
        self.info.configure(text=report(self.app))

    def copy(self):
        try:
            self.win.clipboard_clear()
            self.win.clipboard_append(report(self.app))
            self.note.configure(text="진단 내용을 복사했습니다.")
        except tk.TclError:
            self.note.configure(text="클립보드를 사용할 수 없습니다.")

    def request(self):
        a = self.app
        if a.config_error:
            return
        try:
            values = {
                k: int(var.get().split()[0])
                if k == "mic"
                else type(cfg.DEFAULTS[k])(var.get())
                for k, var in self.fields.items()
            }
            if values["mic"] != -1 and values["mic"] not in self.devices:
                raise ValueError
            values["window"] = a.root.geometry()
            values["orb"] = f"+{a.orb.win.winfo_x()}+{a.orb.win.winfo_y()}"
            cfg.validate(values)
        except (ValueError, IndexError, tk.TclError):
            self.note.configure(text="설정 범위 또는 장치 번호를 확인하세요.")
            return
        if self.timer and time.monotonic() < self.deadline and self.snapshot == values:
            try:
                cfg.save(values)
            except OSError:
                self.note.configure(
                    text="저장 실패 · 파일 권한과 여유 공간을 확인하세요."
                )
                return
            apply(a)
            cfg.record("설정 저장")
            self.close()
            return
        if self.timer:
            self.win.after_cancel(self.timer)
        self.snapshot = values
        self.deadline = time.monotonic() + 30
        self.timer = self.win.after(30000, self.close)
        self.note.configure(text="설정과 창 위치를 저장할까요? 30초 후 취소됩니다.")
        self.save.configure(text="저장 확인")

    def close(self):
        if self.app.dialog is self:
            if self.timer:
                self.win.after_cancel(self.timer)
            self.win.destroy()
            self.app.dialog = None
            self.app.idle()

    destroy = close
