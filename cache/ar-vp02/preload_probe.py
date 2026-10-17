"""Secondary, in-process measurement (nothing on disk is changed): can a fixed sqlite3.dll be loaded
BEFORE `import sqlite3` so that the stock _sqlite3.pyd binds to it by module name?

argv[1] = "before" (preload then import) or "after" (import then preload).
"""

import ctypes
import sys
from ctypes import wintypes

NEW_DLL = r"C:\Users\NSDAA\CRYPTO\.cache\sqlite-dll\extracted\sqlite3.dll"

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.GetModuleHandleW.restype = wintypes.HMODULE
k32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
k32.GetModuleFileNameW.argtypes = [wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD]


def loaded_path(name: str) -> str | None:
    handle = k32.GetModuleHandleW(name)
    if not handle:
        return None
    buf = ctypes.create_unicode_buffer(1024)
    k32.GetModuleFileNameW(handle, buf, 1024)
    return buf.value


order = sys.argv[1]
if order == "before":
    ctypes.WinDLL(NEW_DLL)
    import sqlite3
else:
    import sqlite3

    ctypes.WinDLL(NEW_DLL)

lib = ctypes.WinDLL(NEW_DLL)
lib.sqlite3_libversion.restype = ctypes.c_char_p
print(
    {
        "order": order,
        "interpreter": sys.executable,
        "sqlite3_sqlite_version": sqlite3.sqlite_version,
        "dll_bound_by_pyd": loaded_path("sqlite3.dll"),
        "explicit_preload_version": lib.sqlite3_libversion().decode(),
    }
)
