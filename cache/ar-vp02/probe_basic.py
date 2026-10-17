import ctypes, sys, json
from ctypes import wintypes

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.GetModuleHandleW.restype = wintypes.HMODULE
k32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
k32.GetModuleFileNameW.argtypes = [wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD]


def module_path(name: str) -> str | None:
    h = k32.GetModuleHandleW(name)
    if not h:
        return None
    buf = ctypes.create_unicode_buffer(1024)
    k32.GetModuleFileNameW(h, buf, 1024)
    return buf.value


before = module_path("sqlite3.dll")
import sqlite3  # noqa: E402
import _sqlite3  # noqa: E402

print(json.dumps({
    "executable": sys.executable, "prefix": sys.prefix, "base_prefix": sys.base_prefix,
    "version": sys.version, "path": sys.path, "flags_isolated": sys.flags.isolated,
    "sqlite3_dll_loaded_before_import": before,
    "sqlite3_dll_loaded_after_import": module_path("sqlite3.dll"),
    "_sqlite3_file": _sqlite3.__file__, "sqlite3_pyd_loaded": module_path("_sqlite3.pyd"),
    "sqlite_version": sqlite3.sqlite_version, "sqlite_version_info": sqlite3.sqlite_version_info,
    "python_module_version": sqlite3.version if hasattr(sqlite3, "version") else None,
    "threadsafety": sqlite3.threadsafety,
}, indent=1))
c = sqlite3.connect(":memory:")
print("sqlite_source_id:", c.execute("select sqlite_source_id()").fetchone()[0])
print("compile options:", len(opts := [r[0] for r in c.execute("pragma compile_options")]))
print(opts)
