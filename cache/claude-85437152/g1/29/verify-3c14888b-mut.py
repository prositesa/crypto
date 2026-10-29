"""Independent re-run of the PR #29 review mutants against 3c14888b9 on a scratch copy.

Scratch tree: <worktree>/.tmp-v29/head (git archive of 3c14888b9: src, tests, pyproject.toml).
Each mutant edits ONLY the scratch copy of outage_model.py, runs the PR's own test file, and
restores the scratch file byte-exact.
"""

import hashlib
import os
import subprocess
import sys
from pathlib import Path

HEAD = Path(r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_3c971b1f-27b-28\.tmp-v29\head")
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
TARGET = HEAD / "src" / "trader_domain" / "outage_model.py"
TEST = "tests/unit/domain/test_outage_model.py"
LOG = Path(sys.argv[1])

# (finding mutant id, description, old, new). Old ids from mutation-150a1a18.log, mapped onto the
# rewritten module; where the original line no longer exists, the nearest equivalent is used.
MUTANTS: list[tuple[str, str, str, str]] = [
    ("M01", "_ms: drop negative guard",
     "if type(value) is not int or value < 0:", "if type(value) is not int:"),
    ("M03", "entry_price: accept zero (old _positive <= to <)",
     "if entry is not None and entry <= 0:", "if entry is not None and entry < 0:"),
    ("M03b", "entry_price: drop the outage_model check entirely",
     "if entry is not None and entry <= 0:", "if False:"),
    ("M05", "OutageWindow: accept zero-length window",
     "if self.end_ms <= self.start_ms:", "if self.end_ms < self.start_ms:"),
    ("M07", "mark_price now checked by VenuePosition: drop the revalidation of the snapshot",
     "position = _revalidated(self.position)", "position = self.position"),
    ("M08", "PositionState: drop protection type check",
     "if type(self.protection) is not ProtectionState:", "if False:"),
    ("M09a", "drop window containment of container_start_ms",
     "if container is not None and not self.window.contains(container):", "if False:"),
    ("M09b", "drop the process-start lower bound of protected_ms/recovered_ms",
     "if moment is not None and moment < self.window.end_ms:", "if False:"),
    ("M10", "protected/recovered bound: < end_ms relaxed to < start_ms (old container bound)",
     "if moment is not None and moment < self.window.end_ms:",
     "if moment is not None and moment < self.window.start_ms:"),
    ("M17", "after evidence: continue -> return",
     "            if moment is None:\n                continue",
     "            if moment is None:\n                return"),
    ("M18", "all_protected: always True for a known set",
     "return all(row.protection is ProtectionState.VERIFIED for row in self.positions_after)",
     "return True"),
    ("M19", "all_protected: only MISSING blocks",
     "row.protection is ProtectionState.VERIFIED for row in self.positions_after)",
     "row.protection is not ProtectionState.MISSING for row in self.positions_after)"),
    ("M19b", "protected_in: only MISSING blocks",
     "            row.protection is ProtectionState.VERIFIED\n            for row",
     "            row.protection is not ProtectionState.MISSING\n            for row"),
    ("X01", "stale after-evidence check dropped",
     "if moment < self.window.end_ms:\n                raise ValueError(\n"
     "                    \"positions_after verified_at_ms",
     "if False:\n                raise ValueError(\n"
     "                    \"positions_after verified_at_ms"),
    ("X02", "stale bound relaxed to window.start_ms (old P4 behaviour)",
     "if moment < self.window.end_ms:\n                raise ValueError(\n"
     "                    \"positions_after verified_at_ms",
     "if moment < self.window.start_ms:\n                raise ValueError(\n"
     "                    \"positions_after verified_at_ms"),
    ("X03", "position duplicate refusal dropped",
     "if row.identity in seen:\n                    raise", "if False:\n                    raise"),
    ("X04", "position identity: key only (no scope)",
     "return (self.position.scope, self.position.key)",
     "return (self.position.key, self.position.key)"),
    ("X05", "event duplicate refusal dropped",
     "if event.identity in seen:", "if False:"),
    ("X06", "events: refuse before window start (old behaviour)",
     "            moment = event.at_exch_ms\n",
     "            moment = event.at_exch_ms\n"
     "            if moment < self.window.start_ms:\n"
     "                raise ValueError(\"gap event must be inside the outage window\")\n"),
    ("X07", "EXTERNAL_CLOSE may be a liquidation fill",
     "OutageEventKind.EXTERNAL_CLOSE: frozenset({Ownership.FOREIGN}),",
     "OutageEventKind.EXTERNAL_CLOSE: frozenset({Ownership.FOREIGN, "
     "Ownership.EXCHANGE_LIQUIDATION}),"),
    ("X08", "ADL may be an OWN fill",
     "OutageEventKind.ADL: frozenset({Ownership.EXCHANGE_ADL}),",
     "OutageEventKind.ADL: frozenset({Ownership.EXCHANGE_ADL, Ownership.OWN}),"),
    ("X09", "protected_in ignores the book",
     "            if row.position.scope.book is book\n", ""),
    ("X10", "event identity drops the trade id",
     "return (\"TRADE\", fact.scope, fact.key, fact.trade_id)",
     "return (\"TRADE\", fact.scope, fact.key)"),
]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def env() -> dict[str, str]:
    e = dict(os.environ)
    e["PYTHONPATH"] = str(HEAD / "src")
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    return e


def run() -> str:
    proc = subprocess.run(
        [PY, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "-p", "no:randomly", TEST],
        cwd=HEAD, env=env(), capture_output=True, text=True, check=False,
    )
    tail = (proc.stdout.strip().splitlines() or [""])[-1]
    return f"rc={proc.returncode} {tail}"


def main() -> None:
    original = TARGET.read_bytes()
    orig_hash = sha(original)
    lines = [f"scratch source sha256 {orig_hash}"]
    probe = subprocess.run(
        [PY, "-c", "import trader_domain.outage_model as m; print(m.__file__)"],
        cwd=HEAD, env=env(), capture_output=True, text=True, check=True,
    ).stdout.strip()
    lines.append(f"import path {probe}")
    assert Path(probe).resolve() == TARGET.resolve(), probe
    lines.append(f"BASELINE {run()}")
    print("\n".join(lines), flush=True)
    text = original.decode("utf-8")
    try:
        for ident, what, old, new in MUTANTS:
            count = text.count(old)
            if count != 1:
                lines.append(f"{ident} SKIP occurrences={count} {what}")
                print(lines[-1], flush=True)
                continue
            TARGET.write_bytes(text.replace(old, new).encode("utf-8"))
            result = run()
            TARGET.write_bytes(original)
            killed = not result.startswith("rc=0")
            lines.append(f"{ident} {'KILLED' if killed else 'SURVIVED'} {what} :: {result}")
            print(lines[-1], flush=True)
    finally:
        TARGET.write_bytes(original)
    assert sha(TARGET.read_bytes()) == orig_hash
    lines.append(f"scratch restored byte-exact sha256 {orig_hash}")
    LOG.parent.mkdir(parents=True, exist_ok=True)
    LOG.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(lines[-1])


if __name__ == "__main__":
    main()
