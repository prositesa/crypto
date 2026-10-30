"""Scratch mutation driver (NOT for commit; review of lane RiskDelta).

Runs inside the leg's container snapshot (/work): each mutant edits one source file of the
snapshot, runs the selected tests in a child pytest (same leg environment), and restores the
original bytes and mtime, checking the SHA-256 after every restore.
"""

import hashlib
import os
import subprocess
import sys
from pathlib import Path

CORE = (
    "tests/unit/execution/test_risk_delta.py",
    "tests/unit/execution/test_reservations_handoff.py",
    "tests/unit/execution/test_native_tx1.py",
    "tests/unit/execution/test_native_oms_outcome.py",
)
STORE = (
    "tests/unit/store/test_e4_risk.py",
    "tests/unit/execution/test_risk_delta.py",
    "tests/unit/execution/test_reservations_handoff.py",
)
OWNERSHIP = ("tests/unit/execution/test_ownership_supplier.py",)
DS = "src/trader/risk/durable_state.py"
RP = "src/trader/store/repos/risk_publication.py"
RK = "src/trader/store/repos/risk.py"
EX = "src/trader/store/repos/execution.py"
DR = "src/trader/risk/durable_repository.py"

MUTANTS: tuple[tuple[str, str, str, str, tuple[str, ...]], ...] = (
    (
        "DS1 step may change an H1 original",
        DS,
        '            if item.spec != base.items[index].spec:\n'
        '                raise InvalidCommit("financial H1 original changed")\n'
        "            items[index] = item",
        "            items[index] = item",
        CORE,
    ),
    (
        "DS2 step may leave an H1 gap",
        DS,
        "        elif index == len(items):",
        "        elif index >= len(items):",
        CORE,
    ),
    (
        "DS3 H1 originals without receipts accepted",
        DS,
        "    if appended != approved:",
        "    if False:",
        CORE,
    ),
    (
        "DS4 request repeated across steps accepted",
        DS,
        "        if key in base.receipts or any(key == seen for seen, _ in receipts):",
        "        if any(key == seen for seen, _ in receipts):",
        CORE,
    ),
    (
        "DS5 stored receipt drops its own ledger_after",
        DS,
        "        None if ledger is book.ledger or ledger == book.ledger else ledger,",
        "        None,",
        CORE,
    ),
    (
        "DS6 encode_step skips cash hold reproduction",
        DS,
        "        or prepared.cash_holds != holds\n",
        "",
        CORE,
    ),
    (
        "DS7 _appended skips history prefix check",
        DS,
        "    if len(after) < size or after[:size] != before:",
        "    if len(after) < size:",
        CORE,
    ),
    (
        "DS8 FinancialHead.commit forgets cash holds",
        DS,
        "        self.cash_holds.extend(prepared.cash_holds)\n",
        "",
        CORE,
    ),
    (
        "DS9 _ledger_changes drops replaced items",
        DS,
        "    changed = [(index, new[index]) for index in flagged if new[index] != old[index]]",
        "    changed = []",
        CORE,
    ),
    (
        "RP1 cached head row not re-checked",
        RP,
        "        return cached if rows == [expected] else None",
        "        return cached",
        CORE,
    ),
    (
        "RP2 OMS lifecycle step ledger not compared",
        RP,
        "                or prepared.ledger != step.ledger\n"
        "                or prepared.revision != current.row.sequence",
        "                or prepared.revision != current.row.sequence",
        CORE,
    ),
    (
        "RP3 idempotent replay ignores parent",
        RP,
        "            if current.row.previous_sha256 == parent:\n"
        "                return current\n"
        '            raise AuditWriteError("DB_FINANCIAL_REPLAY_PARENT_CHANGED")',
        "            return current",
        CORE,
    ),
    (
        "RP4 observed H1 ledger hash not compared",
        RP,
        '        or observation.get("ledger_hash") != _ledger_hash(ledger)\n',
        "",
        CORE,
    ),
    (
        "RP5 TX1 dispatch step ledger not compared",
        RP,
        "        if not final.ledger_only or final.ledger != step.ledger:",
        "        if not final.ledger_only:",
        CORE,
    ),
    (
        "RP6 append keeps cache entry while advancing graph",
        RP,
        "        if cacheable:\n"
        "            _VERIFIED.pop(writer, None)\n"
        "        sequence = 1 if current is None else current.row.sequence + 1",
        "        sequence = 1 if current is None else current.row.sequence + 1",
        CORE,
    ),
    (
        "RK1 state index head row not re-checked",
        RK,
        '        and writer.query("SELECT risk_record_hash FROM audit_log WHERE seq=?", '
        "(index.sequence,))\n"
        "        != [(index.record_hash,)]",
        "        and False",
        STORE,
    ),
    (
        "RK2 state index keeps first instead of latest",
        RK,
        '            latest[(item.book, canonical_json(item.state.get("scope")))] = item',
        '            latest.setdefault((item.book, canonical_json(item.state.get("scope"))), item)',
        STORE,
    ),
    (
        "EX1 ownership cache head row not re-checked",
        EX,
        "    if cached.sequence and writer.query(",
        "    if False and writer.query(",
        OWNERSHIP,
    ),
    (
        "EX2 ownership re-reads from seq 0 into the cache",
        EX,
        "        (book.value, 0 if cached is None else cached.sequence),",
        "        (book.value, 0),",
        OWNERSHIP,
    ),
    (
        "DR1 is_durable ignores Store head digest",
        DR,
        "            if actual is None or actual != self._digest:",
        "            if actual is None:",
        CORE,
    ),
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_mutants(tmp_path: Path) -> None:
    root = Path.cwd()
    lines: list[str] = []
    environment = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    for number, (name, relative, old, new, tests) in enumerate(MUTANTS, start=1):
        path = root / relative
        original = path.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        stat = path.stat()
        text = original.decode("utf-8")
        if text.count(old) != 1:
            lines.append(f"{name}: NOT-APPLIED (count={text.count(old)})")
            continue
        path.write_bytes(text.replace(old, new, 1).encode("utf-8"))
        try:
            done = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "-x",
                    "-q",
                    "-p",
                    "no:cacheprovider",
                    f"--basetemp={tmp_path}/m{number}",
                    *tests,
                ],
                cwd=root,
                env=environment,
                capture_output=True,
                text=True,
                timeout=1800,
                check=False,
            )
            tail = [line for line in done.stdout.splitlines() if line.strip()][-3:]
            verdict = "KILLED" if done.returncode != 0 else "SURVIVED"
            lines.append(f"{name}: {verdict} rc={done.returncode} :: {' | '.join(tail)}")
        finally:
            path.write_bytes(original)
            os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        assert _sha(path) == digest, f"{relative} not restored byte-exact"
    print("\nMUTANT-RESULTS\n" + "\n".join(lines))
    sys.stdout.flush()
