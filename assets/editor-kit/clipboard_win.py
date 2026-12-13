# -*- coding: utf-8 -*-
"""Windows clipboard bridge for the Haiwell `svgdata` business format.

Mechanism borrowed from a local HTML-editor skill, implemented independently
here: register the format BY NAME (never by numeric ID), refuse to publish
if the clipboard changed while the payload was being built, then read back
every byte and compare SHA256 before reporting success.

Only `svgdata` is ever published. No OLE pointers or foreign formats are
replayed; whether Haiwell additionally requires DataObject/Ole Private Data
on paste is an explicitly unverified question.
"""
from __future__ import annotations

import hashlib
import time

FORMAT_NAME = "svgdata"
ALLOWED_FORMATS = (FORMAT_NAME,)
MAX_SIZE = 16 * 1024 * 1024

try:
    import ctypes as C
    from ctypes import wintypes as W

    _u = C.WinDLL("user32", use_last_error=True)
    _k = C.WinDLL("kernel32", use_last_error=True)

    def _bind(lib, name, restype, *argtypes):
        fn = getattr(lib, name)
        fn.restype = restype
        fn.argtypes = argtypes
        return fn

    _Open = _bind(_u, "OpenClipboard", W.BOOL, W.HWND)
    _Close = _bind(_u, "CloseClipboard", W.BOOL)
    _Empty = _bind(_u, "EmptyClipboard", W.BOOL)
    _Register = _bind(_u, "RegisterClipboardFormatW", W.UINT, W.LPCWSTR)
    _Set = _bind(_u, "SetClipboardData", W.HANDLE, W.UINT, W.HANDLE)
    _Get = _bind(_u, "GetClipboardData", W.HANDLE, W.UINT)
    _Sequence = _bind(_u, "GetClipboardSequenceNumber", W.DWORD)
    _Create = _bind(_u, "CreateWindowExW", W.HWND, W.DWORD, W.LPCWSTR, W.LPCWSTR,
                    W.DWORD, C.c_int, C.c_int, C.c_int, C.c_int, W.HWND,
                    W.HMENU, W.HINSTANCE, C.c_void_p)
    _Destroy = _bind(_u, "DestroyWindow", W.BOOL, W.HWND)
    _Alloc = _bind(_k, "GlobalAlloc", W.HGLOBAL, W.UINT, C.c_size_t)
    _Free = _bind(_k, "GlobalFree", W.HGLOBAL, W.HGLOBAL)
    _Lock = _bind(_k, "GlobalLock", C.c_void_p, W.HGLOBAL)
    _Unlock = _bind(_k, "GlobalUnlock", W.BOOL, W.HGLOBAL)
    _Size = _bind(_k, "GlobalSize", C.c_size_t, W.HGLOBAL)
    _WINDOWS = True
except (ImportError, OSError, AttributeError):  # pragma: no cover - non-Windows
    _WINDOWS = False


def _required(value):
    if not value:
        raise OSError(C.get_last_error()) if _WINDOWS else RuntimeError("clipboard unavailable")
    return value


def Sequence() -> int:
    """Current clipboard sequence number, or 0 when not on Windows."""
    return int(_Sequence()) if _WINDOWS else 0


def available() -> bool:
    return _WINDOWS


def publish(data: bytes, expected_sequence: int, format_name: str = FORMAT_NAME) -> dict:
    """Publish one payload; verify the whole readback before returning."""
    if not _WINDOWS:
        raise RuntimeError("Windows clipboard is required (only 127.0.0.1 sessions supported)")
    if format_name not in ALLOWED_FORMATS:
        raise ValueError("unsupported clipboard format: %s (only %s is allowed)"
                         % (format_name, FORMAT_NAME))
    if not isinstance(data, (bytes, bytearray)) or not 0 < len(data) <= MAX_SIZE:
        raise ValueError("invalid clipboard payload size")
    data = bytes(data)

    window = _required(_Create(0, "STATIC", "Haiwell svgdata copy", 0,
                               0, 0, 0, 0, W.HWND(-3), None, None, None))
    memory = None
    opened = transferred = False
    try:
        fmt = _required(_Register(format_name))
        memory = _required(_Alloc(0x42, len(data)))
        pointer = _required(_Lock(memory))
        try:
            C.memmove(pointer, data, len(data))
        finally:
            _Unlock(memory)
        for _ in range(10):
            if _Open(window):
                opened = True
                break
            time.sleep(0.05)
        if not opened:
            raise RuntimeError("剪贴板正被其他程序占用，请重试。")
        if _Sequence() != expected_sequence:
            raise RuntimeError("生成期间剪贴板已改变，请再点击复制。")
        _required(_Empty())
        _required(_Set(fmt, memory))
        transferred = True
        handle = _required(_Get(fmt))
        size = _Size(handle)
        if not len(data) <= size <= MAX_SIZE:
            raise RuntimeError("clipboard allocation size mismatch")
        pointer = _required(_Lock(handle))
        try:
            readback = C.string_at(pointer, size)
        finally:
            _Unlock(handle)
        if readback[:len(data)] != data or any(readback[len(data):]):
            raise RuntimeError("clipboard readback mismatch")
        return {
            "format": format_name,
            "registered_by_name": True,
            "bytes": len(data),
            "allocated_bytes": size,
            "sha256": hashlib.sha256(data).hexdigest(),
            "exact_readback": True,
            "sequence_before": expected_sequence,
            "sequence_after": int(_Sequence()),
            "native_paste": "not_checked",
            "native_acceptance": "unverified",
        }
    finally:
        if opened:
            _Close()
        if memory and not transferred:
            _Free(memory)
        _Destroy(window)
