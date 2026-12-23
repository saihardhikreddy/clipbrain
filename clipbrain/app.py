"""Tray app: watches the clipboard, keeps a private history, opens search on a hotkey."""
import ctypes
import logging
import os
import sys
import threading
import time
import winreg
from pathlib import Path

import pystray
import webview
from PIL import Image, ImageDraw

from . import __version__, config, privacy, winclip
from .embed import Embedder
from .store import Store
from .glassui import GlassWindow
from .vault import Vault

FROZEN = getattr(sys, "frozen", False)
ROOT = Path(sys.executable).parent if FROZEN else Path(__file__).resolve().parent.parent
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
log = logging.getLogger("clipbrain")


def make_icon(size=64, paused=False):
    """A clipboard with a spark: the 'brain' bit."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = size / 64
    body = (120, 120, 130, 255) if paused else (124, 92, 255, 255)
    d.rounded_rectangle((10 * s, 10 * s, 54 * s, 60 * s), radius=9 * s, fill=body)
    d.rounded_rectangle((22 * s, 4 * s, 42 * s, 16 * s), radius=4 * s, fill=(236, 236, 241, 255))
    d.rounded_rectangle((17 * s, 22 * s, 47 * s, 53 * s), radius=5 * s, fill=(22, 22, 29, 255))
    cx, cy, r = 32 * s, 37.5 * s, 9 * s  # four-point spark
    d.polygon([(cx, cy - r), (cx + r * .28, cy - r * .28), (cx + r, cy), (cx + r * .28, cy + r * .28),
               (cx, cy + r), (cx - r * .28, cy + r * .28), (cx - r, cy), (cx - r * .28, cy - r * .28)],
              fill=(236, 236, 241, 255) if not paused else (150, 150, 160, 255))
    return img


def autostart_command():
    if FROZEN:
        return f'"{sys.executable}"'
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return f'"{pyw}" "{ROOT / "ClipBrain.pyw"}"'


def autostart_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, "ClipBrain")
            return True
    except OSError:
        return False


def set_autostart(on):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, "ClipBrain", 0, winreg.REG_SZ, autostart_command())
        else:
            try:
                winreg.DeleteValue(k, "ClipBrain")
            except OSError:
                pass


class App:
    def __init__(self):
        self.cfg = config.load()
        home = config.data_dir()
        logging.basicConfig(filename=home / "clipbrain.log", level=logging.INFO,
                            format="%(asctime)s %(levelname)s %(message)s")
        log.info("Clip Brain %s starting", __version__)
        self.paused = False
        self.skipped = 0
        self.embedder = Embedder(self.cfg["model_repo"], self.cfg["model_files"], home / "models")
        self.store = Store(home / "clips.db", Vault(home / "key.bin"), self.embedder,
                           self.cfg["max_clips"], self.cfg["max_age_days"])
        self.window = GlassWindow(self.store, self.embedder, self.choose, self.status_text,
                                  self.cfg.get("backdrop", "desktop"))
        hotkeys = [self.cfg["hotkey"], self.cfg.get("fallback_hotkey")]
        self.watcher = winclip.ClipWatcher(self.on_clip, self.window.show, [h for h in hotkeys if h])
        self._worker_lock = threading.Lock()

    # -- clipboard events (listener thread) ----------------------------------
    def on_clip(self, text, app, private):
        if self.paused:
            return
        if private:
            self.skipped += 1
            log.info("skipped a clip the source app marked private (%s)", app or "unknown app")
            return
        if not text or not text.strip() or len(text) > self.cfg["max_clip_chars"]:
            return
        reason = privacy.sensitive_reason(text, app, self.cfg["ignored_apps"], self.cfg["skip_passwords"])
        if reason:
            self.skipped += 1
            log.info("skipped a clip: %s", reason)  # never log the clip itself
            return
        threading.Thread(target=self._add, args=(text, app), daemon=True).start()

    def _add(self, text, app):
        with self._worker_lock:
            try:
                self.store.add(text, app)
            except Exception:
                log.exception("could not store clip")

    def status_text(self):
        return f"{self.skipped} private clips skipped" if self.skipped else ""

    # -- choosing a clip (Tk thread) -----------------------------------------
    def choose(self, clip, paste, prev_hwnd):
        def go():
            winclip.write_clipboard(clip["text"])
            if paste and self.cfg["paste_on_enter"] and prev_hwnd:
                winclip.user32.SetForegroundWindow(prev_hwnd)
                time.sleep(0.08)
                winclip.send_ctrl_v()
        threading.Thread(target=go, daemon=True).start()

    # -- tray ----------------------------------------------------------------
    def _menu(self):
        hk = (self.watcher.hotkey_used or "no hotkey").title()
        return pystray.Menu(
            pystray.MenuItem(f"Search clips ({hk})", lambda: self.window.show(None), default=True),
            pystray.MenuItem("Pause capture", self._toggle_pause, checked=lambda _i: self.paused),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(lambda _i: f"Search: {self.embedder.status}", None, enabled=False),
            pystray.MenuItem("Clear history (keeps pinned)", self._clear),
            pystray.MenuItem("Open data folder", lambda: os.startfile(config.data_dir())),
            pystray.MenuItem("Start with Windows", self._toggle_autostart,
                             checked=lambda _i: autostart_enabled()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", self._quit),
        )

    def _toggle_pause(self):
        self.paused = not self.paused
        self.icon.icon = make_icon(paused=self.paused)
        self.icon.title = "Clip Brain (paused)" if self.paused else "Clip Brain"

    def _toggle_autostart(self):
        set_autostart(not autostart_enabled())

    def _clear(self):
        yes = ctypes.windll.user32.MessageBoxW(
            None, "Delete every clip except pinned ones? This can't be undone.",
            "Clip Brain", 0x4 | 0x30 | 0x40000)  # MB_YESNO | MB_ICONWARNING | MB_TOPMOST
        if yes == 6:
            self.store.clear(keep_pinned=True)

    def _quit(self):
        self.watcher.stop()
        self.icon.stop()
        self.window.window.destroy()

    def run(self):
        self.watcher.start()
        self.embedder.load_async()

        def embed_backlog():
            self.embedder.ready.wait()
            with self._worker_lock:
                self.store.embed_missing()
        threading.Thread(target=embed_backlog, daemon=True).start()

        if FROZEN and not autostart_enabled() and not (config.data_dir() / ".autostart-set").exists():
            set_autostart(True)  # on by default, once; the tray toggle is respected after that
            (config.data_dir() / ".autostart-set").touch()
        self.icon = pystray.Icon("ClipBrain", make_icon(), "Clip Brain", self._menu())
        self.icon.run_detached()
        # WebView2 wants the main thread; the tray runs on its own.
        webview.start(gui="edgechromium", private_mode=True, http_server=True)


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # crisp text on scaled displays
    except Exception:
        pass
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\ClipBrainSingleton")
    if ctypes.windll.kernel32.GetLastError() == 183:  # already running
        return
    _ = mutex
    App().run()
