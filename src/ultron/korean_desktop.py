"""OpenUltron's orb and Windows notification icon on the HUD's Tk thread."""

import io
import tkinter as tk

import win32api
import win32con as wc
import win32gui as gui
from PIL import Image, ImageOps, ImageTk

from ultron.server import korean_config as cfg
from ultron.ultron_desktop import Widget, orb_frames

# States the upstream orb has no artwork for: an existing loop in another colour.
TINT = {
    "verifying": ("thinking", "#ffc24d"),
    "planning": ("thinking", "#b79bff"),
    "approval": ("hearing", "#ff9d4d"),
    "error": ("hearing", "#ff5ad1"),  # upstream's error loop is too dim to notice
}
FAST = (*Widget.ACTIVE, "verifying", "planning")


def frames(state, size):
    look, colour = TINT.get(state, (state, None))
    out = orb_frames(look, size)
    if colour:
        out = [
            Image.merge(
                "RGBA",
                (
                    *ImageOps.colorize(ImageOps.grayscale(f), "black", colour).split(),
                    f.getchannel("A"),
                ),
            )
            for f in out
        ]
    return out


class Orb:
    def __init__(self, app):
        self.app = app
        self.win = tk.Toplevel(app.root, bg=Widget.KEY)
        self.win.title("OpenUltron · 원형 위젯")
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True, "-transparentcolor", Widget.KEY)
        self.canvas = tk.Canvas(
            self.win,
            width=round(144 * app.scale),
            height=round(110 * app.scale),
            bg=Widget.KEY,
            highlightthickness=0,
            cursor="hand2",
        )
        self.canvas.pack()
        self.k = k = app.scale
        self.image = self.canvas.create_image(round(72 * k), round(55 * k))
        self.label = tk.Label(
            self.win,
            bg="#142336",
            fg="#a9f5df",
            padx=9,
            font=("Malgun Gothic", 10, "bold"),
            pady=3,
        )
        self.label.pack()
        _, _, right, bottom = win32api.GetMonitorInfo(
            win32api.MonitorFromPoint((0, 0))
        )["Work"]
        self.win.geometry(f"+{right - round(172 * k)}+{bottom - round(165 * k)}")
        self.size = round(104 * k)
        self.frames = {}
        self.state = None
        self.visible = True
        self.press = None
        self.timer = None
        self.win.bind("<ButtonPress-1>", self.down)
        self.win.bind("<B1-Motion>", self.drag)
        self.win.bind("<ButtonRelease-1>", self.up)
        self.win.bind("<Button-3>", lambda e: app.popup(e.x_root, e.y_root))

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
        self.label.configure(text=title)
        if self.state != state:
            self.cancel()
            old = self.frames.get(self.state)
            self.state = state
            if not self.visible:
                self.index = 0
            elif old and cfg.OPTIONS["motion"]:
                # Cross-fade from the frame on screen to the new state's first frame.
                self.fade(ImageTk.getimage(old[(self.index - 1) % len(old)]), 1)
            else:
                self.index = 0
                self.animate()

    def load(self):
        if self.state not in self.frames:
            out = frames(self.state, self.size)
            if self.state == "paused" or not cfg.OPTIONS["motion"]:
                out = out[:1]
            self.frames[self.state] = [
                ImageTk.PhotoImage(f, master=self.win) for f in out
            ]
        return self.frames[self.state]

    def fade(self, old, step):
        self.index = 0
        if step == 4:
            self.animate()
            return
        new = ImageTk.getimage(self.load()[0])
        self.blend = ImageTk.PhotoImage(
            Image.blend(old, new, step / 4), master=self.win
        )
        self.canvas.itemconfigure(self.image, image=self.blend)
        self.timer = self.win.after(45, self.fade, old, step + 1)

    def animate(self):
        frames = self.load()
        self.canvas.itemconfigure(self.image, image=frames[self.index % len(frames)])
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
            orb_frames("idle", 32)[0].save(png, "PNG")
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
