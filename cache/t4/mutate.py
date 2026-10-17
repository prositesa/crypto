"""Scratch: hand-written mutation sweep for src/trader_domain/order_book.py (task T4, rule G9).

The mutated module lives in a COPY of the trader_domain package under .cache/t4/mut/src, which is put
first on PYTHONPATH of a pytest subprocess, so the real source file is never touched.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
SRC = ROOT / "src" / "trader_domain"
MUT_SRC = ROOT / ".cache" / "t4" / "mut" / "src"
MUT_PKG = MUT_SRC / "trader_domain"
PY = ROOT / ".venv" / "Scripts" / "python.exe"
FILES = sys.argv[1:] or [
    "tests/unit/domain/test_order_book.py",
    "tests/unit/domain/test_order_book_sync_replay.py",
    "tests/unit/domain/test_order_book_properties.py",
]

MUTATIONS = [
    (
        "M01",
        "U <= L -> U < L in the joining test",
        [
            (
                "return delta.first_id <= snapshot_id <= delta.last_id or delta.prev_id == snapshot_id",
                "return delta.first_id < snapshot_id <= delta.last_id or delta.prev_id == snapshot_id",
            )
        ],
    ),
    (
        "M02",
        "drop the pu == L branch",
        [
            (
                "return delta.first_id <= snapshot_id <= delta.last_id or delta.prev_id == snapshot_id",
                "return delta.first_id <= snapshot_id <= delta.last_id",
            )
        ],
    ),
    (
        "M03",
        "require U == previous u + 1 instead of pu == previous u",
        [("if delta.prev_id != last_update_id:", "if delta.first_id != last_update_id + 1:")],
    ),
    ("M04", "accept a pu mismatch", [("if delta.prev_id != last_update_id:", "if False:")]),
    (
        "M05",
        "quantity 0 inserted instead of removed",
        [("        if quantity == _ZERO:\n", "        if False:\n")],
    ),
    (
        "M06",
        "removal of an unknown level raises",
        [("self.unknown_removals += 1", "raise KeyError(price)")],
    ),
    (
        "M07",
        "IGNORED_OLD '<=' -> '<'",
        [("if delta.last_id <= last_update_id:", "if delta.last_id < last_update_id:")],
    ),
    (
        "M08",
        "skip the crossed check",
        [("if self._bids.best() >= self._asks.best():", "if False:")],
    ),
    (
        "M09",
        "skip dropping events with u < L",
        [
            (
                "remaining = [delta for delta in self._buffer if delta.last_id >= snapshot_id]",
                "remaining = list(self._buffer)",
            )
        ],
    ),
    (
        "M10",
        "clear the buffer when the snapshot arrives",
        [
            (
                "        remaining = [delta for delta in self._buffer if delta.last_id >= snapshot_id]\n",
                "        self._buffer.clear()\n        remaining: list[DepthDelta] = []\n",
            )
        ],
    ),
    (
        "M11",
        "apply updates beyond the frontier",
        [
            (
                "if frontier is not None and (price < frontier if self._is_bid else price > frontier):",
                "if False:",
            )
        ],
    ),
    (
        "M12",
        "depth_within: complete=True always",
        [
            (
                "    reaches_frontier = frontier is not None and (edge < frontier if is_bid else edge > frontier)",
                "    reaches_frontier = False",
            )
        ],
    ),
    (
        "M13",
        "BookView: complete_* True always",
        [
            ("complete_bid=bid_frontier is None,", "complete_bid=True,"),
            ("complete_ask=ask_frontier is None,", "complete_ask=True,"),
        ],
    ),
    (
        "M14",
        "skip the THIN check",
        [
            (
                "if len(self._bids.prices) < self._min_levels or len(self._asks.prices) < self._min_levels:",
                "if False:",
            )
        ],
    ),
    (
        "M15",
        "SEEDED: u < L -> u <= L (the event ending at L is ignored)",
        [("if delta.last_id < snapshot_id:", "if delta.last_id <= snapshot_id:")],
    ),
    (
        "M16",
        "STALE_SNAPSHOT no longer buffers",
        [
            (
                "{BookState.EMPTY, BookState.BUFFERING, BookState.STALE_SNAPSHOT}",
                "{BookState.EMPTY, BookState.BUFFERING}",
            )
        ],
    ),
    (
        "M17",
        "frontier: len < limit -> len <= limit",
        [
            (
                "if requested_limit is not None and len(levels) < requested_limit:",
                "if requested_limit is not None and len(levels) <= requested_limit:",
            )
        ],
    ),
    (
        "M18",
        "view cache survives a new version",
        [("if self._view_version != self._version:", "if False:")],
    ),
    (
        "M19",
        "view cache ignores the number of levels",
        [("cached = self._views.get(levels)", "cached = self._views.get(None)")],
    ),
    (
        "M20",
        "version not bumped by an applied event",
        [
            (
                "        self._last_update_id = delta.last_id\n        self._version += 1\n",
                "        self._last_update_id = delta.last_id\n",
            )
        ],
    ),
    (
        "M21",
        "foreign symbol accepted",
        [("if delta.symbol != self._symbol:", "if False:")],
    ),
    (
        "M22",
        "depth_within: band edge exclusive",
        [
            (
                "beyond_edge = price < edge if is_bid else price > edge",
                "beyond_edge = price <= edge if is_bid else price >= edge",
            )
        ],
    ),
    (
        "M23",
        "depth_within: frontier boundary exclusive",
        [
            (
                "(edge < frontier if is_bid else edge > frontier)",
                "(edge <= frontier if is_bid else edge >= frontier)",
            )
        ],
    ),
    (
        "M24",
        "walk_book: the last level is taken whole",
        [("filled_quantity += remaining / price", "filled_quantity += quantity")],
    ),
    (
        "M25",
        "buffer overflow boundary off by one",
        [
            (
                "if len(self._buffer) >= self._max_buffer_events:",
                "if len(self._buffer) > self._max_buffer_events:",
            )
        ],
    ),
    (
        "M26",
        "SEEDED accepts any event after the snapshot (no join check)",
        [("if not _covers(delta, snapshot_id):", "if False:")],
    ),
    (
        "M27",
        "a snapshot older than the buffer is not detected",
        [("if remaining and not _covers(remaining[0], snapshot_id):", "if False:")],
    ),
    (
        "M28",
        "buffered replay does not check the chain",
        [
            (
                "outcome = self._apply_chained(self._buffer.popleft())",
                "outcome = self._commit(self._buffer.popleft())",
            )
        ],
    ),
    (
        "M29",
        "frontier compared on the wrong side",
        [
            (
                "(price < frontier if self._is_bid else price > frontier)",
                "(price > frontier if self._is_bid else price < frontier)",
            )
        ],
    ),
    (
        "M30",
        "top() offered in any state",
        [
            (
                "if self._state not in _USABLE_STATES or not self._bids.prices or not self._asks.prices:",
                "if not self._bids.prices or not self._asks.prices:",
            )
        ],
    ),
    (
        "M31",
        "view() offered in any state",
        [
            (
                "            self._state not in _USABLE_STATES\n            or last_update_id is None\n",
                "            last_update_id is None\n",
            )
        ],
    ),
    (
        "M32",
        "a truncated view claims the side's frontier",
        [("        return listed[-1][0]\n    return side.frontier", "        return side.frontier\n    return side.frontier")],
    ),
    (
        "M33",
        "pu == L only accepted when U == L + 1",
        [
            (
                "or delta.prev_id == snapshot_id",
                "or (delta.prev_id == snapshot_id and delta.first_id == snapshot_id + 1)",
            )
        ],
    ),
    (
        "M34",
        "an event beyond the frontier is counted as an unknown removal only (removal shortcut)",
        [
            (
                "            self.levels_beyond_frontier += 1\n            return\n",
                "            return\n",
            )
        ],
    ),
    (
        "M35",
        "reset keeps the buffer",
        [("        self._buffer.clear()\n        self._clear_book()\n        self._state = BookState.EMPTY", "        self._clear_book()\n        self._state = BookState.EMPTY")],
    ),
]


def run(files: list[str]) -> tuple[int, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(MUT_SRC)
    env["PYTHONUTF8"] = "1"
    proc = subprocess.run(  # noqa: S603
        [str(PY), "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", "--tb=no", "-rf", *files],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=600,
        check=False,
    )
    return proc.returncode, proc.stdout + proc.stderr


def main() -> None:
    if MUT_SRC.exists():
        shutil.rmtree(MUT_SRC)
    MUT_SRC.mkdir(parents=True)
    shutil.copytree(SRC, MUT_PKG, ignore=shutil.ignore_patterns("__pycache__"))
    original = (SRC / "order_book.py").read_text(encoding="utf-8")
    # canary: the subprocess must import the copy
    code, out = run(files := FILES)
    print("baseline (unmutated copy):", "PASS" if code == 0 else "FAIL", out.strip().splitlines()[-1])
    if code != 0:
        print(out)
        return
    survivors = []
    try:
        for ident, description, edits in MUTATIONS:
            mutated = original
            for old, new in edits:
                if mutated.count(old) != 1:
                    print(f"{ident}: PATTERN COUNT {mutated.count(old)} for {old[:70]!r}")
                    break
                mutated = mutated.replace(old, new)
            else:
                (MUT_PKG / "order_book.py").write_text(mutated, encoding="utf-8", newline="\n")
                code, out = run(files)
                failed = re.findall(r"^FAILED (\S+)", out, flags=re.MULTILINE)
                if code == 0:
                    survivors.append(ident)
                    print(f"{ident} SURVIVED: {description}")
                else:
                    first = failed[0] if failed else "(no FAILED line: " + out.strip().splitlines()[-1] + ")"
                    print(f"{ident} killed by {first}: {description}")
    finally:
        (MUT_PKG / "order_book.py").write_text(original, encoding="utf-8", newline="\n")
    print("survivors:", survivors)


if __name__ == "__main__":
    main()
