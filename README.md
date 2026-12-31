<div align="center">

<img src="docs/icon.png" width="72" alt="Clip Brain icon">

# Clip Brain

**Clipboard history you search by meaning. Windows, 100% offline.**

Everything you copy is kept in a private, encrypted history. Press <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>V</kbd>,
type what you *remember* ("where is my package", "that sql thing", "plane ticket"), and
press <kbd>Enter</kbd> to paste it. A small AI model on your PC understands the meaning, so
you don't need the exact words.

[![Release](https://img.shields.io/github/v/release/saihardhikreddy/clipbrain?label=download&color=7c5cff)](https://github.com/saihardhikreddy/clipbrain/releases/latest)
[![CI](https://github.com/saihardhikreddy/clipbrain/actions/workflows/ci.yml/badge.svg)](https://github.com/saihardhikreddy/clipbrain/actions/workflows/ci.yml)
![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows)
![Offline](https://img.shields.io/badge/runs-100%25%20offline-2ea44f)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

<img src="docs/demo.gif" alt="Searching clipboard history by meaning: 'where is my package' finds a shipping update" width="640">

<sub>The demo uses made-up clips.</sub>

</div>

## Features

- **Search by meaning.** "where is my package" finds *Order #4471 shipped via BlueDart*.
  Exact words and partial words work too, and results are ranked by meaning, matching words
  and how recent the clip is.
- **Paste straight back.** <kbd>Enter</kbd> pastes the clip into the app you were in.
  <kbd>Shift</kbd>+<kbd>Enter</kbd> only copies it.
- **Liquid glass.** The search box is Apple-style liquid glass (refraction, frost, rim light,
  spring motion) drawn over a snapshot of your own desktop, so it bends whatever is behind it.
  Leave the field empty for a moment and its filters bud off as droplets: **Pinned**,
  **Links** and **Code**.
- **Pin what matters.** <kbd>Ctrl</kbd>+<kbd>P</kbd> pins a clip so it stays at the top and
  is never cleaned up. <kbd>Ctrl</kbd>+<kbd>Del</kbd> removes a clip.
- **Private by design.** See [Privacy](#privacy). Nothing leaves your PC.
- **Light.** A 22 MB model (MiniLM, quantized) on ONNX Runtime embeds a clip in about 3 ms
  on the CPU. No PyTorch, no GPU needed, no account.
- **Stays out of the way.** Just a tray icon. It starts with Windows, and the tray menu can
  pause capture at any time.

## Download

1. Download **`ClipBrain-<version>-win64.zip`** from the
   [latest release](https://github.com/saihardhikreddy/clipbrain/releases/latest).
2. Unzip it anywhere, for example `%LOCALAPPDATA%\Programs\ClipBrain`.
3. Run **`ClipBrain.exe`**. The exe isn't code-signed yet, so if Windows SmartScreen warns
   you, click **More info → Run anyway**.

The model is inside the zip, so meaning search works offline from the first launch.

| Shortcut | Does |
| --- | --- |
| <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>V</kbd> | Open search (falls back to <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>Space</kbd> if taken) |
| <kbd>↑</kbd> <kbd>↓</kbd> | Choose a clip |
| <kbd>Enter</kbd> | Paste it into the app you came from |
| <kbd>Shift</kbd>+<kbd>Enter</kbd> | Copy it only |
| <kbd>Ctrl</kbd>+<kbd>P</kbd> | Pin or unpin |
| <kbd>Ctrl</kbd>+<kbd>Del</kbd> | Delete the clip |
| <kbd>Esc</kbd> | Close |

## Privacy

A clipboard tool sees passwords, keys and card numbers, so Clip Brain is careful about what
it keeps:

- **Encrypted at rest.** Clip text is encrypted with Windows DPAPI, so only your Windows
  account can read `%APPDATA%\ClipBrain\clips.db`. Duplicates are found with a keyed hash,
  not plain text.
- **Respects "don't record this".** Password managers mark their copies with
  `ExcludeClipboardContentFromMonitorProcessing`, `Clipboard Viewer Ignore` or
  `CanIncludeInClipboardHistory = 0`. Those clips are never read.
- **Ignores password managers** (KeePass, KeePassXC, 1Password, Bitwarden, LastPass,
  Dashlane, Enpass, NordPass, Proton Pass and others) entirely.
- **Skips secrets it recognises:** private keys, AWS, GitHub, OpenAI/Anthropic, Slack,
  Google and Stripe keys, JWTs, Azure account keys and SAS links, bearer tokens, `password=` strings, URLs with a
  password, card numbers
  (Luhn-checked), and lone tokens that look like a generated password.
- **Forgets.** Unpinned clips older than 30 days, or beyond the newest 2,000, are deleted.
  "Clear history" in the tray deletes everything that isn't pinned.
- **Offline.** No network requests at all in the release build. Running from source, the
  model is downloaded once from Hugging Face.
- The log (`%APPDATA%\ClipBrain\clipbrain.log`) records status only, never clip text.
- The desktop snapshot behind the glass is taken when you open search, kept in memory only,
  and dropped when the box closes. Set `"backdrop": "gradient"` to turn it off.

## How it compares

| | Clip Brain | Windows clipboard (Win+V) | Ditto |
| --- | :---: | :---: | :---: |
| Search by meaning | ✅ | ❌ | ❌ |
| Keyword search | ✅ | ❌ | ✅ |
| History size | 2,000 (configurable) | 25 | Configurable |
| Paste back with Enter | ✅ | ✅ | ✅ |
| Runs offline | ✅ | ✅ (unless you turn on sync) | ✅ |
| Free and open source | ✅ | ❌ | ✅ |

## Settings

`%APPDATA%\ClipBrain\config.json` is created on first launch. Restart Clip Brain after
editing it. A value of the wrong kind (such as `"2000"` in quotes, or a negative number) is
ignored and the default used instead; set `fallback_hotkey` to `null` to turn it off.

| Key | Default | Meaning |
| --- | --- | --- |
| `hotkey` | `ctrl+alt+v` | Opens search |
| `fallback_hotkey` | `ctrl+shift+space` | Used if the hotkey is taken |
| `backdrop` | `desktop` | What the glass bends: your desktop, or `gradient` for a fixed backdrop |
| `paste_on_enter` | `true` | Enter pastes, not just copies |
| `max_clips` | `2000` | Unpinned clips kept |
| `max_age_days` | `30` | Unpinned clips older than this are deleted (`0` keeps them) |
| `max_clip_chars` | `20000` | Longer clips are skipped |
| `skip_passwords` | `true` | Skip lone tokens that look like passwords |
| `ignored_apps` | password managers | Exe names whose copies are never stored |

## Build from source

Needs Python 3.13 on Windows.

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\pythonw ClipBrain.pyw
```

```powershell
.\build.ps1      # dist\ClipBrain\ClipBrain.exe, with the model bundled
.\install.ps1    # copies it to %LOCALAPPDATA%\Programs\ClipBrain and adds a Start menu entry
```

Tests (the meaning-search test downloads the 22 MB model once):

```powershell
$env:CLIPBRAIN_TEST_MODEL = "1"; .venv\Scripts\python tests\test_core.py
```

`tests\e2e_clipboard.py` checks the live clipboard listener and puts your clipboard back
afterwards. `tests\e2e_glass.py` opens the real search window with made-up clips.
`tests\demo_gif.py` records `docs/demo.gif` from made-up clips in a throwaway history
(needs Node with Playwright).

## How it works

1. A hidden window registers with `AddClipboardFormatListener` and gets
   `WM_CLIPBOARDUPDATE` on every copy.
2. The clip goes through the privacy checks, then is encrypted and stored in SQLite.
3. MiniLM turns the clip into a 384-number vector (`all-MiniLM-L6-v2`, int8, ONNX Runtime).
4. The search box is a WebView2 window (pywebview) running Liquid Glass UI.
5. Your query gets a vector too. Clips are ranked by cosine similarity, blended with
   keyword matches and recency.

Also by the same author: [GhostText](https://github.com/saihardhikreddy/ghosttext), offline
AI autocomplete for every Windows app.

## Credits

The glass is [Liquid Glass UI](https://github.com/bilalgursen/liquid-glass) by Bilal Abdullah
Gürşen (MIT, see `clipbrain/web/LICENSE`), installed unchanged through the
[liquid glass builder](https://liquid-glass-builder.vercel.app).

## License

[MIT](LICENSE)
