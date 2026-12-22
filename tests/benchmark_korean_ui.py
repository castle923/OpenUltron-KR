"""Goal 12 visual checks on the real HUD window, disposable state, no model.

    python tests/benchmark_korean_ui.py <output folder> [shots|orb|dpi|dialogs] [scale]

shots: one PNG per orb state, theme and screen (PrintWindow, so nothing has to be in front).
orb:   CPU and memory of each orb state, with and without motion.
dpi:   the layout at 100/125/150/200 % and at the largest font, checked for clipped widgets.
dialogs: every dialog in both themes: a PNG, the lowest text contrast and the
       names a screen reader is given in Tab order.
scale: build the whole HUD as Windows would at that display scale (1.5 = 150 %).
"""

import ctypes
import json
import os
import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

import psutil
import win32gui
import win32ui
from PIL import Image

STATES = [
    ("paused", "마이크 꺼짐"),
    ("idle", "호출어 대기 중"),
    ("hearing", "듣는 중"),
    ("verifying", "화자 인증 중"),
    ("thinking", "답변 준비 중"),
    ("planning", "작업 계획 중"),
    ("approval", "승인 대기"),
    ("speaking", "답변 재생 중"),
    ("error", "오류 · 마이크 꺼짐"),
]
ANSWER = (
    "설계 마감일은 금요일입니다.\n[1] sample/은하수 계획서.txt · 1\n"
    "“설계 마감일은 금요일입니다.”\n\n담당자는 개발팀입니다.\n"
    "[2] sample/은하수 계획서.txt · 2\n“담당자는 개발팀입니다.”"
)
LONG = "\n".join(
    [
        "긴 답변은 처음 몇 줄만 보이고 ‘펼치기’로 나머지를 봅니다.",
        "- 목록 항목 하나",
        "- 목록 항목 둘",
        "```",
        "print('코드는 고정폭 글꼴로 표시합니다')",
        "```",
        *[f"{n}번째 줄입니다. 가나다라마바사 아자차카타파하." for n in range(1, 30)],
    ]
)


def grab(win, path):
    """The window as Windows draws it, even when another window covers it."""
    win.update()
    hwnd = win32gui.GetParent(win.winfo_id()) or win.winfo_id()
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    w, h = right - left, bottom - top
    dc = win32gui.GetWindowDC(hwnd)
    src = win32ui.CreateDCFromHandle(dc)
    mem = src.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap()
    bmp.CreateCompatibleBitmap(src, w, h)
    mem.SelectObject(bmp)
    ctypes.windll.user32.PrintWindow(hwnd, mem.GetSafeHdc(), 2)
    info = bmp.GetInfo()
    Image.frombuffer(
        "RGB", (info["bmWidth"], info["bmHeight"]), bmp.GetBitmapBits(True),
        "raw", "BGRX", 0, 1,
    ).save(path)
    win32gui.DeleteObject(bmp.GetHandle())
    mem.DeleteDC()
    src.DeleteDC()
    win32gui.ReleaseDC(hwnd, dc)


def clipped(root):
    """Widgets that reach outside their parent or the window."""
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
                or c.winfo_width() < c.winfo_reqwidth() and not c.pack_info().get("expand")
            ):
                bad.append(f"{c.winfo_class()} {c.cget('text') if 'text' in c.keys() else ''}")
            walk(c)

    walk(root)
    return bad


def luminance(root, colour):
    def channel(v):
        v /= 65535
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(v) for v in root.winfo_rgb(colour))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(win):
    """The lowest text contrast in a window, with the widget that has it."""
    from tkinter import ttk

    style, worst = ttk.Style(win), (99.0, "")

    def walk(w):
        nonlocal worst
        for c in w.winfo_children():
            kind = c.winfo_class()
            if kind.startswith("T") and kind != "Text" and kind != "Toplevel":
                state = c.state() if hasattr(c, "state") else ()
                fg = style.lookup(kind, "foreground", state)
                field = kind in ("TEntry", "TSpinbox", "TCombobox")
                bg = style.lookup(kind, "fieldbackground" if field else "background", state)
            elif "fg" in c.keys():
                fg, bg = c.cget("fg"), c.cget("bg")
            else:
                fg = None
            if fg and bg and c.winfo_ismapped() and kind not in ("TFrame", "TNotebook"):
                a, b = sorted((luminance(win, str(fg)), luminance(win, str(bg))))
                ratio = (b + 0.05) / (a + 0.05)
                if ratio < worst[0]:
                    text = c.cget("text") if "text" in c.keys() else ""
                    worst = (round(ratio, 1), f"{kind} {text}"[:40])
            walk(c)

    walk(win)
    return worst


def spoken(win):
    """What each control says when Tab reaches it."""
    from ultron import korean_access as access

    names, w = [], win
    for _ in range(60):
        w = w.tk_focusNext()
        if w is None or w.winfo_toplevel() is not win or w in names:
            break
        names.append(w)
    return [access.describe(w) for w in names]


def run(d, out, what, scale=1.0):
    os.environ["LOCALAPPDATA"] = str(d)
    from ultron.korean_hud import Hud
    from ultron.server import korean_config as cfg
    from ultron.server import korean_context as kc
    from ultron.server import korean_pc as pc

    assert cfg.FILE.is_relative_to(d)
    root = tk.Tk()
    root.tk.call("tk", "scaling", float(root.tk.call("tk", "scaling")) * scale)
    a = Hud(root)
    a.initialize()
    a.read.set(False)
    proc = psutil.Process()
    result = {}

    def wait(check=lambda: False, seconds=30):
        end = time.monotonic() + seconds
        while not check() and time.monotonic() < end:
            root.update()
            time.sleep(0.01)
        root.update()

    try:
        wait(lambda: not a.checker.is_alive())
        if what in ("all", "shots"):
            a.line("나", "은하수 계획서에서 마감일 찾아줘")
            a.answering = True
            a.line("울트론", ANSWER)
            a.line("울트론", LONG)
            a.answering = False
            a.line("울트론", "2단계 승인 대기 · 계산기 실행해 줘\n화면에서 승인 또는 취소를 선택하세요.")
            for theme in ("남색", "고대비"):
                cfg.OPTIONS["theme"] = theme
                a.restyle()
                for state, title in STATES:
                    a.display(state, title)
                    wait(seconds=0.5)
                    grab(a.orb.win, out / f"orb-{theme}-{state}.png")
                a.chat.pick(a.chat.order[-3])
                a.chat.sources()
                grab(root, out / f"chat-{theme}-sources.png")
                a.chat.sources()
                a.chat.pick(a.chat.order[-2])
                a.chat.fold()
                a.log.see("end")
                grab(root, out / f"chat-{theme}-expanded.png")
                a.chat.fold()
                with patch.object(pc, "select_tool", return_value=("open_app", "calculator")):
                    a.start("계산기 실행해 줘")
                    wait(lambda: not a.busy and a.pc.request)
                steps = [
                    kc.Step(1, "상태", "CPU 사용률 알려줘", (), "조회", kc.DONE),
                    kc.Step(2, "실행", "계산기 실행해 줘", (), "승인 필요", kc.WAIT),
                    kc.Step(3, "일정", "10분 타이머 설정해줘", (), "승인 필요", kc.READY),
                    kc.Step(4, "문서", "회의록 찾아줘", (), "조회", kc.FAIL),
                    kc.Step(5, "대화", "결과를 정리해줘", (4,), "조회", kc.SKIP),
                ]
                a.context.plan = kc.Plan("데모", steps, time.time(), ticket=a.pc.request)
                wait(seconds=0.3)
                a.log.see("end")
                grab(root, out / f"plan-{theme}.png")
                a.cancel_current()
                wait(seconds=0.3)
                grab(root, out / f"plan-{theme}-cancelled.png")
                a.board.clear()
            cfg.OPTIONS["theme"] = "남색"
            a.restyle()
            a.open_settings()
            wait(seconds=0.5)
            grab(a.dialog.win, out / "settings.png")
            a.dialog.close()
            result["화면 캡처"] = len(list(out.glob("*.png")))
        if what in ("all", "dialogs"):
            from ultron.korean_hud import DocumentDialog

            rows = {}
            for theme in ("남색", "고대비"):
                cfg.OPTIONS["theme"] = theme
                a.restyle()
                for name, show in [
                    ("설정", a.open_settings),
                    ("일정", a.open_schedule),
                    ("문서", lambda: a.manage_voice(DocumentDialog)),
                    ("기억", a.manage_memory),
                    ("목소리", a.manage_voice),
                ]:
                    show()
                    wait(lambda: a.dialog, 5)
                    wait(seconds=0.5)
                    win = a.dialog.win
                    win.focus_force()
                    first = win.tk_focusNext()
                    if first:
                        first.focus_force()
                    wait(seconds=0.3)
                    grab(win, out / f"dialog-{theme}-{name}-x{scale}.png")
                    rows[f"{theme} {name}"] = {
                        "최저 대비": contrast(win),
                        "크기": win.geometry().split("+")[0],
                        "잘린 위젯": clipped(win),
                        "읽는 이름": spoken(win),
                    }
                    a.dialog.close()
                    wait(lambda: not a.dialog, 5)
                grab(root, out / f"main-{theme}-x{scale}.png")
                grab(a.orb.win, out / f"orb-{theme}-x{scale}.png")
                rows[f"{theme} 주 화면"] = {
                    "크기": root.geometry().split("+")[0],
                    "잘린 위젯": clipped(root),
                    "오브": f"{a.orb.win.winfo_width()}x{a.orb.win.winfo_height()}",
                    "읽는 이름": spoken(root),
                }
            cfg.OPTIONS["theme"] = "남색"
            a.restyle()
            result["대화상자"] = rows
        if what in ("all", "dpi"):
            base = float(root.tk.call("tk", "scaling"))
            rows = {}
            for scale, font in [(1, 11), (1.25, 11), (1.5, 11), (2, 11), (1, 20), (1.5, 20)]:
                root.tk.call("tk", "scaling", base * scale)
                cfg.OPTIONS["font"] = font
                a.restyle()
                wait(seconds=0.3)
                name = f"{int(scale * 100)}%-글자{font}"
                grab(root, out / f"dpi-{name}.png")
                rows[name] = {
                    "창": root.geometry().split("+")[0],
                    "잘린 위젯": clipped(root),
                }
            root.tk.call("tk", "scaling", base)
            cfg.OPTIONS["font"] = 11
            a.restyle()
            result["배치"] = rows
        if what in ("all", "orb"):
            rows = {}
            for motion in (True, False):
                cfg.OPTIONS["motion"] = motion
                a.orb.frames.clear()
                a.orb.state = None
                for state, title in STATES:
                    a.display(state, title)
                    wait(seconds=1)
                    proc.cpu_percent()
                    wait(seconds=6)
                    rows[f"{state}{'' if motion else ' (움직임 끔)'}"] = {
                        "CPU%": round(proc.cpu_percent(), 1),
                        "RSS MiB": round(proc.memory_info().rss / 2**20, 1),
                        "프레임": len(a.orb.frames[state]),
                    }
            cfg.OPTIONS["motion"] = True
            result["오브"] = rows
    finally:
        a.remember = False
        a.close()
    print(json.dumps(result, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    target = Path(sys.argv[1]).resolve()
    target.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        run(
            Path(tmp),
            target,
            sys.argv[2] if len(sys.argv) > 2 else "all",
            float(sys.argv[3]) if len(sys.argv) > 3 else 1.0,
        )
