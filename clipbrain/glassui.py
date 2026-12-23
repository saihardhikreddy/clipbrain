"""The search window: liquid glass (Liquid Glass UI, MIT) in a WebView2 window.

The page lives in clipbrain/web. Each time the hotkey opens it, the part of the screen
behind the window is grabbed into memory and handed to the page as its backdrop, so the
glass bends your own desktop. The grab is never written to disk.
"""
import base64
import ctypes
import io
import json
import logging
import os
import re
import sys
import threading
import time
from pathlib import Path

import webview

from . import search, winclip

log = logging.getLogger("clipbrain")
TITLE = "Clip Brain Search"
WIDTH, HEIGHT = 720, 470  # CSS pixels
_LINK = re.compile(r"^\s*(https?://|www\.)\S+\s*$")
_CODE = re.compile(r"(^\s*(def|class|import|from|function|const|let|var|return|SELECT|INSERT|UPDATE|"
                   r"npm|pip|git|cd|docker|kubectl)\b)|[{};]\s*$|=>|\)\s*{|</\w+>", re.M | re.I)


def kind(text):
    if _LINK.match(text):
        return "links"
    if _CODE.search(text):
        return "code"
    return "text"


def ago(ts, now=None):
    s = max(0, (now or time.time()) - ts)
    if s < 60:
        return "just now"
    for unit, n in (("d", 86400), ("h", 3600), ("m", 60)):
        if s >= n:
            return f"{int(s // n)}{unit} ago"
    return ""


def app_label(exe):
    return exe[:-4] if exe.lower().endswith(".exe") else exe


def web_dir():
    base = Path(getattr(sys, "_MEIPASS", "")) / "clipbrain" if getattr(sys, "frozen", False) \
        else Path(__file__).resolve().parent
    return base / "web"


class Api:
    """Called from the page as window.pywebview.api.<name>(...)."""

    def __init__(self, ui):
        self._ui = ui

    def search(self, query, layer="all"):
        return self._ui.search(query, layer)

    def choose(self, cid, paste=True):
        self._ui.choose(int(cid), bool(paste))

    def pin(self, cid):
        self._ui.toggle_pin(int(cid))

    def remove(self, cid):
        self._ui.store.delete(int(cid))

    def hide(self):
        self._ui.hide()

    def blurred(self):
        self._ui.hide_soon()


class GlassWindow:
    def __init__(self, store, embedder, on_choose, status=lambda: "", backdrop="desktop"):
        self.store, self.embedder, self.on_choose, self.status = store, embedder, on_choose, status
        self.backdrop = backdrop
        self.prev_hwnd = None
        self.visible = False
        self.ready = threading.Event()
        self._shown_at = 0.0
        self.window = webview.create_window(
            TITLE, str(web_dir() / "index.html"), js_api=Api(self), width=WIDTH, height=HEIGHT,
            frameless=True, on_top=True, hidden=True, resizable=False, easy_drag=False,
            background_color="#101018", focus=True)
        self.window.events.loaded += lambda: self.ready.set()

    # -- data for the page ---------------------------------------------------
    def search(self, query, layer):
        clips, vecs = self.store.snapshot()
        if layer == "pinned":
            pick = [i for i, c in enumerate(clips) if c.get("pinned")]
        elif layer in ("links", "code"):
            pick = [i for i, c in enumerate(clips) if kind(c["text"]) == layer]
        else:
            pick = list(range(len(clips)))
        clips = [clips[i] for i in pick]
        if vecs is not None:
            vecs = vecs[pick] if pick else None
        qv = None
        if query.strip() and vecs is not None and self.embedder.ready.is_set():
            qv = self.embedder.encode([query])[0]
        now = time.time()
        out = []
        for c in search.rank(query, clips, vecs, qv, now=now, limit=8 if query else 6):
            meta = " · ".join(x for x in ("📌 pinned" if c.get("pinned") else "",
                                          app_label(c.get("app", "")), ago(c["created"], now)) if x)
            out.append({"id": c["id"], "label": " ".join(c["text"].split())[:160], "meta": meta})
        return out

    def toggle_pin(self, cid):
        for c in self.store.clips:
            if c["id"] == cid:
                self.store.set_pinned(cid, not c["pinned"])

    def choose(self, cid, paste):
        clip = next((c for c in self.store.clips if c["id"] == cid), None)
        self.hide()
        if clip:
            self.on_choose(clip, paste, self.prev_hwnd)

    # -- showing and hiding --------------------------------------------------
    def _hwnd(self):
        return winclip.user32.FindWindowW(None, TITLE)

    def _grab_backdrop(self, rect):
        if self.backdrop != "desktop":
            return None
        try:
            from PIL import ImageGrab
            img = ImageGrab.grab(rect, all_screens=True).convert("RGB")
            img.thumbnail((1100, 1100))
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=82)
            return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
        except Exception as e:
            log.warning("backdrop grab failed: %s", e)
            return None

    def show(self, prev_hwnd=None):
        threading.Thread(target=self._show, args=(prev_hwnd,), daemon=True).start()

    def _show(self, prev_hwnd):
        if not self.ready.wait(10):
            return
        self.prev_hwnd = prev_hwnd
        hwnd = self._hwnd()
        # Centre on the monitor under the mouse, a fifth of the way down.
        pt = winclip.POINT()
        winclip.user32.GetCursorPos(ctypes.byref(pt))
        mon = winclip.monitor_work_area(pt)
        r = winclip.RECT()
        winclip.user32.GetWindowRect(hwnd, ctypes.byref(r))
        w, h = r.right - r.left, r.bottom - r.top
        x = mon[0] + (mon[2] - mon[0] - w) // 2
        y = mon[1] + (mon[3] - mon[1]) // 5
        winclip.user32.SetWindowPos(hwnd, None, x, y, 0, 0, 0x1 | 0x4 | 0x10)  # NOSIZE|NOZORDER|NOACTIVATE
        art = self._grab_backdrop((x, y, x + w, y + h))
        n = len(self.store.clips)
        mode = "meaning search" if self.embedder.ready.is_set() else "keyword search"
        status = " · ".join(x for x in (f"{n} clips", mode, self.status()) if x)
        self.window.evaluate_js(f"window.cbOpen({json.dumps(art)}, {json.dumps(status)})")
        self._shown_at = time.time()
        self.window.show()
        self.visible = True
        winclip.force_foreground(hwnd)
        self._focus_page()

    def _focus_page(self):
        """Give the page itself keyboard focus (pywebview only does that on the first show)."""
        try:
            from System import Action
            form = self.window.native
            form.Invoke(Action(lambda: (form.Activate(), form.browser.webview.Focus())))
            time.sleep(0.05)
            self.window.evaluate_js("window.cbFocus()")
            test_query = os.environ.get("CLIPBRAIN_E2E_QUERY")  # tests/e2e_glass.py only
            if test_query:
                time.sleep(1.0)
                self.window.evaluate_js(f"window.cbType({json.dumps(test_query)})")
        except Exception as e:
            log.warning("could not focus the search page: %s", e)

    def hide(self):
        if self.visible:
            self.visible = False
            self.window.hide()
            self.window.evaluate_js("document.body.style.removeProperty('--backdrop')")

    def hide_soon(self):
        # Focus can bounce while the window is being shown; ignore blurs right after opening.
        if time.time() - self._shown_at > 0.6:
            self.hide()
