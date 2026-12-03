#!/usr/local/bin/python3 -I
# Standalone IMAGE source; Docker COPY supplies executable mode for the healthcheck command.
# EXE001 fires only on Linux checkouts (governed snapshots are 0644); Windows skips EXE rules,
# so RUF100 is exempted too rather than calling that exemption unused there.
# ruff: noqa: EXE001, RUF100
"""trader-sbox-health: the SafeBox container health word, never a readiness authority.

Owner document: .cache/si-design/PLAN.md 4.1 (trader-sbox healthcheck-cmd): the script (root,
image code) opens no socket, reads /run/sbox-local/status.json, prints exactly one word (READY,
KEY_MISSING, UNRESTORED, HALT or LIVE_OFF) and exits 0 for each of them; it exits 1 only when
the file is missing or older than 30 s. Root ACK c49baf55 "health": a malformed, symlinked or
oversized file counts as missing, with no data or arbitrary path read; a future at_ns is not
older than 30 s under that literal contract and is no readiness proof.

The only producer is trader_safebox.sbx._write_status, which atomically replaces the file
with the fixed form ``{"at_ns":<int>,"word":"<W>"}\\n``. This tool only relays that word. It
never decides or claims READY itself (live UNRESTORED is not READY), reads no key and echoes
nothing on refusal. Standalone stdlib only: no product import, so it runs from the image
python with ``-I`` exactly like the other IMAGE tools.
"""

from __future__ import annotations

import os
import re
import stat
import sys
import time
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Sequence

STATUS_PATH: Final = "/run/sbox-local/status.json"
WORDS: Final = ("READY", "KEY_MISSING", "UNRESTORED", "HALT", "LIVE_OFF")
MAX_AGE_NS: Final = 30 * 1_000_000_000
MAX_STATUS_BYTES: Final = 64
"""The longest writer form is 51 bytes (19-digit at_ns, KEY_MISSING)."""
EXIT_HEALTHY: Final = 0
EXIT_UNHEALTHY: Final = 1
_STATUS: Final = re.compile(
    rb'\{"at_ns":(0|[1-9][0-9]{0,18}),"word":"('
    + b"|".join(word.encode("ascii") for word in WORDS)
    + rb')"\}\n'
)


def judge(raw: bytes, now_ns: int) -> str | None:
    """The closed word of exact writer bytes not older than 30 s, else None (missing)."""
    if len(raw) > MAX_STATUS_BYTES:
        return None
    match = _STATUS.fullmatch(raw)
    if match is None:
        return None
    if now_ns - int(match.group(1)) > MAX_AGE_NS:
        return None
    return match.group(2).decode("ascii")


def _bounded_read(descriptor: int) -> bytes:
    chunks: list[bytes] = []
    remaining = MAX_STATUS_BYTES + 1
    while remaining > 0:
        chunk = os.read(descriptor, remaining)
        if not chunk:
            break
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def probe(path: str, now_ns: int) -> str | None:
    """Read one regular single-link status file without following or blocking, then judge it."""
    # O_NONBLOCK and O_NOCTTY keep a planted FIFO or terminal from holding or adopting the probe.
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK | os.O_NOCTTY
    try:
        descriptor = os.open(path, flags)
    except OSError:
        return None
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            return None
        raw = _bounded_read(descriptor)
    except OSError:
        return None
    finally:
        os.close(descriptor)
    return judge(raw, now_ns)


def main(argv: Sequence[str]) -> int:
    """Closed CLI without arguments: print the fresh closed word, or exit 1 silently."""
    if argv:
        return EXIT_UNHEALTHY
    try:
        now_ns = time.time_ns()  # noqa: TID251 -- Standalone IMAGE cannot import product Clock.
        word = probe(STATUS_PATH, now_ns)
        if word is None:
            return EXIT_UNHEALTHY
        sys.stdout.write(word + "\n")
        sys.stdout.flush()
    except Exception:  # noqa: BLE001 -- Never echo native errors; any failure is unhealthy.
        return EXIT_UNHEALTHY
    return EXIT_HEALTHY


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
