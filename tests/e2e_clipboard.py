"""Checks the real clipboard listener with made-up text, then restores the clipboard.

    .venv\\Scripts\\python tests\\e2e_clipboard.py
"""
import ctypes
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from clipbrain import winclip as w  # noqa: E402

seen = []


def main():
    saved, _ = w.read_clipboard()
    watcher = w.ClipWatcher(lambda t, app, private: seen.append((t, app, private)),
                            lambda hwnd: None, [])
    watcher.start()
    try:
        w.write_clipboard("Order #4471 shipped via BlueDart")
        time.sleep(0.4)
        assert any(t == "Order #4471 shipped via BlueDart" and not p for t, _a, p in seen), seen

        # A password manager style copy: text plus the "don't record me" format.
        fmt = w.user32.RegisterClipboardFormatW("ExcludeClipboardContentFromMonitorProcessing")
        w.user32.OpenClipboard(None)
        w.user32.EmptyClipboard()
        data = "made-up-secret".encode("utf-16-le") + b"\0\0"
        h = w.kernel32.GlobalAlloc(w.GMEM_MOVEABLE, len(data))
        ctypes.memmove(w.kernel32.GlobalLock(h), data, len(data))
        w.kernel32.GlobalUnlock(h)
        w.user32.SetClipboardData(w.CF_UNICODETEXT, h)
        w.user32.SetClipboardData(fmt, w.kernel32.GlobalAlloc(w.GMEM_MOVEABLE, 1))
        w.user32.CloseClipboard()
        time.sleep(0.4)
        assert seen[-1][0] is None and seen[-1][2], seen[-1]
        print("clipboard listener OK")
    finally:
        watcher.stop()
        if saved is not None:
            w.write_clipboard(saved)


if __name__ == "__main__":
    main()
