"""Windows soak run with disposable state. Run in a dedicated process."""

import os
import subprocess
import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

import psutil
import win32gui
import win32process


def run(d, seconds):
    os.environ["LOCALAPPDATA"] = str(d)
    from ultron.korean_hud import Hud, voice
    from ultron.server import korean_config as cfg
    from ultron.server import korean_schedule as s

    assert cfg.FILE.is_relative_to(d) and s.STORE.is_relative_to(d)
    p = psutil.Process()
    root = tk.Tk()
    a = Hud(root)

    def wait(check, timeout=60):
        end = time.monotonic() + timeout
        while not check() and time.monotonic() < end:
            root.update()
            time.sleep(0.015)
        root.update()
        assert check()

    try:
        a.initialize()
        a.read.set(False)
        a.hide()
        p.cpu_percent()
        start = time.monotonic()
        wait(lambda: not a.checker.is_alive())
        assert a.tray
        folder = d / "sample"
        folder.mkdir()
        (folder / "샘플.txt").write_text(
            "별빛 프로젝트는 개발 시험 중입니다.", encoding="utf8"
        )
        a.library.add(folder)
        a.library.index(semantic=False)
        # Windows tk_popup enters a native modal loop. Dismiss only our own menus.
        done = threading.Event()

        def dismiss():
            def escape(hwnd, _):
                if (
                    win32process.GetWindowThreadProcessId(hwnd)[1] == os.getpid()
                    and win32gui.GetClassName(hwnd) == "#32768"
                ):
                    win32gui.PostMessage(hwnd, 0x100, 27, 0)

            while not done.wait(0.05):
                win32gui.EnumWindows(escape, None)

        threading.Thread(target=dismiss, daemon=True).start()
        for _ in range(50):
            a.show()
            root.update()
            a.hide()
            a.orb.toggle()
            a.orb.toggle()
            a.popup(5, 5)
            root.update()
            a.menu.unpost()
            a.menu.grab_release()
            root.update()
        done.set()
        print("windows,orb,menu x50", time.monotonic() - start, flush=True)
        a.orb.toggle()
        with patch.object(
            voice, "capture", side_effect=lambda stop, **kw: stop.wait(2) and None
        ):
            for _ in range(10):
                a.start(None)
                a.interrupt()
                wait(lambda: not a.busy)
        print("cancel simulated captures x10", flush=True)
        lag = []
        last = time.monotonic()

        def pulse():
            nonlocal last
            now = time.monotonic()
            lag.append(now - last - 0.1)
            last = now
            root.after(100, pulse)

        pulse()
        cycle = 0
        while True:
            elapsed = time.monotonic() - start
            if elapsed >= seconds:
                break
            if cycle % 5 == 0:
                a.start("안녕하세요. 한 단어로 답해 줘.")
                wait(lambda: not a.busy, 150)
            assert a.library.search("별빛", "keyword")
            a.memory.handle("내 이름 알려 줘")
            cfg.save({**cfg.OPTIONS, "read": False})
            assert not cfg.load()
            r = s.make("가상 일정", time.time() + 120)
            a.agenda.propose("등록", new=r)
            assert a.agenda.decide(a.agenda.pending, True)
            wait(lambda: r.id in a.agenda.rows)
            a.agenda.propose("삭제", [r])
            assert a.agenda.decide(a.agenda.pending, True)
            wait(lambda: r.id not in a.agenda.rows)
            gpu = subprocess.check_output(
                [
                    "nvidia-smi",
                    "--query-gpu=utilization.gpu,memory.used",
                    "--format=csv,noheader,nounits",
                ],
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
            ).strip()
            print(
                "sample",
                round(time.monotonic() - start, 2),
                round(p.cpu_percent() / psutil.cpu_count(), 3),
                round(p.memory_info().rss / 2**20, 2),
                p.num_handles(),
                p.num_threads(),
                a.events.qsize(),
                a.agenda.jobs.qsize(),
                a.busy,
                a.wake,
                round(max(lag) * 1000),
                gpu,
                flush=True,
            )
            lag.clear()
            cycle += 1
            wait(lambda: time.monotonic() - start >= min(seconds, cycle * 30), 40)
        print("completed", time.monotonic() - start, cycle, flush=True)
    finally:
        a.close()
    assert not a.agenda.thread.is_alive()
    print("clean", flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        run(Path(temp), 1805)
