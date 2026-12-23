"""Encryption at rest with Windows DPAPI: only this Windows user can read the history."""
import ctypes
import hashlib
import hmac
import os
import sys
from ctypes import wintypes as wt


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


_ENTROPY = b"ClipBrain/v1"

if sys.platform == "win32":
    _crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _crypt32.CryptProtectData.argtypes = [ctypes.POINTER(_Blob), wt.LPCWSTR, ctypes.POINTER(_Blob),
                                          ctypes.c_void_p, ctypes.c_void_p, wt.DWORD,
                                          ctypes.POINTER(_Blob)]
    _crypt32.CryptUnprotectData.argtypes = [ctypes.POINTER(_Blob), ctypes.c_void_p,
                                            ctypes.POINTER(_Blob), ctypes.c_void_p,
                                            ctypes.c_void_p, wt.DWORD, ctypes.POINTER(_Blob)]
    _kernel32.LocalFree.argtypes = [ctypes.c_void_p]


def _blob(data):
    buf = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def protect(data: bytes) -> bytes:
    src, _keep = _blob(data)
    ent, _keep2 = _blob(_ENTROPY)
    out = _Blob()
    if not _crypt32.CryptProtectData(ctypes.byref(src), None, ctypes.byref(ent), None, None,
                                     0x1, ctypes.byref(out)):  # CRYPTPROTECT_UI_FORBIDDEN
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        _kernel32.LocalFree(out.pbData)


def unprotect(data: bytes) -> bytes:
    src, _keep = _blob(data)
    ent, _keep2 = _blob(_ENTROPY)
    out = _Blob()
    if not _crypt32.CryptUnprotectData(ctypes.byref(src), None, ctypes.byref(ent), None, None,
                                       0x1, ctypes.byref(out)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        _kernel32.LocalFree(out.pbData)


class Vault:
    """Encrypts clip text and makes keyed fingerprints for de-duplication.

    The fingerprint key is random, stored DPAPI-protected next to the database, so the
    stored hashes can't be brute-forced into short secrets by someone who copies the file.
    """

    def __init__(self, key_path):
        if os.path.exists(key_path):
            with open(key_path, "rb") as f:
                self._key = unprotect(f.read())
        else:
            self._key = os.urandom(32)
            with open(key_path, "wb") as f:
                f.write(protect(self._key))

    def seal(self, text: str) -> bytes:
        return protect(text.encode("utf-8"))

    def open(self, blob: bytes) -> str:
        return unprotect(blob).decode("utf-8")

    def fingerprint(self, text: str) -> str:
        return hmac.new(self._key, text.encode("utf-8"), hashlib.sha256).hexdigest()
