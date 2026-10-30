"""Scratch mutation driver (NOT for commit; review of lane RiskDelta).

Runs inside the leg's container snapshot (/work): each mutant edits one source file of the
snapshot, runs the selected tests in a child pytest (same leg environment), and restores the
original bytes and mtime, checking the SHA-256 after every restore.
"""

import hashlib
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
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


def _run(number: int, mutant: tuple[str, str, str, str, tuple[str, ...]], base: Path) -> str:
    name, relative, old, new, tests = mutant
    root = Path.cwd()
    copy = base / f"m{number}"
    shutil.copytree(root / "src", copy / "src", ignore=shutil.ignore_patterns("__pycache__"))
    path = copy / relative
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        return f"{name}: NOT-APPLIED (count={text.count(old)})"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    environment = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": str(copy / "src"),
    }
    probe = subprocess.run(
        [sys.executable, "-c", "import trader.risk.durable_state as m; print(m.__file__)"],
        cwd=root, env=environment, capture_output=True, text=True, check=False,
    )
    if not probe.stdout.strip().startswith(str(copy)):
        return f"{name}: NOT-ISOLATED ({probe.stdout.strip()} {probe.stderr.strip()[-200:]})"
    done = subprocess.run(
        [
            sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider",
            f"--basetemp={copy}/basetemp", *tests,
        ],
        cwd=root, env=environment, capture_output=True, text=True, timeout=3000, check=False,
    )
    tail = [line for line in done.stdout.splitlines() if line.strip()][-2:]
    failed = [line for line in done.stdout.splitlines() if line.startswith("FAILED")][:1]
    verdict = "KILLED" if done.returncode != 0 else "SURVIVED"
    return f"{name}: {verdict} rc={done.returncode} :: {' | '.join(failed + tail)}"


def test_mutants(tmp_path: Path) -> None:
    root = Path.cwd()
    originals = {relative: _sha(root / relative) for _, relative, _, _, _ in MUTANTS}
    with ThreadPoolExecutor(max_workers=5) as pool:
        lines = list(
            pool.map(
                lambda item: _run(item[0], item[1], tmp_path),
                enumerate(MUTANTS, start=1),
            )
        )
    for relative, digest in originals.items():
        assert _sha(root / relative) == digest, f"{relative} changed"
    print("\nMUTANT-RESULTS\n" + "\n".join(lines))
    sys.stdout.flush()
