"""Records docs/demo.gif from the real search window, filled with made-up clips only.

    .venv\\Scripts\\python tests\\demo_gif.py

Uses a throwaway history (CLIPBRAIN_HOME in a temp folder) and never reads or writes the
real clipboard or the real history.
"""
import os
import shutil
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["CLIPBRAIN_HOME"] = tempfile.mkdtemp(prefix="clipbrain-demo-")

from PIL import ImageGrab  # noqa: E402

from clipbrain import config  # noqa: E402
from clipbrain.embed import Embedder  # noqa: E402
from clipbrain.store import Store  # noqa: E402
from clipbrain.ui import SearchWindow  # noqa: E402
from clipbrain.vault import Vault  # noqa: E402

OUT = os.path.join(ROOT, "docs", "demo.gif")
H = 3600
CLIPS = [  # (text, app, hours ago)
    ("Dinner reservation at Olive Garden, Friday 7:30 pm, table for 4", "chrome.exe", 1),
    ("SELECT name, email FROM users WHERE active = 1 ORDER BY created_at DESC;", "Code.exe", 2),
    ("Order #4471 shipped via BlueDart, tracking BD99812, arriving Monday", "msedge.exe", 5),
    ("https://github.com/example/weather-app/pull/42", "chrome.exe", 7),
    ("Team sync moved to 221B Baker Street, 3rd floor, Thursday 3 pm", "OUTLOOK.EXE", 26),
    ("def fib(n):\n    return n if n < 2 else fib(n - 1) + fib(n - 2)", "Code.exe", 30),
    ("Flight AI 302 departs Hyderabad 06:45, gate 12, seat 14C", "msedge.exe", 50),
    ("Remember to renew the car insurance before the 28th", "Notepad.exe", 52),
    ("The mitochondria is the powerhouse of the cell", "WINWORD.EXE", 70),
    ("npm install --save-dev vitest @testing-library/react", "WindowsTerminal.exe", 90),
    ("Guest wifi: CoffeeLab-5G, ask the counter for the code", "Telegram.exe", 120),
    ("Rent for December: 18,500, due on the 5th", "WhatsApp.exe", 150),
]
SCRIPT = ["", "where is my package", "meeting location", "that sql thing", "plane ticket"]


def main():
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(1)  # so Tk and the screen grab agree on pixels
    home = config.data_dir()
    src = os.path.join(os.environ.get("APPDATA", ""), "ClipBrain", "models")
    emb = Embedder(config.DEFAULTS["model_repo"], config.DEFAULTS["model_files"],
                   src if os.path.isdir(src) else home / "models")
    assert emb.load(), emb.status
    store = Store(home / "clips.db", Vault(home / "key.bin"), emb)
    now = time.time()
    for text, app, hours in reversed(CLIPS):
        store.add(text, app, now=now - hours * H)
    win = SearchWindow(store, emb, lambda *a: None)
    threading.Thread(target=win.run, daemon=True).start()
    time.sleep(1.0)
    win.hide_on_blur = False
    win.show(None)
    time.sleep(1.0)

    box = {}

    def measure():
        r = win.root
        box["b"] = (r.winfo_rootx(), r.winfo_rooty(),
                    r.winfo_rootx() + r.winfo_width(), r.winfo_rooty() + r.winfo_height())
    win.calls.put(("call", measure))
    time.sleep(0.3)
    frames, durations = [], []

    def snap(ms):
        frames.append(ImageGrab.grab(box["b"], all_screens=True).convert("RGB"))
        durations.append(ms)

    def set_query(q):
        win.calls.put(("call", lambda: win.q.set(q)))

    snap(1400)
    for q in SCRIPT[1:]:
        for i in range(1, len(q) + 1):
            set_query(q[:i])
            time.sleep(0.07)
            snap(70)
        time.sleep(0.4)
        snap(1800)
        if q == SCRIPT[1]:
            key = len(frames) - 1
        set_query("")
        time.sleep(0.3)
    win.quit()

    w = 640
    small = [f.resize((w, int(f.height * w / f.width))) for f in frames]
    pal = [f.quantize(colors=128, method=2) for f in small]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    pal[0].save(OUT, save_all=True, append_images=pal[1:], duration=durations, loop=0, optimize=True)
    frames[key].save(os.path.join(ROOT, "docs", "screenshot.png"))
    print(f"wrote {OUT} ({len(frames)} frames, {os.path.getsize(OUT) // 1024} KB)")
    store.close()
    shutil.rmtree(os.environ["CLIPBRAIN_HOME"], ignore_errors=True)


if __name__ == "__main__":
    main()
