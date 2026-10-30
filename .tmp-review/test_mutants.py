"""Review-only mutation driver (lane E9-E8). Runs inside the linux_gate container on /work.

Each mutant replaces one exact snippet (which must occur exactly once) in a scratch copy of the
module inside the container snapshot, runs the lane's tests in a subprocess, and restores the
original bytes, checked by sha256. The worktree itself is never written.
"""

import hashlib
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
US = "src/trader/adapters/binance/user_stream.py"
RR = "src/trader/adapters/binance/recon_reads.py"
SV = "src/trader/adapters/base/sbox_verbs.py"
TESTS = (
    "tests/unit/adapters/binance/test_user_stream.py",
    "tests/unit/adapters/binance/test_recon_reads.py",
)

MUTANTS: tuple[tuple[str, str, str, str], ...] = (
    ("U1 buffer off (events flow before release)", US,
     "        if self._held:\n            self._buffer.append(event)",
     "        if False:\n            self._buffer.append(event)"),
    ("U2 release of an older epoch accepted", US,
     "if type(epoch) is not int or epoch != self._epoch:",
     "if type(epoch) is not int or epoch > self._epoch:"),
    ("U3 relay GAP without a new epoch (M5-54)", US,
     "        self._new_epoch()\n        return lost, self._state(",
     "        return lost, self._state("),
    ("U4 silence judged on data frames only", US,
     "                self._last_in = loop.time()\n                if queue.qsize()",
     "                if got.kind is StreamItemKind.FRAME:\n"
     "                    self._last_in = loop.time()\n                if queue.qsize()"),
    ("U5 no dedupe", US,
     "        if digest in self._seen_set:\n            return True",
     "        if False:\n            return True"),
    ("U6 unusable frame tolerated (no gap)", US,
     '        self._counts["refused"] += 1\n        return False, None',
     '        self._counts["refused"] += 1\n        return True, None'),
    ("U7 other-segment frame delivered", US,
     "        if segment is not scope.segment:\n            return Decoded(DecodedKind.OTHER_SEGMENT)\n"
     "        return Decoded(DecodedKind.EVENT, build(decoder, frame))",
     "        return Decoded(DecodedKind.EVENT, build(decoder, frame))"),
    ("U8 asset listed on both segments attributed", US,
     "for asset, found in seen.items() if len(found) == 1}",
     "for asset, found in seen.items() if len(found) >= 1}"),
    ("U9 new epoch keeps the stale buffer", US,
     "        self._epoch += 1\n        self._held = True\n        self._buffer.clear()",
     "        self._epoch += 1\n        self._held = True"),
    ("U10 held-buffer overflow is not a gap", US,
     "if not usable or (event is not None and self._held and len(self._buffer) >= BUFFER_CAP):",
     "if not usable:"),
    ("S1 gate.read answer request_id not checked", SV,
     "if result is None or result.request_id != request_id:",
     "if result is None:"),
    ("S2 GAP of another venue accepted", SV,
     'elif keys == {"gap", "seq"} and payload["gap"] == name and _seq(payload["seq"]):',
     'elif keys == {"gap", "seq"} and _seq(payload["seq"]):'),
    ("S3 non-canonical answer frame accepted", SV,
     "            and canonical_bytes(outer) == body\n",
     ""),
    ("R1 full allOrders page counted complete", RR,
     "        if rows is not None and len(rows) >= limit:\n            return _partial(), None",
     "        if rows is not None and len(rows) > limit:\n            return _partial(), None"),
    ("R2 seven-day window boundary admitted", RR,
     "if span_ms is not None and end - since_ms >= span_ms:",
     "if span_ms is not None and end - since_ms > span_ms:"),
    ("R3 repeated identifiers merged", RR,
     "if rows is not None and len({getattr(row, field) for row in rows}) != len(rows):",
     "if False:"),
    ("R4 hedge-mode position row accepted", RR,
     '        if side not in (None, "BOTH"):\n            raise ParseFailure(f"{where}.positionSide", "not_one_way")',
     '        if False:\n            raise ParseFailure(f"{where}.positionSide", "not_one_way")'),
    ("R5 COIN-M positionRisk sends symbol", RR,
     "params = {} if self._profile.coin else self._symbol_params(key)",
     "params = self._symbol_params(key)"),
    ("R6 fill join lookups unbounded", RR,
     "            if len(missing) > JOIN_LOOKUPS_MAX:\n                return VenueResult(_partial(), None)",
     "            if False:\n                return VenueResult(_partial(), None)"),
    ("R7 full forceOrders page counted complete", RR,
     '            if len(rows) >= _FORCE_LIMIT:\n                raise ParseFailure("forceOrders", "partial_page")',
     '            if False:\n                raise ParseFailure("forceOrders", "partial_page")'),
)


def _run(tmp: Path) -> tuple[int, str]:
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider",
         f"--basetemp={tmp}", *TESTS],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=600, check=False,
    )  # fmt: skip
    last = [line for line in done.stdout.splitlines() if line.strip()]
    return done.returncode, (last[-1] if last else "")


def _purge(path: Path) -> None:
    cache = path.parent / "__pycache__"
    if cache.is_dir():
        for item in cache.iterdir():
            item.unlink()


def test_mutants(tmp_path: Path) -> None:
    code, tail = _run(tmp_path / "base")
    print(f"\nBASELINE exit={code} {tail}")
    assert code == 0
    killed = survived = 0
    for index, (name, rel, old, new) in enumerate(MUTANTS):
        path = ROOT / rel
        original = path.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        text = original.decode("utf-8")
        assert text.count(old) == 1, f"{name}: snippet occurs {text.count(old)} times"
        path.write_bytes(text.replace(old, new).encode("utf-8"))
        _purge(path)
        try:
            code, tail = _run(tmp_path / f"m{index}")
        finally:
            path.write_bytes(original)
            _purge(path)
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
        verdict = "KILLED" if code != 0 else "SURVIVED"
        killed += code != 0
        survived += code == 0
        print(f"MUTANT {verdict} {name} :: exit={code} {tail}")
    print(f"MUTATION SUMMARY killed={killed} survived={survived} total={len(MUTANTS)}")
