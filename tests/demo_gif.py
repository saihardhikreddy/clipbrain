"""Records docs/demo.gif and docs/screenshot.png from the real app, with made-up clips.

    .venv\\Scripts\\python tests\\demo_gif.py

Runs Clip Brain from source in a throwaway history with the gradient backdrop, opens the
search window with the hotkey, then drives the page over the DevTools protocol
(tests/demo_cdp.js, needs Node + Playwright). Frames are page screenshots, so nothing else
on the screen can end up in them. Stop any installed Clip Brain first: it holds the hotkey.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
HOME = tempfile.mkdtemp(prefix="clipbrain-demo-")
os.environ["CLIPBRAIN_HOME"] = HOME

from PIL import Image  # noqa: E402

from clipbrain import config, winclip as w  # noqa: E402
from clipbrain.embed import Embedder  # noqa: E402
from clipbrain.store import Store  # noqa: E402
from clipbrain.vault import Vault  # noqa: E402
from tests.e2e_glass import keys  # noqa: E402
from tests.fake_clips import CLIPS, H  # noqa: E402

PORT = 9333
DOCS = os.path.join(ROOT, "docs")


def main():
    cfg = config.load()
    cfg["backdrop"] = "gradient"
    (config.data_dir() / "config.json").write_text(json.dumps(cfg))
    e = Embedder(cfg["model_repo"], cfg["model_files"], os.path.join(os.environ["APPDATA"], "ClipBrain", "models"))
    assert e.load(False), e.status
    s = Store(config.data_dir() / "clips.db", Vault(config.data_dir() / "key.bin"), e)
    now = time.time()
    for text, app, hours in reversed(CLIPS):
        s.add(text, app, now=now - hours * H)
    s.close()

    env = dict(os.environ, WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=f"--remote-debugging-port={PORT}")
    app = subprocess.Popen([sys.executable, "-m", "clipbrain"], cwd=ROOT, env=env)
    frames_dir = tempfile.mkdtemp(prefix="clipbrain-frames-")
    try:
        log = config.data_dir() / "clipbrain.log"
        for _ in range(100):
            time.sleep(0.2)
            if log.exists() and "search hotkey: ctrl+alt+v" in log.read_text():
                break
        else:
            raise SystemExit("app did not register the hotkey (is another Clip Brain running?)")
        time.sleep(3)
        keys((0x11, 0), (0x12, 0), (0x56, 0), (0x56, 1), (0x12, 1), (0x11, 1))
        time.sleep(1.5)
        if not w.user32.IsWindowVisible(w.user32.FindWindowW(None, "Clip Brain Search")):
            raise SystemExit("search window did not open")
        subprocess.run(["node", os.path.join(ROOT, "tests", "demo_cdp.js"), str(PORT), frames_dir],
                       check=True, cwd=frames_dir)
    finally:
        app.kill()

    frames = json.load(open(os.path.join(frames_dir, "frames.json")))
    imgs = [Image.open(f["file"]).convert("RGB") for f in frames]
    width = 640
    small = [im.resize((width, round(im.height * width / im.width)), Image.LANCZOS) for im in imgs]
    pal = [im.quantize(colors=160, method=Image.Quantize.MEDIANCUT) for im in small]
    pal[0].save(os.path.join(DOCS, "demo.gif"), save_all=True, append_images=pal[1:],
                duration=[f["ms"] for f in frames], loop=0, optimize=True)
    still = next(i for i, f in enumerate(frames) if f["ms"] == 1500)  # first query, settled
    imgs[still].save(os.path.join(DOCS, "screenshot.png"))
    print(f"wrote docs/demo.gif ({len(frames)} frames, {os.path.getsize(os.path.join(DOCS, 'demo.gif')) // 1024} KB)")
    shutil.rmtree(frames_dir, ignore_errors=True)
    shutil.rmtree(HOME, ignore_errors=True)


if __name__ == "__main__":
    main()
