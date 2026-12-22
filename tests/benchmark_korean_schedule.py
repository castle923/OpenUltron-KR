"""Run manually in a Windows session. Isolated timers with audible alerts."""

import subprocess
import tempfile
import time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

import psutil
import win32gui

from ultron.korean_hud import Hud
from ultron.server import korean_docs as docs
from ultron.server import korean_memory as mem
from ultron.server import korean_schedule as s
from ultron.server import korean_speaker as sp


def vram():
    return subprocess.check_output(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
        text=True,
    ).strip()


def live(d):
    notify = win32gui.Shell_NotifyIcon
    native = []

    def send(op, data):
        result = notify(op, data)
        if op == win32gui.NIM_MODIFY and data[2] == win32gui.NIF_INFO:
            native.append(time.monotonic())
        return result

    with (
        patch.object(win32gui, "Shell_NotifyIcon", side_effect=send),
        patch.object(s, "STORE", d / "live.dpapi"),
        patch.object(mem, "DB", d / "mem.db"),
        patch.object(docs, "INDEX", d / "docs.dpapi"),
        patch.object(sp, "PROFILE", d / "speaker.dpapi"),
    ):
        root = tk.Tk()
        a = Hud(root)
        p = psutil.Process()

        def wait(fn, secs=5):
            end = time.monotonic() + secs
            while not fn() and time.monotonic() < end:
                root.update()
                time.sleep(0.006)
            root.update()
            assert fn(), a.status.get()

        try:
            root.update()
            print(
                "tray",
                bool(a.tray),
                "button",
                a.schedule_button.winfo_width(),
                a.schedule_button.winfo_reqwidth(),
            )
            a.open_schedule(setting="음성 알림")
            a.dialog.yes.invoke()
            wait(lambda: a.agenda.settings["음성 알림"])
            p.cpu_percent()
            gpu = vram()
            t = time.monotonic()
            wait(lambda: time.monotonic() - t > 3)
            print(
                "idle CPU %",
                round(p.cpu_percent() / psutil.cpu_count(), 2),
                "RSS MiB",
                round(p.memory_info().rss / 2**20, 2),
                "system VRAM",
                gpu,
            )
            times = {}
            for i, line in enumerate(
                [
                    "10초 후에 짧은 알림 알려줘",
                    "30초 후에 긴 알림 알려줘",
                    "1분 집중 타이머 시작해 줘",
                ]
            ):
                a.start(line)
                wait(lambda: bool(a.dialog), 18)
                item = a.agenda.pending.new
                assert item.seconds == (10, 30, 60)[i]
                a.dialog.yes.invoke()
                wait(lambda: item.id in a.agenda.rows)
                times[item.id] = a.agenda.deadlines[item.id]
            a.hide()
            assert not root.winfo_viewable()
            for key, target in times.items():
                wait(lambda: time.monotonic() > target - 0.5, 45)
                p.cpu_percent()
                wait(lambda: a.notifications.popup is not None, 5)
                delay = (time.monotonic() - target) * 1000
                print(
                    "timer",
                    a.agenda.rows[key].seconds,
                    "ms late",
                    round(delay, 2),
                    "hidden",
                    not root.winfo_viewable(),
                    "popup",
                    a.notifications.popup.winfo_viewable(),
                    "voice",
                    a.mode,
                )
                assert (
                    a.mode == "alarm"
                    and a.orb.state == "speaking"
                    and a.notifications.popup.winfo_viewable()
                )
                wait(lambda: not a.busy, 12)
                print(
                    "alert CPU %",
                    round(p.cpu_percent() / psutil.cpu_count(), 2),
                    "RSS MiB",
                    round(p.memory_info().rss / 2**20, 2),
                    "status",
                    a.status.get(),
                )
                assert "오류" not in a.status.get()
                a.notifications.close()
            print("end system VRAM", vram(), "native API successes", len(native))
            assert all(r.unread for r in a.agenda.rows.values())
        finally:
            a.close()
        print("thread active", a.agenda.thread.is_alive())
        assert not a.agenda.thread.is_alive()
        restored = s.Agenda()
        assert (
            len(restored.rows) == 3
            and not restored.tick(time.time(), time.monotonic())[0]
        )


def bulk(d):
    for count in (100, 1000, 10000):
        a = s.Agenda(d / f"{count}.dpapi")
        now = time.time()
        rows = [s.make(f"가상 회의 {i}", now + 3600 + i) for i in range(count)]
        t = time.perf_counter()
        a.save({r.id: r for r in rows})
        saved = time.perf_counter()
        a = s.Agenda(a.path)
        loaded = time.perf_counter()
        assert len(a.rows) == count
        for _ in range(20):
            a.tick(now, time.monotonic())
        print(
            count,
            "batch write/reload/tick ms",
            round((saved - t) * 1000, 2),
            round((loaded - saved) * 1000, 2),
            round((time.perf_counter() - loaded) * 50, 3),
            "bytes",
            a.path.stat().st_size,
        )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        bulk(Path(tmp))
        live(Path(tmp))
