"""pytest plugin (scratch, outside the project): print which interpreter and which SQLite DLL ran the tests."""

import ctypes
import sqlite3
import sys
from ctypes import wintypes


def _module_path(name: str) -> str | None:
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetModuleHandleW.restype = wintypes.HMODULE
    k32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    k32.GetModuleFileNameW.argtypes = [wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD]
    handle = k32.GetModuleHandleW(name)
    if not handle:
        return None
    buf = ctypes.create_unicode_buffer(1024)
    k32.GetModuleFileNameW(handle, buf, 1024)
    return buf.value


def pytest_report_header(config):  # type: ignore[no-untyped-def]
    return [
        f"AR-VP-02 header: executable={sys.executable}",
        f"AR-VP-02 header: base_prefix={sys.base_prefix}",
        f"AR-VP-02 header: sqlite_version={sqlite3.sqlite_version}",
        f"AR-VP-02 header: sqlite3.dll loaded from {_module_path('sqlite3.dll')}",
    ]
