"""Mutation run for the PR #29 fix (outage_model.py) on a scratch copy outside the worktree."""

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

WT = Path(r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_3c971b1f-27b-17")
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
SRC = WT / "src" / "trader_domain"
SCRATCH = Path(sys.argv[2]) / "src"
TARGET = SCRATCH / "trader_domain" / "outage_model.py"
TEST = "tests/unit/domain/test_outage_model.py"
LOG = Path(sys.argv[1])

M: list[tuple[str, str, str, str]] = [
    ("M01", "_ms: drop negative guard", "if type(value) is not int or value < 0:", "if type(value) is not int:"),
    ("M02", "_ms: accept bool", "if type(value) is not int or value < 0:", "if not isinstance(value, int) or value < 0:"),
    ("M03", "entry_price: accept zero", "if entry is not None and entry <= 0:", "if entry is not None and entry < 0:"),
    ("M04", "position: accept flat row", "if position.signed_quantity == 0:", "if False:"),
    ("M05", "window: accept zero length", "if self.end_ms <= self.start_ms:", "if self.end_ms < self.start_ms:"),
    ("M06", "window: drop precision type check", "if type(self.precision_s) is not int or self.precision_s <= 0:", "if self.precision_s <= 0:"),
    ("M07", "window: accept zero precision", "if type(self.precision_s) is not int or self.precision_s <= 0:", "if type(self.precision_s) is not int or self.precision_s < 0:"),
    ("M08", "position: drop protection type check", "if type(self.protection) is not ProtectionState:", "if False:"),
    ("M09", "record: drop container window containment", "if container is not None and not self.window.contains(container):", "if False:"),
    ("M10", "record: drop protected/recovered >= process start", "if moment is not None and moment < self.window.end_ms:", "if False:"),
    ("M11", "record: process-start bound < to <=", "if moment is not None and moment < self.window.end_ms:", "if moment is not None and moment <= self.window.end_ms:"),
    ("M12", "record: drop nvme_wait_ms validation", '_optional_ms(self.nvme_wait_ms, "nvme_wait_ms")', "pass"),
    ("M13", "record: drop boot_class type check", "if type(self.boot_class) is not BootClass:", "if False:"),
    ("M14", "record: drop window type check", "if type(self.window) is not OutageWindow:", "if False:"),
    ("M15", "events: drop row type check", "if type(event) is not OutageEvent:", "if False:"),
    ("M16", "events: refuse simultaneous events", "if previous is not None and moment < previous:", "if previous is not None and moment <= previous:"),
    ("M17", "events: drop chronological check", "if previous is not None and moment < previous:", "if False:"),
    ("M18", "positions: drop row type check", "if type(row) is not PositionState:", "if False:"),
    ("M19", "after evidence: continue -> return", "            if moment is None:\n                continue", "            if moment is None:\n                return"),
    ("M20", "all_protected: always True", "return all(row.protection is ProtectionState.VERIFIED for row in self.positions_after)", "return True"),
    ("M21", "all_protected: only MISSING blocks", "return all(row.protection is ProtectionState.VERIFIED for row in self.positions_after)", "return all(row.protection is not ProtectionState.MISSING for row in self.positions_after)"),
    ("M22", "event: drop kind type check", "if type(self.kind) is not OutageEventKind:", "if False:"),
    ("M23", "after evidence: drop stale check", "            if moment < self.window.end_ms:\n                raise", "            if False:\n                raise"),
    ("M24", "after evidence: stale < to <=", "            if moment < self.window.end_ms:\n                raise", "            if moment <= self.window.end_ms:\n                raise"),
    ("M25", "after evidence: drop after-recovered check", "if self.recovered_ms is not None and moment > self.recovered_ms:", "if False:"),
    ("M26", "after evidence: > to >= recovered", "if self.recovered_ms is not None and moment > self.recovered_ms:", "if self.recovered_ms is not None and moment >= self.recovered_ms:"),
    ("M27", "record: drop recovered < protected", "if recovered is not None and protected is not None and recovered < protected:", "if False:"),
    ("M28", "window.contains: open start", "return self.start_ms <= moment_ms <= self.end_ms", "return self.start_ms < moment_ms <= self.end_ms"),
    ("M29", "window.contains: open end", "return self.start_ms <= moment_ms <= self.end_ms", "return self.start_ms <= moment_ms < self.end_ms"),
    ("M30", "positions: drop duplicate refusal", "if row.identity in seen:", "if False:"),
    ("M31", "events: drop duplicate refusal", "if event.identity in seen:", "if False:"),
    ("M32", "events: drop upper bound", "if latest is not None and moment > latest:", "if False:"),
    ("M33", "events: upper bound > to >=", "if latest is not None and moment > latest:", "if latest is not None and moment >= latest:"),
    ("M34", "events: no skew tolerance", "self.recovered_ms + CLOCK_SKEW_TOLERANCE_MS", "self.recovered_ms"),
    ("M35", "events: drop tuple check", "if type(self.gap_events) is not tuple:", "if False:"),
    ("M36", "positions: drop tuple check", "if type(positions) is not tuple:", "if False:"),
    ("M37", "position: VERIFIED without evidence", "if verified and self.verified_at_ms is None:", "if False:"),
    ("M38", "position: evidence on non-VERIFIED", "if not verified and self.verified_at_ms is not None:", "if False:"),
    ("M39", "position: drop verified_at_ms validation", '_optional_ms(self.verified_at_ms, "verified_at_ms")', "pass"),
    ("M40", "position: drop snapshot type check", "if type(self.position) is not VenuePosition:", "if False:"),
    ("M41", "position: drop revalidation", "position = _revalidated(self.position)", "position = self.position"),
    ("M42", "event: drop fill revalidation", "            copied = _revalidated(fact)\n        elif", "            copied = fact\n        elif"),
    ("M43", "event: drop income revalidation", "            copied = _revalidated(fact)\n        else:", "            copied = fact\n        else:"),
    ("M44", "event: drop fill ownership check", "if allowed is None or fact.ownership not in allowed:", "if allowed is None:"),
    ("M45", "event: FUNDING may be a fill", "if allowed is None or fact.ownership not in allowed:", "if allowed is not None and fact.ownership not in allowed:"),
    ("M46", "event: drop income kind check", "if self.kind not in _INCOME_KINDS:", "if False:"),
    ("M47", "event: accept any fact type", 'else:\n            raise ValueError("fact must be a VenueFill or a VenueIncome")', "else:\n            copied = fact"),
    ("M48", "table: FILL not FOREIGN", "OutageEventKind.FILL: frozenset({Ownership.OWN, Ownership.FOREIGN}),", "OutageEventKind.FILL: frozenset({Ownership.OWN}),"),
    ("M49", "table: LIQUIDATION may be OWN", "OutageEventKind.LIQUIDATION: frozenset({Ownership.EXCHANGE_LIQUIDATION}),", "OutageEventKind.LIQUIDATION: frozenset({Ownership.EXCHANGE_LIQUIDATION, Ownership.OWN}),"),
    ("M50", "income kinds: no DELIVERY_SETTLEMENT", "frozenset({OutageEventKind.FUNDING, OutageEventKind.DELIVERY_SETTLEMENT})", "frozenset({OutageEventKind.FUNDING})"),
    ("M51", "event identity: per kind", '("TRADE", fact.scope, fact.key, fact.trade_id)', '("TRADE", fact.scope, fact.key, fact.trade_id, self.kind)'),
    ("M52", "event identity: no scope", '("TRADE", fact.scope, fact.key, fact.trade_id)', '("TRADE", fact.key, fact.trade_id)'),
    ("M53", "event identity: no key", '("TRADE", fact.scope, fact.key, fact.trade_id)', '("TRADE", fact.scope, fact.trade_id)'),
    ("M54", "income identity: no type", '("INCOME", fact.scope, fact.key, fact.income_type, fact.transaction_id)', '("INCOME", fact.scope, fact.key, fact.transaction_id)'),
    ("M55", "position identity: no book", "return (self.position.scope, self.position.key)", "return (self.position.scope.segment, self.position.key)"),
    ("M56", "protected_in: other books", "if row.position.scope.book is book", "if row.position.scope.book is not book"),
    ("M57", "protected_in: drop book type check", "if type(book) is not RiskBook:", "if False:"),
    ("M58", "protected_in: unknown -> True", "        if self.positions_after is None:\n            return False\n        return all(\n", "        if self.positions_after is None:\n            return True\n        return all(\n"),
    ("M59", "all_protected: unknown -> True", "        if self.positions_after is None:\n            return False\n        return all(row", "        if self.positions_after is None:\n            return True\n        return all(row"),
    ("M60", "backlog: < to <=", "if event.at_exch_ms < floor)", "if event.at_exch_ms <= floor)"),
    ("M61", "backlog floor: no precision", "return self.window.start_ms - self.window.precision_ms - CLOCK_SKEW_TOLERANCE_MS", "return self.window.start_ms - CLOCK_SKEW_TOLERANCE_MS"),
    ("M62", "backlog: unknown -> ()", "        if self.gap_events is None:\n            return None\n        floor", "        if self.gap_events is None:\n            return ()\n        floor"),
    ("M63", "precision_ms: seconds", "return self.precision_s * _MS_PER_S", "return self.precision_s"),
    ("M64", "duration: end only", "return self.end_ms - self.start_ms", "return self.end_ms"),
    ("M65", "classify_boot: flip", "BootClass.PROCESS_RESTART if previous == current", "BootClass.PROCESS_RESTART if previous != current"),
    ("M66", "classify_boot: current unchecked", 'current = _boot_id(current_boot_id, "current_boot_id")', "current = current_boot_id"),
    ("M67", "boot id: drop pattern", "if type(value) is not str or _BOOT_ID.fullmatch(value) is None:", "if type(value) is not str:"),
    ("M68", "at_exch_ms: constant", "return self.fact.event_time_ms", "return 0"),
    ("M69", "is_recovered: always", "return self.recovered_ms is not None", "return True"),
    ("M70", "entry: None treated as value", "if entry is not None and entry <= 0:", "if entry is not None and entry <= 0 or entry is None:"),
]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run() -> str:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(SCRATCH)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [PY, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "-p", "no:randomly", TEST],
        cwd=WT, env=env, capture_output=True, text=True, check=False,
    )
    tail = (proc.stdout.strip().splitlines() or [""])[-1]
    return f"rc={proc.returncode} {tail}"


def main() -> None:
    original = (SRC / "outage_model.py").read_bytes()
    orig_hash = sha(original)
    if SCRATCH.exists():
        shutil.rmtree(SCRATCH)
    shutil.copytree(SRC, SCRATCH / "trader_domain", ignore=shutil.ignore_patterns("__pycache__"))
    lines = [f"original sha256 {orig_hash}"]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(SCRATCH)
    probe = subprocess.run(
        [PY, "-c", "import trader_domain.outage_model as m; print(m.__file__)"],
        cwd=WT, env=env, capture_output=True, text=True, check=True,
    ).stdout.strip()
    lines.append(f"import path {probe}")
    assert Path(probe).resolve() == TARGET.resolve(), probe
    lines.append(f"BASELINE {run()}")
    text = original.decode("utf-8")
    for ident, what, old, new in M:
        count = text.count(old)
        if count != 1:
            lines.append(f"{ident} SKIP occurrences={count} {what}")
            print(lines[-1], flush=True)
            continue
        TARGET.write_bytes(text.replace(old, new).encode("utf-8"))
        result = run()
        killed = not result.startswith("rc=0")
        TARGET.write_bytes(original)
        assert sha(TARGET.read_bytes()) == orig_hash
        lines.append(f"{ident} {'KILLED' if killed else 'SURVIVED'} {what} :: {result}")
        print(lines[-1], flush=True)
    assert sha((SRC / "outage_model.py").read_bytes()) == orig_hash
    lines.append(f"restored byte-exact; worktree source sha256 {orig_hash} unchanged")
    LOG.parent.mkdir(parents=True, exist_ok=True)
    LOG.write_text("\n".join(lines) + "\n", encoding="utf-8")
    shutil.rmtree(SCRATCH.parent)


if __name__ == "__main__":
    main()
