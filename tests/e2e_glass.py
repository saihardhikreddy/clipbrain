"""Opens the real glass search window with made-up clips and screenshots it.

    .venv\\Scripts\\python tests\\e2e_glass.py <out_dir>

Runs Clip Brain from source in a throwaway CLIPBRAIN_HOME with the "gradient" backdrop
(so no screen content ends up in the screenshots). Stop any installed Clip Brain first:
it holds the hotkey. Keys are only sent once our own window is in front.
"""
import ctypes
import json
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
HOME = tempfile.mkdtemp(prefix="clipbrain-e2e-")
os.environ["CLIPBRAIN_HOME"] = HOME

from PIL import ImageGrab  # noqa: E402

from clipbrain import config, winclip as w  # noqa: E402
from clipbrain.embed import Embedder  # noqa: E402
from clipbrain.store import Store  # noqa: E402
from clipbrain.vault import Vault  # noqa: E402
from tests.fake_clips import CLIPS, H  # noqa: E402


def keys(*seq):
    arr = []
    for vk, up in seq:
        i = w.INPUT(type=1)
        scan = ctypes.windll.user32.MapVirtualKeyW(vk, 0)  # Chromium needs the scan code too
        i.u.ki = w.KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=2 if up else 0)
        arr.append(i)
    w.user32.SendInput(len(arr), (w.INPUT * len(arr))(*arr), ctypes.sizeof(w.INPUT))


def main(out):
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
    cfg = config.load()
    cfg["backdrop"] = "gradient"
    (config.data_dir() / "config.json").write_text(json.dumps(cfg))
    models = os.path.join(os.environ["APPDATA"], "ClipBrain", "models")
    e = Embedder(cfg["model_repo"], cfg["model_files"], models)
    assert e.load(False), e.status
    s = Store(config.data_dir() / "clips.db", Vault(config.data_dir() / "key.bin"), e)
    now = time.time()
    for text, app, hours in reversed(CLIPS):
        s.add(text, app, now=now - hours * H)
    s.close()
    os.makedirs(config.data_dir() / "models", exist_ok=True)

    env = dict(os.environ, CLIPBRAIN_HOME=HOME, CLIPBRAIN_E2E_QUERY="where is my package")
    proc = subprocess.Popen([sys.executable, "-m", "clipbrain"], cwd=ROOT, env=env)
    log = config.data_dir() / "clipbrain.log"
    try:
        for _ in range(100):
            time.sleep(0.2)
            if log.exists() and "search hotkey: ctrl+alt+v" in log.read_text():
                break
        else:
            raise SystemExit("app did not register the hotkey (is another Clip Brain running?)")
        time.sleep(3)  # let WebView2 load the page
        keys((0x11, 0), (0x12, 0), (0x56, 0), (0x56, 1), (0x12, 1), (0x11, 1))
        hwnd = None
        for _ in range(30):
            time.sleep(0.2)
            hwnd = w.user32.FindWindowW(None, "Clip Brain Search")
            if hwnd and w.user32.GetForegroundWindow() == hwnd:
                break
        else:
            raise SystemExit("search window did not come to the front; not typing anything")
        time.sleep(0.6)
        r = w.RECT()
        w.user32.GetWindowRect(hwnd, ctypes.byref(r))
        box = (r.left, r.top, r.right, r.bottom)
        ImageGrab.grab(box, all_screens=True).save(os.path.join(out, "open.png"))
        # Synthetic keys don't reach WebView2 on every PC (a keyboard hook like GhostText's
        # can eat them), so the app types the query itself when this env var is set.
        time.sleep(2.0)
        ImageGrab.grab(box, all_screens=True).save(os.path.join(out, "search.png"))
        if w.user32.GetForegroundWindow() == hwnd:
            keys((0x1B, 0), (0x1B, 1))  # Esc clears the field
            time.sleep(0.3)
            keys((0x1B, 0), (0x1B, 1))  # Esc again hides the window
        time.sleep(0.8)
        print("hidden after Esc:", not w.user32.IsWindowVisible(hwnd))
    finally:
        proc.kill()
        print(log.read_text())


if __name__ == "__main__":
    main(sys.argv[1])
