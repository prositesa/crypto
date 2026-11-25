"""Prepare only the three leased genuine regression bodies in CACHE."""

import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = "9c614fce2f3dd4319f690b6e49d44a4327081050"
CLAIM = "9cb52ce135fb4ef3f90a5b0b0ef35100c5ad5c4e"
PATHS = (
    "tests/unit/service/test_native_paper_market_delivery.py",
    "tests/unit/service/test_native_paper_receiver_reads.py",
)


def read(path: str) -> bytes:
    return subprocess.run(["git", "show", f"{BASE}:{path}"], cwd=ROOT,
                          capture_output=True, check=True).stdout


def replace(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, old
    return text.replace(old, new)


originals = {path: read(path) for path in PATHS}
market = originals[PATHS[0]].decode()
start = market.index("def test_terminal_delivery_full_rollback_keeps_cursor_and_operation_debt(")
rollback = market[start:market.index("\ndef test_cancelled_market_observer", start)]
changed = replace(rollback, "            before = await _cursor(actual)\n",
                  "            before = await _cursor(actual)\n            assert before is not None\n")
changed = replace(changed, '                with pytest.raises(Exception, match="terminal delivery rollback"):\n',
                  '                with pytest.raises(Exception, match="terminal delivery rollback") as failure:\n')
changed = replace(changed, '''                assert binding.economic.issued
                assert binding.economic.failures
''', '''                # The receipt FULL rolled back, so delivery stays durable and unacknowledged.
                # The physically joined MARKET loan is retired, not the durable obligation.
                assert not binding.economic.operations
                assert not binding.economic.issued
                assert not binding.economic.market_pending
                assert not binding.economic.primary_results
                assert not binding.economic.failures
                protection = case.runtime.require_native_protection()
                assert not protection._owner.pending
                assert failure.value in protection._owner.failures
                assert not paper_protection_source.has_pending(case.financial)
''')
changed = replace(changed, '''                )

    async def refused() -> None:
        with pytest.raises(
            paper_financial_source.NativePaperFinancialUnavailableError,
            match="UNRETIRED_OPERATION_DEBT",
        ):
            await run()

    asyncio.run(refused())
''', '''                )
            # Removing the real abort trigger permits the original unacknowledged delivery
            # to retry. Only an actual terminal receipt may then advance its durable cursor.
            assert await _cursor(actual) == before
            assert not await _received_rows(actual)
            await case.financial.refresh_market(
                case.runtime, deadline_ns=market_cases._deadline(actual)
            )
            after = await _cursor(actual)
            assert after is not None
            assert after > before
            assert await _received_rows(actual)
            assert failure.value in protection._owner.failures
            assert not protection._owner.pending
            assert not paper_protection_source.has_pending(case.financial)

    asyncio.run(run())
''')
market = replace(market, rollback, changed)

start = market.index("def test_cancelled_market_observer_keeps_loan_until_real_child_finally(")
# This is the original last module definition; the whole outside-body proof checks it.
cancellation = market[start:]
changed = replace(cancellation, "        loans: list[object] = []\n", '''        loans: list[object] = []
        children: list[asyncio.Task[Any]] = []
        market_tasks: tuple[asyncio.Task[object], ...] = ()
        outcomes: tuple[object, ...] = ()
''')
changed = replace(changed, "def test_cancelled_market_observer_keeps_loan_until_real_child_finally(\n",
                  "def test_cancelled_market_observer_keeps_loan_until_real_child_finally(  # noqa: PLR0915 -- Original cancellation, exact child join and error custody stay together.\n")
changed = replace(changed, "    async def run() -> None:\n",
                  "    async def run() -> None:  # noqa: PLR0915 -- One real held child, cancellation and physical retirement.\n")
changed = replace(changed, "            loans.append(captured)\n", '''            child = asyncio.current_task()
            assert child is not None
            children.append(child)
            loans.append(captured)
''')
changed = replace(changed, '''                    (loan,) = loans
                    assert case.financial.protection_delivery_lent(loan)
''', '''                    (loan,) = loans
                    (child,) = children
                    _origin, binding = paper_financial_source._economic_bound(case.financial)
                    assert binding.economic is not None
                    market_tasks = tuple(binding.economic.market_pending)
                    (market_task,) = market_tasks
                    protection = case.runtime.require_native_protection()
                    assert protection._owner.pending[child] is market_task
                    assert not child.done()
                    assert case.financial.protection_delivery_lent(loan)
''')
changed = replace(changed, '''                    assert case.financial.protection_delivery_lent(loan)
                    assert await _cursor(actual) == before
''', '''                    assert case.financial.protection_delivery_lent(loan)
                    assert not child.done()
                    assert not market_task.done()
                    assert await _cursor(actual) == before
                    assert not await _received_rows(actual)
''')
changed = replace(changed, '''                    await asyncio.gather(
                        *tuple(binding.economic.market_pending), return_exceptions=True
                    )
''', '''                    joining = tuple(
                        dict.fromkeys((*market_tasks, *binding.economic.market_pending))
                    )
                    outcomes = tuple(await asyncio.gather(*joining, return_exceptions=True))
''')
changed = replace(changed, '''            assert not case.financial.protection_delivery_lent(loans[0])
            assert await _cursor(actual) == before
            assert not await _received_rows(actual)

    async def refused() -> None:
        with pytest.raises(
            paper_financial_source.NativePaperFinancialUnavailableError,
            match="UNRETIRED_OPERATION_DEBT",
        ):
            await run()

    asyncio.run(refused())
''', '''            # Joining real finally returns the loan, but cannot turn revocation into ACK.
            (outcome,) = outcomes
            assert isinstance(outcome, paper_financial_source._EconomicOutcome)
            (child,) = children
            assert child.done()
            assert not child.cancelled()
            original_error = child.exception()
            assert isinstance(
                original_error, paper_financial_source.NativePaperFinancialUnavailableError
            )
            assert str(original_error) == "PAPER_DELIVERY_REVOKED_OR_EXPIRED"
            assert outcome.error is original_error
            assert original_error in case.runtime.require_native_protection()._owner.failures
            assert all(task.done() for task in market_tasks)
            assert not case.financial.protection_delivery_lent(loans[0])
            assert await _cursor(actual) == before
            assert not await _received_rows(actual)
            assert not binding.economic.operations
            assert not binding.economic.issued
            assert not binding.economic.market_pending
            assert not binding.economic.primary_results
            assert not binding.economic.failures
            assert not case.runtime.require_native_protection()._owner.pending
            assert not paper_protection_source.has_pending(case.financial)

    asyncio.run(run())
''')
market = replace(market, cancellation, changed)

receiver = originals[PATHS[1]].decode()
receiver = replace(receiver, '''            terminal = await receiver.finish()
            assert terminal.state == "HELD"
            assert terminal.remaining == expected_pending
''', '''            terminal = await receiver.finish()
            # The independent pre-write debt/Q oracle decides whether any obligation remains.
            # A fresh verified census is READY exactly when that real pending set is empty.
            assert terminal.census_fresh
            assert terminal.reasons == ()
            assert terminal.state == ("HELD" if expected_pending else "READY")
            assert terminal.remaining == expected_pending
''')

rows = []
for path, text in zip(PATHS, (market, receiver), strict=True):
    stem = Path(path).stem
    (HERE / f"{stem}.original.py").write_bytes(originals[path])
    proc = subprocess.run(
        ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", "format", "--no-cache",
         "--stdin-filename", str(ROOT / path), "-"], cwd=ROOT,
        input=text.encode(), capture_output=True, check=True,
    )
    (HERE / f"{stem}.format.stderr.txt").write_bytes(proc.stderr)
    ast.parse(proc.stdout)
    (HERE / f"{stem}.candidate.py").write_bytes(proc.stdout)
    rows.append({"path": path, "original_sha256": hashlib.sha256(originals[path]).hexdigest(),
                 "candidate_sha256": hashlib.sha256(proc.stdout).hexdigest()})
patch, inverse = "", ""
for row in rows:
    path = row["path"]
    original = originals[path].decode().splitlines(True)
    candidate = (HERE / f"{Path(path).stem}.candidate.py").read_text().splitlines(True)
    patch += "".join(difflib.unified_diff(original, candidate, "a/" + path, "b/" + path))
    inverse += "".join(difflib.unified_diff(candidate, original, "a/" + path, "b/" + path))
(HERE / "candidate.patch").write_text(patch, newline="\n")
(HERE / "inverse.patch").write_text(inverse, newline="\n")
(HERE / "initial-hashes.json").write_text(json.dumps({
    "base": BASE, "claim": CLAIM, "files": rows,
    "patch_sha256": hashlib.sha256(patch.encode()).hexdigest(),
    "inverse_sha256": hashlib.sha256(inverse.encode()).hexdigest(),
}, indent=2) + "\n")
print((HERE / "initial-hashes.json").read_text())
