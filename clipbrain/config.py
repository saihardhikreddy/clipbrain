"""Settings in %APPDATA%\\ClipBrain\\config.json (created with defaults on first run)."""
import json
import os
from pathlib import Path

from .privacy import DEFAULT_IGNORED_APPS

DEFAULTS = {
    "hotkey": "ctrl+alt+v",            # opens the search box
    "fallback_hotkey": "ctrl+shift+space",
    "backdrop": "desktop",             # glass bends a snapshot of what's behind it; "gradient" for none
    "paste_on_enter": True,            # Enter pastes into the app you came from; Shift+Enter copies only
    "max_clips": 2000,                 # oldest unpinned clips are dropped past this
    "max_age_days": 30,                # unpinned clips older than this are dropped (0 = keep forever)
    "max_clip_chars": 20000,           # longer clips are skipped
    "skip_passwords": True,            # skip lone tokens that look like passwords
    "ignored_apps": DEFAULT_IGNORED_APPS,
    "model_repo": "Xenova/all-MiniLM-L6-v2",
    "model_files": ["onnx/model_quantized.onnx", "tokenizer.json"],
}


def data_dir():
    d = Path(os.environ.get("CLIPBRAIN_HOME") or Path(os.environ.get("APPDATA", Path.home())) / "ClipBrain")
    d.mkdir(parents=True, exist_ok=True)
    return d


def load():
    path = data_dir() / "config.json"
    cfg = dict(DEFAULTS)
    if path.exists():
        try:
            cfg.update(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
    else:
        path.write_text(json.dumps(DEFAULTS, indent=2), encoding="utf-8")
    return cfg
