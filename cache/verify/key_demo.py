"""Throwaway: the key commands on the REAL Windows Credential Manager under a random namespace
(never the user's trader-desktop namespace), with a scripted console. Cleans up in a finally."""
import io
import secrets
import tempfile
from pathlib import Path

import pywintypes
import win32cred

from tests.unit.vault.support import FakeConsole
from trader.admin.vault.commands import CommandContext, run_command
from trader.admin.vault.windows import WindowsVault
from trader_domain.clock import SystemClock

ns = f"trader-test-{secrets.token_hex(8)}"
out, err = io.StringIO(), io.StringIO()
console = FakeConsole(hidden=[], visible=["demo_key"])
with tempfile.TemporaryDirectory() as tmp:
    vault = WindowsVault(ns, overflow_dir=Path(tmp))
    ctx = CommandContext.create(vault, SystemClock(), console, out, err)
    try:
        for argv in (["key", "generate", "demo_key"], ["key", "list"], ["key", "verify", "demo_key"]):
            out.seek(0); out.truncate(); err.seek(0); err.truncate()
            code = run_command(ctx, argv)
            print(f"$ key {' '.join(argv[1:])}   [exit {code}]")
            print(out.getvalue() + err.getvalue())
        # what the Credential Manager now holds (names only, never a blob)
        items = win32cred.CredEnumerate(f"{ns}/*", 0)
        print("Credential Manager entries in the random namespace:", sorted(i["TargetName"].split("/", 1)[1] for i in items))
        out.seek(0); out.truncate(); err.seek(0); err.truncate()
        code = run_command(ctx, ["key", "delete", "demo_key"])
        print(f"$ key delete demo_key   [exit {code}]")
        print(out.getvalue() + err.getvalue())
    finally:
        try:
            for item in win32cred.CredEnumerate(f"{ns}/*", 0):
                win32cred.CredDelete(item["TargetName"], win32cred.CRED_TYPE_GENERIC, 0)
        except pywintypes.error:
            pass
        try:
            left = win32cred.CredEnumerate(f"{ns}/*", 0)
        except pywintypes.error:
            left = []
        print("left behind after cleanup:", len(left))
