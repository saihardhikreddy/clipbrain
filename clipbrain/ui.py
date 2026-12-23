"""The search box: a borderless dark window with a query field and the best matches."""
import os
import queue
import sys
import time

# Some Python installs (and venvs made from them) can't find Tcl/Tk on their own.
for _var, _dir in (("TCL_LIBRARY", "tcl8.6"), ("TK_LIBRARY", "tk8.6")):
    _p = os.path.join(sys.base_prefix, "tcl", _dir)
    if _var not in os.environ and os.path.isdir(_p) and not getattr(sys, "frozen", False):
        os.environ[_var] = _p

import tkinter as tk  # noqa: E402
import tkinter.font as tkfont  # noqa: E402

from . import search  # noqa: E402

BG, PANEL, SEL, FG, DIM, ACCENT, BORDER = (
    "#16161d", "#1f1f29", "#2d2a4a", "#ececf1", "#8b8ba0", "#9b7bff", "#34344a")
ROWS = 7


def ago(ts, now=None):
    s = max(0, (now or time.time()) - ts)
    if s < 60:
        return "just now"
    for unit, n in (("d", 86400), ("h", 3600), ("m", 60)):
        if s >= n:
            return f"{int(s // n)}{unit} ago"
    return ""


def one_line(text, font=None, width=None, limit=300):
    t = " ".join(text.split())[:limit]
    if font is None or font.measure(t) <= width:
        return t
    lo, hi = 0, len(t)
    while lo < hi:  # longest prefix that fits with an ellipsis
        mid = (lo + hi + 1) // 2
        if font.measure(t[:mid] + "…") <= width:
            lo = mid
        else:
            hi = mid - 1
    return t[:lo].rstrip() + "…"


def app_label(exe):
    return exe[:-4] if exe.lower().endswith(".exe") else exe


class SearchWindow:
    """Lives on its own thread with Tk's mainloop. Other threads talk to it via `calls`."""

    def __init__(self, store, embedder, on_choose, status=lambda: ""):
        self.store, self.embedder, self.on_choose, self.status = store, embedder, on_choose, status
        self.calls = queue.Queue()
        self.results, self.sel, self.prev_hwnd = [], 0, None
        self._pending = None
        self.hide_on_blur = True

    # -- thread-safe entry points --------------------------------------------
    def show(self, prev_hwnd=None):
        self.calls.put(("show", prev_hwnd))

    def quit(self):
        self.calls.put(("quit", None))

    # -- Tk thread -----------------------------------------------------------
    def run(self):
        self.root = r = tk.Tk()
        r.withdraw()
        r.overrideredirect(True)
        r.attributes("-topmost", True)
        r.configure(bg=BORDER)
        self.f_query = tkfont.Font(family="Segoe UI", size=14)
        self.f_row = tkfont.Font(family="Segoe UI", size=10)
        self.f_meta = tkfont.Font(family="Segoe UI", size=8)

        outer = tk.Frame(r, bg=BG, padx=14, pady=12)
        outer.pack(fill="both", expand=True, padx=1, pady=1)
        top = tk.Frame(outer, bg=BG)
        top.pack(fill="x")
        tk.Label(top, text="◆", fg=ACCENT, bg=BG, font=self.f_query).pack(side="left", padx=(0, 8))
        self.q = tk.StringVar()
        self.entry = tk.Entry(top, textvariable=self.q, font=self.f_query, bg=BG, fg=FG,
                              insertbackground=ACCENT, relief="flat", highlightthickness=0)
        self.entry.pack(side="left", fill="x", expand=True)
        tk.Frame(outer, bg=BORDER, height=1).pack(fill="x", pady=(10, 6))

        self.list = tk.Frame(outer, bg=BG)
        self.list.pack(fill="both", expand=True)
        self.rows = []
        for i in range(ROWS):
            row = tk.Frame(self.list, bg=BG, padx=10, pady=5)
            row.pack(fill="x", pady=1)
            t = tk.Label(row, anchor="w", justify="left", bg=BG, fg=FG, font=self.f_row)
            t.pack(fill="x")
            m = tk.Label(row, anchor="w", bg=BG, fg=DIM, font=self.f_meta)
            m.pack(fill="x")
            for w in (row, t, m):
                w.bind("<Button-1>", lambda e, i=i: self._click(i))
            self.rows.append((row, t, m))
        self.empty = tk.Label(self.list, text="", bg=BG, fg=DIM, font=self.f_row)

        tk.Frame(outer, bg=BORDER, height=1).pack(fill="x", pady=(6, 6))
        foot = tk.Frame(outer, bg=BG)
        foot.pack(fill="x")
        self.foot_l = tk.Label(foot, bg=BG, fg=DIM, font=self.f_meta, anchor="w")
        self.foot_l.pack(side="left")
        tk.Label(foot, text="Enter paste · Shift+Enter copy · Ctrl+P pin · Del delete · Esc close",
                 bg=BG, fg=DIM, font=self.f_meta).pack(side="right")

        self.q.trace_add("write", lambda *_: self._schedule())
        e = self.entry
        e.bind("<Escape>", lambda _e: self.hide())
        e.bind("<Down>", lambda _e: self._move(1))
        e.bind("<Up>", lambda _e: self._move(-1))
        e.bind("<Return>", lambda _e: self._choose(paste=True))
        e.bind("<Shift-Return>", lambda _e: self._choose(paste=False))
        e.bind("<Control-p>", lambda _e: self._toggle_pin())
        e.bind("<Delete>", self._delete_key)
        r.bind("<FocusOut>", lambda _e: r.after(150, self._maybe_hide))
        # Fix the window size once, measured with every row filled, so it never jumps.
        for _row, t, m in self.rows:
            t.config(text="Xy")
            m.config(text="Xy")
        r.update_idletasks()
        self.size = (int(720 * r.winfo_fpixels("1i") / 96), r.winfo_reqheight())
        r.after(50, self._poll)
        r.mainloop()

    def _poll(self):
        try:
            while True:
                op, arg = self.calls.get_nowait()
                if op == "show":
                    self._show(arg)
                elif op == "call":
                    arg()
                elif op == "quit":
                    self.root.destroy()
                    return
        except queue.Empty:
            pass
        self.root.after(50, self._poll)

    def _show(self, prev_hwnd):
        self.prev_hwnd = prev_hwnd
        r = self.root
        w, h = self.size
        x = r.winfo_pointerx() - w // 2
        sx, sy = r.winfo_vrootx(), r.winfo_vrooty()
        x = max(sx, min(x, sx + r.winfo_screenwidth() - w))
        y = sy + max(40, r.winfo_screenheight() // 5)
        r.geometry(f"{w}x{h}+{x}+{y}")
        self.q.set("")
        self._refresh()
        r.deiconify()
        r.lift()
        r.focus_force()
        self.entry.focus_set()
        try:  # Tk's own focus_force isn't always enough on Windows
            from . import winclip
            winclip.user32.SetForegroundWindow(int(r.wm_frame(), 16))
        except Exception:
            pass

    def hide(self):
        self.root.withdraw()

    def _maybe_hide(self):
        if self.hide_on_blur and self.root.focus_get() is None:
            self.hide()

    def _schedule(self):
        if self._pending:
            self.root.after_cancel(self._pending)
        self._pending = self.root.after(90, self._refresh)

    def _refresh(self):
        self._pending = None
        query = self.q.get()
        clips, vecs = self.store.snapshot()
        qv = None
        if query.strip() and vecs is not None and self.embedder.ready.is_set():
            qv = self.embedder.encode([query])[0]
        self.results = search.rank(query, clips, vecs, qv, limit=ROWS)
        self.sel = 0
        self._paint()
        mode = "meaning + keyword search" if qv is not None or (vecs is not None and not query) \
            else f"keyword search ({self.embedder.status})"
        extra = self.status()
        self.foot_l.config(text=f"{len(clips)} clips · {mode}" + (f" · {extra}" if extra else ""))

    def _paint(self):
        now = time.time()
        if not self.results:
            self.empty.config(text="Nothing yet. Copy something!" if not self.q.get()
                              else "No matching clips")
            self.empty.place(relx=0.5, rely=0.4, anchor="center")
        else:
            self.empty.place_forget()
        for i, (row, t, m) in enumerate(self.rows):
            if i < len(self.results):
                c = self.results[i]
                bg = SEL if i == self.sel else BG
                meta = " · ".join(x for x in (("📌 pinned" if c.get("pinned") else ""),
                                              app_label(c.get("app", "")),
                                              ago(c["created"], now)) if x)
                for w in (row, t, m):
                    w.config(bg=bg)
                t.config(text=one_line(c["text"], self.f_row, self.list.winfo_width() - 30))
                m.config(text=meta)
                row.pack(fill="x", pady=1)
            else:
                row.pack_forget()

    def _move(self, d):
        if self.results:
            self.sel = (self.sel + d) % len(self.results)
            self._paint()
        return "break"

    def _click(self, i):
        if i < len(self.results):
            self.sel = i
            self._choose(paste=True)

    def _choose(self, paste):
        if not self.results:
            return "break"
        clip = self.results[self.sel]
        self.hide()
        self.on_choose(clip, paste, self.prev_hwnd)
        return "break"

    def _toggle_pin(self):
        if self.results:
            c = self.results[self.sel]
            self.store.set_pinned(c["id"], not c.get("pinned"))
            c["pinned"] = not c.get("pinned")
            self._paint()
        return "break"

    def _delete_key(self, _e):
        # Del edits the query while there is text after the cursor; at the end it deletes the clip.
        if self.entry.index("insert") < len(self.q.get()) or not self.results:
            return None
        self.store.delete(self.results[self.sel]["id"])
        self._refresh()
        return "break"
