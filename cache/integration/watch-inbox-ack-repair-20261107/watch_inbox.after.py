"""Codex/Root HANDOFF inbox: immutable pending read, then exact acknowledgement.

--once: print pending lines (0), nothing new (1), Git/state error (2).
--loop [S]: retry every S seconds (default90), exiting when pending lines exist.
--ack: mark ONLY the pending read snapshot; never fetch or acknowledge later lines.
Read the complete inbox/inbox_new.txt and answer before --ack; restart after wake-up.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import time

REPO = "C:/Users/NSDAA/CRYPTO"
STATE = Path(REPO) / "_wf" / "codex-01a187fc" / "inbox"
PATTERN = re.compile(r"TO CODEX|TO ROOT|FOR ROOT|FOR CODEX|RELEASED TO (CODEX|ROOT)|ANSWER [^:]* TO ROOT|MERGE ACK", re.I)
OWN = re.compile(r"^- \*\*ROOT|^- \*\*P[0-9]+ .*\(Root|^\| [^|]*\| Root ?01a187fc")


class InboxError(RuntimeError):
    pass


def h(line: str) -> str:
    return hashlib.sha256(line.encode("utf-8")).hexdigest()[:20]


def _git(*arguments: str) -> str:
    try:
        result = subprocess.run(["git", "-C", REPO, *arguments], capture_output=True,
                                text=True, encoding="utf-8", timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise InboxError("inbox Git operation failed; no acknowledgement made") from exc
    if result.returncode:
        # Remote URLs and arbitrary command stderr may contain secrets.
        raise InboxError(f"inbox git {arguments[0]} failed (exit {result.returncode}); no acknowledgement made")
    return result.stdout


def lines() -> list[str]:
    _git("fetch", "-q", "origin", "main")
    text = _git("show", "origin/main:docs/HANDOFF.md")
    if not text.strip():
        raise InboxError("inbox HANDOFF is empty; no acknowledgement made")
    return [line for line in text.splitlines() if PATTERN.search(line) and not OWN.search(line)]


@contextmanager
def _state_lock():
    """One short OS-owned state transaction; no Git/network under this lock."""
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / "state.lock").open("a+b") as lock:
        lock.seek(0, os.SEEK_END)
        if lock.tell() == 0:
            lock.write(b"\0")
            lock.flush()
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def _write(path: Path, text: str) -> None:
    temporary = path.with_name(path.name + f".tmp-{os.getpid()}")
    temporary.write_text(text, encoding="utf-8", newline="\n")
    temporary.replace(path)


def _seen() -> set[str]:
    path = STATE / "seen.txt"
    return set(path.read_text(encoding="utf-8").split()) if path.exists() else set()


def _pending() -> list[str]:
    path = STATE / "inbox_new.txt"
    if not path.exists():
        return []
    pending = path.read_text(encoding="utf-8").splitlines()
    if any(not PATTERN.search(line) or OWN.search(line) for line in pending):
        raise InboxError("invalid pending inbox snapshot; no acknowledgement made")
    return pending


def poll() -> list[str]:
    current = lines()
    with _state_lock():
        seen, pending = _seen(), _pending()
        unread = [line for line in pending if h(line) not in seen]
        if unread:
            return unread  # A second poll never replaces the read awaiting its ACK.
        path = STATE / "inbox_new.txt"
        if path.exists():
            path.unlink()  # Legacy already-ACKed view, serialized with ACK/read.
        new = [line for line in current if h(line) not in seen]
        if new:
            _write(path, "\n".join(new) + "\n")
        return new


def acknowledge() -> int:
    with _state_lock():
        pending = _pending()
        if not pending:
            print("nothing pending to acknowledge; no Git snapshot fetched")
            return 0
        seen = _seen()
        acknowledged = {h(line) for line in pending}
        _write(STATE / "seen.txt", "\n".join(sorted(seen | acknowledged)) + "\n")
        (STATE / "inbox_new.txt").unlink()
    print(f"acknowledged exact pending snapshot ({len(acknowledged - seen)} unread line(s)); later messages stay unread")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--once", action="store_true")
    mode.add_argument("--ack", action="store_true")
    mode.add_argument("--loop", nargs="?", const=90, type=int)
    args = parser.parse_args(argv)
    if args.loop is not None and args.loop < 1:
        parser.error("--loop interval must be positive")
    try:
        if args.ack:
            return acknowledge()
        while True:
            try:
                new = poll()
            except (InboxError, OSError, UnicodeError) as exc:
                print(str(exc), file=sys.stderr, flush=True)
                if args.loop is None:
                    return 2
            else:
                if new:
                    print(f"{len(new)} new or pending line(s) addressed to Codex/Root:")
                    for line in new:
                        print("-", line[:700])
                    print(f"READ FULL immutable pending snapshot: {STATE / 'inbox_new.txt'}")
                    return 0
                if args.loop is None:
                    print("nothing new")
                    return 1
            time.sleep(args.loop)
    except (InboxError, OSError, UnicodeError) as exc:
        print(str(exc), file=sys.stderr, flush=True)
        return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
