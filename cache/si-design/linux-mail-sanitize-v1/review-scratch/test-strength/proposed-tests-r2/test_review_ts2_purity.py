"""Reviewer's round-2 proposed purity test (SB-SI7-CACHE: "No SMTP, queue, network, clock or router").

The frozen boundary test allows smtplib, socket, ssl, subprocess and time for the safe-box package
as a whole, so nothing pinned the purity of these three modules (mutant P01/P02).
"""

import ast
from pathlib import Path

import pytest

import trader_safebox

ROOT = Path(trader_safebox.__file__).resolve().parent
PURE = ("mail/sanitize.py", "mail/templates.py", "approve/fingerprints.py")
FORBIDDEN = frozenset(
    {
        "asyncio", "email", "ftplib", "http", "imaplib", "multiprocessing", "os", "poplib",
        "queue", "select", "selectors", "shutil", "signal", "smtplib", "socket", "socketserver",
        "sqlite3", "ssl", "subprocess", "threading", "time", "urllib",
    }
)  # fmt: skip
CLOCK_CALLS = frozenset({"now", "utcnow", "today", "time", "monotonic", "perf_counter"})


@pytest.mark.parametrize("relative", PURE)
def test_the_mail_and_approval_primitives_stay_pure(relative: str) -> None:
    tree = ast.parse((ROOT / relative).read_text(encoding="utf-8"))
    imported: set[str] = set()
    calls: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            imported.add(node.module.split(".")[0])
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            calls.add(node.func.attr)
    assert imported & FORBIDDEN == set()
    assert calls & CLOCK_CALLS == set()
