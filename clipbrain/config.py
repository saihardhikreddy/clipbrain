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


NULLABLE = {"fallback_hotkey"}   # null turns the fallback off


def _valid(key, value):
    """True when a value from config.json has the same kind as the default."""
    default = DEFAULTS[key]
    if value is None:
        return key in NULLABLE
    if isinstance(default, bool) or isinstance(value, bool):
        return isinstance(default, bool) and isinstance(value, bool)
    if isinstance(default, int):
        return isinstance(value, int) and value >= 0
    if isinstance(default, list):
        return isinstance(value, list) and all(isinstance(v, str) for v in value)
    return isinstance(value, type(default))


def merge(user):
    """DEFAULTS overlaid with the user's settings, keeping a default wherever the user's
    value is the wrong kind. A hand-edited "max_clips": "2000" or "paste_on_enter": "no"
    used to reach the app as is, and a file holding a list instead of an object stopped
    Clip Brain at startup with a TypeError."""
    cfg = dict(DEFAULTS)
    if isinstance(user, dict):
        for key, value in user.items():
            if key not in DEFAULTS or _valid(key, value):
                cfg[key] = value
    return cfg


def load():
    path = data_dir() / "config.json"
    cfg = dict(DEFAULTS)
    if path.exists():
        try:
            cfg = merge(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
    else:
        path.write_text(json.dumps(DEFAULTS, indent=2), encoding="utf-8")
    return cfg
