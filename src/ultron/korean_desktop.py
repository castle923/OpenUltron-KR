"""OpenUltron's orb and Windows notification icon on the HUD's Tk thread."""

import ctypes
import functools
import io
import random
import tkinter as tk
from math import acos, cos, pi, sin

import win32api
import win32con as wc
import win32gui as gui
from PIL import Image, ImageColor, ImageDraw, ImageFont

from ultron.server import korean_config as cfg
from ultron.ultron_desktop import Widget

# One design for every state, the dashboard's core; a state changes only its colour.
COLOUR = {
    "idle": "#ff2d2d",  # the dashboard's own red
    "paused": "#7d8894",
    "starting": "#7d8894",
    "hearing": "#3fd8ff",
    "follow": "#3fd8ff",
    "thinking": "#4d8dff",
    "speaking": "#5dff9b",
    "verifying": "#ffc24d",
    "planning": "#b79bff",
    "approval": "#ff9d4d",
    "error": "#ff5ad1",
}
CreateBitmap = ctypes.windll.gdi32.CreateBitmap  # pywin32's takes no pixels
CreateBitmap.restype = ctypes.c_void_p
FAST = (*Widget.ACTIVE, "verifying", "planning")


@functools.lru_cache(maxsize=8)
def core(size, count):
    """One loop of the dashboard's core, as its page draws it (drawCore, in the page's units).

    Drawn in red and white only, so frames() can recolour it for any state.
    """
    n = size * 3  # drawn large and reduced, for smooth edges
    f = n / 250  # the page's core is about 250 units across
    c = n / 2
    red = (255, 0, 0)
    rng = random.Random(7)  # the same cloud every time
    cloud = []
    for _ in range(160):
        theta, phi, far = rng.uniform(0, 2 * pi), acos(rng.uniform(-1, 1)), rng.uniform(45, 60)
        cloud.append((far * sin(phi) * cos(theta), far * sin(phi) * sin(theta), far * cos(phi)))

    def radial(radius, stops):
        """A round gradient from (position 0..1, whiteness, opacity) stops."""
        ramp = Image.radial_gradient("L").resize((round(2 * radius * f),) * 2, Image.LANCZOS)

        def table(k):
            out = []
            for i in range(256):
                at = min(1, i / 180)  # Pillow's ramp reaches 255 only in the corners
                (p0, *v0), (p1, *v1) = next(
                    pair for pair in zip(stops, stops[1:]) if at <= pair[1][0]
                )
                out.append(round(v0[k] + (v1[k] - v0[k]) * (at - p0) / (p1 - p0)))
            return out

        white = ramp.point(table(0))
        return Image.merge("RGBA", (Image.new("L", ramp.size, 255), white, white, ramp.point(table(1))))

    glow = radial(124, [(0, 0, 64), (0.3, 0, 20), (1, 0, 0)])
    nucleus = radial(32, [(0, 255, 255), (0.3, 51, 255), (0.7, 0, 102), (1, 0, 0)])
    thin = max(1, round(f))
    out = []
    for i in range(count):
        t = i / count
        im = Image.new("RGBA", (n, n))

        def layer():
            new = Image.new("RGBA", (n, n))
            return new, ImageDraw.Draw(new)

        def centred(part):
            im.alpha_composite(part, (round(c - part.width / 2),) * 2)

        def dot(d, x, y, radius, **look):
            d.ellipse((x - radius, y - radius, x + radius, y + radius), **look)

        centred(glow)
        lines, d = layer()
        d.line((c - 122 * f, c, c + 122 * f, c), fill=(*red, 38))
        d.line((c, c - 100 * f, c, c + 100 * f), fill=(*red, 38))
        for w, h, turn, opacity in ((120, 60, pi * t, 60), (95, 45, -pi * t, 100)):  # gimbal rings
            d.line(
                [
                    (
                        c + f * (w * cos(u) * cos(turn) - h * sin(u) * sin(turn)),
                        c + f * (w * cos(u) * sin(turn) + h * sin(u) * cos(turn)),
                    )
                    for u in (2 * pi * j / 90 for j in range(91))
                ],
                fill=(*red, opacity),
                width=thin,
            )
        for k in range(4):  # stabiliser nodes, each with a beam to the core and a pulse on it
            angle = pi / 2 * (k + t)
            x, y = c + 108 * f * cos(angle), c + 54 * f * sin(angle)
            d.line((c, c, x, y), fill=(*red, 115), width=thin)
            along = (2 * t + k / 4) % 1
            dot(d, c + (x - c) * along, c + (y - c) * along, 2 * f, fill=(255, 255, 255, 255))
            dot(d, x, y, 8 * f, outline=(*red, 100), width=thin)
            dot(d, x, y, 4.5 * f, fill=(*red, 217), outline=(255, 255, 255, 255), width=thin)
        im.alpha_composite(lines)
        dots, d = layer()
        turn = 2 * pi * t
        for x, y, z in sorted(
            ((x * cos(turn) - z * sin(turn), y, z * cos(turn) + x * sin(turn)) for x, y, z in cloud),
            key=lambda p: p[2],
        ):
            bright = max(0.2, (z + 60) / 120)
            white = round(120 * bright)
            dot(d, c + x * f, c + y * f, max(1.1, 1.9 * bright) * f, fill=(255, white, white, round(255 * bright)))
        im.alpha_composite(dots)
        centred(nucleus)
        arcs, d = layer()
        box = (c - 55 * f, c - 55 * f, c + 55 * f, c + 55 * f)
        for start in (180 * t, 180 * t + 180):
            d.arc(box, start, start + 72, fill=(*red, 140), width=max(1, round(1.3 * f)))
        im.alpha_composite(arcs)
        out.append(im.resize((size, size), Image.LANCZOS))
    return out


def frames(state, size, count=24):
    tables = [
        [round(v + (255 - v) * i / 255) for i in range(256)]
        for v in ImageColor.getrgb(COLOUR.get(state, COLOUR["idle"]))
    ]
    out = []
    for im in core(size, count):
        _, white, _, alpha = im.split()
        out.append(Image.merge("RGBA", (*(white.point(t) for t in tables), alpha)))
    return out


class Orb:
    def __init__(self, app):
        self.app = app
        self.win = tk.Toplevel(app.root)
        self.win.title("OpenUltron · 원형 위젯")
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.k = k = app.scale
        self.size = round(cfg.OPTIONS["size"] * k)
        # Tk lays the window out and takes the mouse, but paints nothing that is seen:
        # show() gives Windows each picture whole, so the edges fade smoothly into the desktop.
        self.canvas = tk.Canvas(
            self.win, width=self.size, height=self.size, highlightthickness=0, cursor="hand2"
        )
        self.canvas.pack()
        self.label = tk.Label(
            self.win, padx=9, font=("Malgun Gothic", 10, "bold"), pady=3
        )
        self.label.pack()
        try:
            self.font = ImageFont.truetype("malgunbd.ttf", round(13 * k))
        except OSError:
            self.font = ImageFont.load_default()
        self.shown = None
        _, _, right, bottom = win32api.GetMonitorInfo(
            win32api.MonitorFromPoint((0, 0))
        )["Work"]
        self.win.geometry(f"+{right - round(200 * k)}+{bottom - round(240 * k)}")
        self.frames = {}
        self.state = None
        self.visible = True
        self.press = None
        self.timer = None
        self.win.bind("<ButtonPress-1>", self.down)
        self.win.bind("<B1-Motion>", self.drag)
        self.win.bind("<ButtonRelease-1>", self.up)
        self.win.bind("<Button-3>", lambda e: app.popup(e.x_root, e.y_root))
        self.win.update_idletasks()
        self.hwnd = int(self.win.frame(), 16)
        gui.SetWindowLong(
            self.hwnd,
            wc.GWL_EXSTYLE,
            gui.GetWindowLong(self.hwnd, wc.GWL_EXSTYLE) | wc.WS_EX_LAYERED,
        )

    def show(self, frame):
        """The whole widget as one picture with its own transparency: the core, and the state in words."""
        self.shown = frame
        self.win.update_idletasks()
        w, h = self.win.winfo_width(), self.win.winfo_height()
        im = Image.new("RGBA", (w, h))
        im.paste(frame, ((w - frame.width) // 2, 0))
        x, y = self.label.winfo_x(), self.label.winfo_y()
        d = ImageDraw.Draw(im)
        d.rounded_rectangle(
            (x, y, x + self.label.winfo_width() - 1, h - 1), round(4 * self.k), fill="#142336"
        )
        d.text(
            (x + self.label.winfo_width() / 2, (y + h) / 2),
            self.label["text"],
            font=self.font,
            fill="#a9f5df",
            anchor="mm",
        )
        screen = gui.GetDC(0)
        memory = gui.CreateCompatibleDC(screen)
        bitmap = CreateBitmap(w, h, 1, 32, im.convert("RGBa").tobytes("raw", "BGRa"))
        old = gui.SelectObject(memory, bitmap)
        try:
            gui.UpdateLayeredWindow(
                self.hwnd, screen, None, (w, h), memory, (0, 0), 0, (0, 0, 255, 1), 2
            )
        except gui.error:
            pass  # the window is being closed
        finally:
            gui.SelectObject(memory, old)
            gui.DeleteObject(bitmap)
            gui.DeleteDC(memory)
            gui.ReleaseDC(0, screen)

    def down(self, e):
        self.press = (e.x_root, e.y_root, self.win.winfo_x(), self.win.winfo_y())
        self.moved = False

    def drag(self, e):
        if not self.press:
            return
        x, y, left, top = self.press
        dx, dy = e.x_root - x, e.y_root - y
        if self.moved or abs(dx) + abs(dy) > 4:
            self.moved = True
            self.win.geometry(f"+{left + dx}+{top + dy}")

    def up(self, _):
        if self.press and not self.moved:
            self.app.show()
        self.press = None

    def toggle(self):
        self.visible = not self.visible
        if self.visible:
            self.win.deiconify()
            self.animate()
        else:
            self.cancel()
            self.win.withdraw()

    def cancel(self):
        if self.timer is not None:
            self.win.after_cancel(self.timer)
            self.timer = None

    def display(self, state, title):
        renamed = self.label["text"] != title
        self.label.configure(text=title)
        if self.state == state and renamed and self.shown and self.visible:
            self.show(self.shown)
        if self.state != state:
            self.cancel()
            old = self.frames.get(self.state)
            self.state = state
            if not self.visible:
                self.index = 0
            elif old and cfg.OPTIONS["motion"]:
                # Cross-fade from the frame on screen to the new state's first frame.
                self.fade(old[(self.index - 1) % len(old)], 1)
            else:
                self.index = 0
                self.animate()

    def load(self):
        if self.state not in self.frames:
            out = frames(self.state, self.size)
            if self.state == "paused" or not cfg.OPTIONS["motion"]:
                out = out[:1]
            self.frames[self.state] = out
        return self.frames[self.state]

    def fade(self, old, step):
        self.index = 0
        if step == 4:
            self.animate()
            return
        self.show(Image.blend(old, self.load()[0], step / 4))
        self.timer = self.win.after(45, self.fade, old, step + 1)

    def animate(self):
        frames = self.load()
        self.show(frames[self.index % len(frames)])
        self.index += 1
        if len(frames) > 1:
            self.timer = self.win.after(
                80 if self.state in FAST else 180, self.animate
            )
        else:
            self.timer = None


class Tray:
    MESSAGE = wc.WM_APP + 42

    def __init__(self, app):
        self.app = app
        self.restart = gui.RegisterWindowMessage("TaskbarCreated")
        self.hwnd = gui.CreateWindow(
            "STATIC", "OpenUltron-KR", 0, 0, 0, 0, 0, 0, 0, 0, None
        )
        self.icon = None
        try:
            self.original = gui.SetWindowLong(self.hwnd, wc.GWL_WNDPROC, self.dispatch)
            png = io.BytesIO()
            frames("idle", 32, 1)[0].save(png, "PNG")
            self.icon = gui.CreateIconFromResource(png.getvalue(), True, 0x30000)
            self.update("마이크 꺼짐", gui.NIM_ADD)
        except Exception:
            self.close()
            raise

    def update(self, title, operation=gui.NIM_MODIFY):
        flags = gui.NIF_ICON | gui.NIF_MESSAGE | gui.NIF_TIP
        gui.Shell_NotifyIcon(
            operation,
            (self.hwnd, 1, flags, self.MESSAGE, self.icon, f"OpenUltron-KR · {title}"),
        )

    def dispatch(self, hwnd, msg, wparam, lparam):
        if msg == self.MESSAGE:
            if lparam == wc.WM_LBUTTONUP:
                self.app.events.put(("show", None))
            elif lparam == wc.WM_RBUTTONUP:
                self.app.events.put(("popup", gui.GetCursorPos()))
            return 0
        if msg == self.restart:
            self.app.events.put(("restart", None))
            return 0
        return gui.CallWindowProc(self.original, hwnd, msg, wparam, lparam)

    def close(self):
        if self.icon:
            try:
                gui.Shell_NotifyIcon(gui.NIM_DELETE, (self.hwnd, 1))
            except gui.error:
                pass
            gui.DestroyIcon(self.icon)
        gui.DestroyWindow(self.hwnd)
