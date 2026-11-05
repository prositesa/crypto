"""Shared bootstrap of the H4 defect reproducers (never collected by pytest: .cache/ is ignored).

Usage: python -I <reproducer>.py <checkout root that holds tests/hardening/h4>
The root defaults to the current directory. On Linux nothing is stubbed. On a Windows
development host only, the POSIX-only stdlib modules the store package imports at module level
are stubbed so the in-memory SimExchange rig can be imported (no store is ever opened).
Each reproducer exits 1 while the defect is present and 0 once it is fixed.
"""

import os
import sys
import types


def boot() -> None:
    root = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
    sys.path[:0] = [os.path.join(root, "src"), root]
    if sys.platform != "win32":
        return
    for name in ("fcntl", "termios", "pwd", "grp", "resource"):
        try:
            __import__(name)
        except ImportError:
            module = types.ModuleType(name)
            module.__getattr__ = lambda attr: 1  # type: ignore[method-assign]
            sys.modules[name] = module
    for flag in ("O_NOFOLLOW", "O_CLOEXEC", "O_DIRECTORY", "O_NONBLOCK"):
        if not hasattr(os, flag):
            setattr(os, flag, 0)


def verdict(defect: str, present: bool, observed: str, expected: str) -> None:
    print(f"{defect}: {'PRESENT' if present else 'fixed'}")
    print(f"  observed: {observed}")
    print(f"  expected: {expected}")
    raise SystemExit(1 if present else 0)
