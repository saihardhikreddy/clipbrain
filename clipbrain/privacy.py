"""Decides which clips are too sensitive to keep.

Everything here is a pure function of the text (plus the source app name), so it can be
unit-tested without touching the real clipboard.
"""
import math
import re

# Apps whose clipboard content is never stored. Matched on the exe name, case-insensitive.
DEFAULT_IGNORED_APPS = [
    "keepass.exe", "keepassxc.exe", "1password.exe", "bitwarden.exe", "lastpass.exe",
    "dashlane.exe", "enpass.exe", "nordpass.exe", "protonpass.exe", "roboform.exe",
    "keeper.exe", "passwordsafe.exe", "authy desktop.exe",
]

_SECRET_PATTERNS = [
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("AWS access key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})")),
    ("API key", re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_\-]{20,}")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("Stripe key", re.compile(r"\b(?:sk|rk)_live_[0-9A-Za-z]{16,}")),
    ("JWT", re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}")),
    ("connection string password",
     re.compile(r"(?i)\b(?:password|pwd|passwd)\s*[=:]\s*\S{4,}")),
    ("URL with password", re.compile(r"\b[a-z][a-z0-9+.\-]*://[^/\s:@]+:[^/\s@]+@")),
    # Azure storage / Service Bus / Event Hub connection strings and SAS URLs.
    ("Azure key", re.compile(r"(?i)\b(?:AccountKey|SharedAccessKey)\s*=\s*[A-Za-z0-9+/]{20,}={0,2}")),
    ("Azure SAS signature", re.compile(r"[?&]sig=[A-Za-z0-9%+/]{20,}")),
    ("bearer token", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/\-]{20,}=*")),
    ("GitLab token", re.compile(r"\bglpat-[A-Za-z0-9_\-]{20,}")),
    ("npm token", re.compile(r"\bnpm_[A-Za-z0-9]{36}\b")),
    ("Hugging Face token", re.compile(r"\bhf_[A-Za-z0-9]{30,}\b")),
    ("SendGrid key", re.compile(r"\bSG\.[A-Za-z0-9_\-]{22}\.[A-Za-z0-9_\-]{43}\b")),
]

_CARD_RE = re.compile(r"(?<!\d)(?:\d[ \-]?){12,18}\d(?!\d)")


def _luhn_ok(digits):
    total, alt = 0, False
    for ch in reversed(digits):
        d = ord(ch) - 48
        if alt:
            d *= 2
            if d > 9:
                d -= 9
        total += d
        alt = not alt
    return total % 10 == 0


def _has_card_number(text):
    for m in _CARD_RE.finditer(text):
        digits = re.sub(r"\D", "", m.group())
        if 13 <= len(digits) <= 19 and _luhn_ok(digits) and len(set(digits)) > 1:
            return True
    return False


def _entropy(s):
    counts = {}
    for ch in s:
        counts[ch] = counts.get(ch, 0) + 1
    n = len(s)
    return -sum(c / n * math.log2(c / n) for c in counts.values())


def looks_like_password(text):
    """A lone token that mixes character classes like a generated password would."""
    t = text.strip()
    if not (8 <= len(t) <= 64) or any(c.isspace() for c in t):
        return False
    if "://" in t or t.startswith(("www.", "#", "@")) or re.fullmatch(r"[\w.+\-]+@[\w\-]+\.[\w.]+", t):
        return False  # links, hashtags, handles and email addresses are not passwords
    classes = sum([
        any(c.islower() for c in t),
        any(c.isupper() for c in t),
        any(c.isdigit() for c in t),
        any(not c.isalnum() for c in t),
    ])
    if classes < 3:
        return False
    # Without a symbol, only count it when digits sit inside the letters (p4ssW0rd), so
    # identifiers like getUserName2 or Invoice2024 stay.
    if all(c.isalnum() for c in t) and not re.search(r"[A-Za-z]\d+[A-Za-z]", t):
        return False
    # Paths and file names like Report_2024.pdf are fine.
    if t.count("\\") + t.count("/") >= 2 or re.fullmatch(r"[\w\-]+\.[A-Za-z0-9]{2,4}", t):
        return False
    return _entropy(t) >= 3.0


def sensitive_reason(text, source_app="", ignored_apps=None, check_passwords=True):
    """Return why a clip must not be stored, or None if it is fine to keep."""
    apps = [a.lower() for a in (DEFAULT_IGNORED_APPS if ignored_apps is None else ignored_apps)]
    if source_app and source_app.lower() in apps:
        return f"copied from {source_app}"
    for name, pat in _SECRET_PATTERNS:
        if pat.search(text):
            return f"contains a secret ({name})"
    if _has_card_number(text):
        return "looks like a card number"
    if check_passwords and looks_like_password(text):
        return "looks like a password"
    return None
