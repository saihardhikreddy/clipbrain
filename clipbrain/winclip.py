"""Win32 plumbing: clipboard listener, global hotkey, reading/writing text, pasting."""
import ctypes
import logging
import os
import threading
import time
from ctypes import wintypes as wt

log = logging.getLogger("clipbrain")
user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
HWND_MESSAGE = wt.HWND(-3)
WM_CLIPBOARDUPDATE, WM_HOTKEY, WM_CLOSE, WM_DESTROY = 0x031D, 0x0312, 0x0010, 0x0002
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x2
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH), ("lpszMenuName", wt.LPCWSTR),
                ("lpszClassName", wt.LPCWSTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class _U(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _U)]


def _sig(fn, res, *args):
    fn.restype, fn.argtypes = res, list(args)


_sig(user32.DefWindowProcW, LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
_sig(user32.RegisterClassW, wt.ATOM, ctypes.POINTER(WNDCLASSW))
_sig(user32.CreateWindowExW, wt.HWND, wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int,
     ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID)
_sig(user32.AddClipboardFormatListener, wt.BOOL, wt.HWND)
_sig(user32.RemoveClipboardFormatListener, wt.BOOL, wt.HWND)
_sig(user32.RegisterHotKey, wt.BOOL, wt.HWND, ctypes.c_int, wt.UINT, wt.UINT)
_sig(user32.UnregisterHotKey, wt.BOOL, wt.HWND, ctypes.c_int)
_sig(user32.GetMessageW, wt.BOOL, ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT)
_sig(user32.TranslateMessage, wt.BOOL, ctypes.POINTER(wt.MSG))
_sig(user32.DispatchMessageW, LRESULT, ctypes.POINTER(wt.MSG))
_sig(user32.PostMessageW, wt.BOOL, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
_sig(user32.DestroyWindow, wt.BOOL, wt.HWND)
_sig(user32.PostQuitMessage, None, ctypes.c_int)
_sig(user32.OpenClipboard, wt.BOOL, wt.HWND)
_sig(user32.CloseClipboard, wt.BOOL)
_sig(user32.EmptyClipboard, wt.BOOL)
_sig(user32.GetClipboardData, wt.HANDLE, wt.UINT)
_sig(user32.SetClipboardData, wt.HANDLE, wt.UINT, wt.HANDLE)
_sig(user32.IsClipboardFormatAvailable, wt.BOOL, wt.UINT)
_sig(user32.RegisterClipboardFormatW, wt.UINT, wt.LPCWSTR)
_sig(user32.GetClipboardOwner, wt.HWND)
_sig(user32.GetForegroundWindow, wt.HWND)
_sig(user32.SetForegroundWindow, wt.BOOL, wt.HWND)
_sig(user32.GetWindowThreadProcessId, wt.DWORD, wt.HWND, ctypes.POINTER(wt.DWORD))
_sig(user32.SendInput, wt.UINT, wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
_sig(user32.GetAsyncKeyState, ctypes.c_short, ctypes.c_int)
_sig(user32.GetClipboardSequenceNumber, wt.DWORD)
_sig(kernel32.GlobalLock, wt.LPVOID, wt.HGLOBAL)
_sig(kernel32.GlobalUnlock, wt.BOOL, wt.HGLOBAL)
_sig(kernel32.GlobalAlloc, wt.HGLOBAL, wt.UINT, ctypes.c_size_t)
_sig(kernel32.GlobalFree, wt.HGLOBAL, wt.HGLOBAL)
_sig(kernel32.GetModuleHandleW, wt.HMODULE, wt.LPCWSTR)
_sig(kernel32.OpenProcess, wt.HANDLE, wt.DWORD, wt.BOOL, wt.DWORD)
_sig(kernel32.CloseHandle, wt.BOOL, wt.HANDLE)
_sig(kernel32.QueryFullProcessImageNameW, wt.BOOL, wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD))

RECT, POINT = wt.RECT, wt.POINT


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]


_sig(user32.FindWindowW, wt.HWND, wt.LPCWSTR, wt.LPCWSTR)
_sig(user32.GetCursorPos, wt.BOOL, ctypes.POINTER(wt.POINT))
_sig(user32.GetWindowRect, wt.BOOL, wt.HWND, ctypes.POINTER(wt.RECT))
_sig(user32.SetWindowPos, wt.BOOL, wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
     ctypes.c_int, wt.UINT)
_sig(user32.MonitorFromPoint, wt.HANDLE, wt.POINT, wt.DWORD)
_sig(user32.GetMonitorInfoW, wt.BOOL, wt.HANDLE, ctypes.POINTER(MONITORINFO))
_sig(user32.AttachThreadInput, wt.BOOL, wt.DWORD, wt.DWORD, wt.BOOL)
_sig(user32.BringWindowToTop, wt.BOOL, wt.HWND)
_sig(user32.IsWindowVisible, wt.BOOL, wt.HWND)
_sig(kernel32.GetCurrentThreadId, wt.DWORD)


def monitor_work_area(pt):
    """(left, top, right, bottom) of the work area of the monitor holding pt."""
    mi = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    user32.GetMonitorInfoW(user32.MonitorFromPoint(pt, 2), ctypes.byref(mi))  # MONITOR_DEFAULTTONEAREST
    r = mi.rcWork
    return r.left, r.top, r.right, r.bottom


def force_foreground(hwnd):
    """Bring our window to the front with keyboard focus (we were just sent the hotkey)."""
    fg = user32.GetForegroundWindow()
    me = kernel32.GetCurrentThreadId()
    other = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    if other and other != me:
        user32.AttachThreadInput(me, other, True)
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if other and other != me:
            user32.AttachThreadInput(me, other, False)


# Formats that password managers and other apps set to say "don't record this clip".
_PRIVATE_FORMATS = ["ExcludeClipboardContentFromMonitorProcessing", "Clipboard Viewer Ignore"]
_HISTORY_FORMAT = "CanIncludeInClipboardHistory"  # DWORD 0 means "keep out of history"


def process_name(hwnd):
    if not hwnd:
        return ""
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = wt.DWORD(len(buf))
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
            return os.path.basename(buf.value)
        return ""
    finally:
        kernel32.CloseHandle(h)


def _open_clipboard(hwnd=None, tries=10):
    for _ in range(tries):
        if user32.OpenClipboard(hwnd):
            return True
        time.sleep(0.02)  # another app has it open
    return False


def read_clipboard():
    """Return (text or None, private_flag). private_flag is True when the app that copied
    asked clipboard tools not to record it."""
    if not _open_clipboard():
        return None, False
    try:
        for name in _PRIVATE_FORMATS:
            if user32.IsClipboardFormatAvailable(user32.RegisterClipboardFormatW(name)):
                return None, True
        fmt = user32.RegisterClipboardFormatW(_HISTORY_FORMAT)
        if user32.IsClipboardFormatAvailable(fmt):
            h = user32.GetClipboardData(fmt)
            p = kernel32.GlobalLock(h) if h else None
            if p:
                try:
                    if ctypes.c_uint32.from_address(p).value == 0:
                        return None, True
                finally:
                    kernel32.GlobalUnlock(h)
        if not user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
            return None, False
        h = user32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return None, False
        p = kernel32.GlobalLock(h)
        if not p:
            return None, False
        try:
            return ctypes.wstring_at(p), False
        finally:
            kernel32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()


def write_clipboard(text, hwnd=None):
    data = text.encode("utf-16-le") + b"\0\0"
    if not _open_clipboard(hwnd):
        return False
    try:
        user32.EmptyClipboard()
        h = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        p = kernel32.GlobalLock(h)
        ctypes.memmove(p, data, len(data))
        kernel32.GlobalUnlock(h)
        if not user32.SetClipboardData(CF_UNICODETEXT, h):
            kernel32.GlobalFree(h)
            return False
        return True
    finally:
        user32.CloseClipboard()


def send_ctrl_v():
    # Wait for the hotkey's own modifiers to be released, or the target sees Ctrl+Alt+V.
    for _ in range(50):
        if not any(user32.GetAsyncKeyState(k) & 0x8000 for k in (0x10, 0x11, 0x12, 0x5B, 0x5C)):
            break
        time.sleep(0.02)
    seq = []
    for vk, up in ((0x11, 0), (0x56, 0), (0x56, 2), (0x11, 2)):
        i = INPUT(type=1)
        i.u.ki = KEYBDINPUT(wVk=vk, dwFlags=up)
        seq.append(i)
    arr = (INPUT * len(seq))(*seq)
    user32.SendInput(len(seq), arr, ctypes.sizeof(INPUT))


_VK = {"space": 0x20, "enter": 0x0D, "tab": 0x09, "insert": 0x2D, "`": 0xC0, ";": 0xBA,
       "'": 0xDE, ",": 0xBC, ".": 0xBE, "/": 0xBF}


def parse_hotkey(spec):
    mods, vk = 0, None
    for part in spec.lower().replace(" ", "").split("+"):
        if part in ("ctrl", "control"):
            mods |= MOD_CONTROL
        elif part == "alt":
            mods |= MOD_ALT
        elif part == "shift":
            mods |= MOD_SHIFT
        elif part in ("win", "super"):
            mods |= MOD_WIN
        elif part in _VK:
            vk = _VK[part]
        elif len(part) == 1 and part.isalnum():
            vk = ord(part.upper())
        elif part.startswith("f") and part[1:].isdigit():
            vk = 0x6F + int(part[1:])
        else:
            raise ValueError(f"unknown key {part!r} in hotkey {spec!r}")
    if vk is None:
        raise ValueError(f"hotkey {spec!r} has no key")
    return mods, vk


class ClipWatcher:
    """Owns a hidden message-only window on its own thread.

    on_clip(text, app, private) runs for every clipboard change; on_hotkey(prev_hwnd) runs
    when the search hotkey is pressed (prev_hwnd is the window to paste back into).
    """

    def __init__(self, on_clip, on_hotkey, hotkeys):
        self.on_clip, self.on_hotkey, self.hotkeys = on_clip, on_hotkey, hotkeys
        self.hwnd = None
        self.hotkey_used = None
        self.started = threading.Event()
        self._proc = WNDPROC(self._wndproc)  # keep a reference
        self.thread = threading.Thread(target=self._run, daemon=True, name="clipwatch")

    def start(self):
        self.thread.start()
        self.started.wait(5)

    def stop(self):
        if self.hwnd:
            user32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)

    def _wndproc(self, hwnd, msg, wp, lp):
        try:
            if msg == WM_CLIPBOARDUPDATE:
                owner = user32.GetClipboardOwner()
                app = process_name(owner) or process_name(user32.GetForegroundWindow())
                text, private = read_clipboard()
                self.on_clip(text, app, private)
                return 0
            if msg == WM_HOTKEY:
                self.on_hotkey(user32.GetForegroundWindow())
                return 0
            if msg == WM_CLOSE:
                user32.RemoveClipboardFormatListener(hwnd)
                user32.UnregisterHotKey(hwnd, 1)
                user32.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
        except Exception:
            log.exception("clipboard window handler failed")
            return 0
        return user32.DefWindowProcW(hwnd, msg, wp, lp)

    def _run(self):
        hinst = kernel32.GetModuleHandleW(None)
        wc = WNDCLASSW(lpfnWndProc=self._proc, hInstance=hinst, lpszClassName="ClipBrainListener")
        user32.RegisterClassW(ctypes.byref(wc))
        self.hwnd = user32.CreateWindowExW(0, "ClipBrainListener", "Clip Brain", 0, 0, 0, 0, 0,
                                           HWND_MESSAGE, None, hinst, None)
        user32.AddClipboardFormatListener(self.hwnd)
        for spec in self.hotkeys:
            try:
                mods, vk = parse_hotkey(spec)
            except ValueError as e:
                log.warning("%s", e)
                continue
            if user32.RegisterHotKey(self.hwnd, 1, mods | MOD_NOREPEAT, vk):
                self.hotkey_used = spec
                break
            log.warning("hotkey %s is taken by another app", spec)
        log.info("search hotkey: %s", self.hotkey_used or "none available")
        self.started.set()
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
