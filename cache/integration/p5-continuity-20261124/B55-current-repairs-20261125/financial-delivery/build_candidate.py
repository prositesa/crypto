"""Prepare current five-file CACHE regression repair; never run product code."""

import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = "002cfda5658c7ac4b1623a4158235f1e00ee79d3"
CLAIM = "33cf9d9ae213dad110bcb3e427b0c3c603f7d95b"
inventory = json.loads(Path(
    "C:/Users/NSDAA/CRYPTO/.cache/integration/p5-continuity-20261124/"
    "B55-current-repairs-20261125/financial.json"
).read_text())
PATHS = [*inventory["leased_test_paths"], "src/trader/risk/native_paper.py"]


def read(path: str) -> bytes:
    return subprocess.run(["git", "show", f"{BASE}:{path}"], cwd=ROOT,
                          check=True, capture_output=True).stdout


def replace(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, old
    return text.replace(old, new)


def function(text: str, name: str) -> str:
    node = next(node for node in ast.parse(text).body
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name)
    return "".join(text.splitlines(True)[node.lineno - 1:node.end_lineno])


originals = {path: read(path) for path in PATHS}
for path, data in originals.items():
    expected = ("9826071e6c8e74196b96cbd5b08cd8d0d288aa426a4b4107f5a07329a4055380"
                if path == "src/trader/risk/native_paper.py" else inventory["before_sha256"][path])
    assert hashlib.sha256(data).hexdigest() == expected
texts = {path: data.decode() for path, data in originals.items()}
system_path = "tests/unit/service/test_native_paper_system_journal.py"
system = texts[system_path]

# Full Runtime retirement is asynchronous after the physical publisher returns
# its original failure. Join the existing close before asserting full retirement.
old = function(system, "_assert_failed_full_retirement")
close = '''    with pytest.raises(type(caught), match="^" + re.escape(str(caught)) + "$") as closed:
        await case.runtime.close()
    assert closed.value is caught
    case.close_error = caught
'''
new = replace(old, close, "")
new = replace(new, "    assert observed.work is not None\n", "    assert observed.work is not None\n" + close)
system = replace(system, old, new)

# Scope the existing expected lifecycle-close refusal to this admission instance,
# preserving original close calls and all real quiescence; no flags are changed.
old = function(system, "_actual_setting_chain")
start = old.index("    async with actor_cases._controlled_manual_chain(")
head, body = old[:start], old[start:]
body = "".join("    " + line if line.strip() else line for line in body.splitlines(True))
new = head + "    with pytest.MonkeyPatch.context() as lifetime:\n" + body
new = replace(new, "            case = active.case\n", '''            case = active.case
            original_close = original.admission.close

            def close() -> None:
                failure = case.close_error
                if failure is None:
                    original_close()
                    return
                assert case.runtime._failure is failure
                assert case.runtime._closed
                assert case.runtime._retired
                assert case.runtime._job.physical_reaped
                with pytest.raises(RuntimeError, match=r"^PAPER_RUNTIME_LIFETIME_CHANGED$"):
                    original_close()

            lifetime.setattr(original.admission, "close", close)
''')
system = replace(system, old, new)

old = function(system, "_exercise_genuine_system_source_error")
new = replace(old, "    body_complete, expected_cleanup, original_close = False, 0, NativePaperEntryAdmission.close\n",
              "    body_complete = False\n")
spy = '''    def close(admission: NativePaperEntryAdmission) -> None:
        nonlocal expected_cleanup
        if admission is actual.original.admission and body_complete:
            assert observed is not None
            assert expected_cleanup == 0
            assert actual.original.active.case.close_error is observed.error
            assert actual.original.active.case.runtime._failure is observed.error
            with pytest.raises(RuntimeError, match=r"^PAPER_RUNTIME_LIFETIME_CHANGED$") as refused:
                original_close(admission)
            assert type(refused.value) is RuntimeError
            assert refused.value.args == ("PAPER_RUNTIME_LIFETIME_CHANGED",)
            expected_cleanup += 1
        else:
            original_close(admission)

'''
new = replace(new, spy, "")
new = replace(new, '                patch.setattr(NativePaperEntryAdmission, "close", close)\n', "")
# The old patch scope served only that class-wide close spy; remove its empty
# shell while preserving the full original failure/cleanup diagnostic control.
new = replace(new, "        with monkeypatch.context() as patch:\n", "")
lines = new.splitlines(True)
begin = next(i for i, line in enumerate(lines) if line.startswith("            async with ("))
end = next(i for i, line in enumerate(lines) if "assert (expected_cleanup," in line)
for i in range(begin, end):
    if lines[i].strip():
        assert lines[i].startswith("    ")
        lines[i] = lines[i][4:]
new = "".join(lines)
new = replace(new, '        assert (expected_cleanup, actual.original.cycle.phases[-1]) == (1, "COMPLETED")\n',
              '        assert actual.original.cycle.phases[-1] == "COMPLETED"\n')
new = replace(new, '                    "expected_admission_cleanup": expected_cleanup,\n', "")
system = replace(system, old, new)

old = function(system, "_original_recovery_timing")
new = replace(old, 'max_clock_uncertainty_ms=number("time.max_uncertainty_ms"),',
              'max_clock_uncertainty_ms=case.clock.service.policy.max_uncertainty_ms,')
system = replace(system, old, new)

# A same-SQLite restoration starts from the original COMPLETED shutdown, not
# a snapshot returned before the original Source's final quiescence.
old = function(system, "test_genuine_leverage_outcome_closes_sqlite_and_restores_same_paired_history")
new = replace(old, "            return (\n", "            retained = (\n")
new = replace(new, "                await initial_cases.physical_census(active.case),\n", "")
new = replace(new, '''            )

    saved, financial, root, machine, physical = asyncio.run(commit_setting())
''', '''            )
        # Original fixture teardown has completed before the original Writer/SQLite closes.
        assert active.case.runtime._job.physical_reaped
        return (*retained, await initial_cases.physical_census(active.case))

    saved, financial, root, machine, physical = asyncio.run(commit_setting())
''')
system = replace(system, old, new)
texts[system_path] = system

query_path = "tests/unit/service/test_native_paper_query_lifecycle.py"
query = texts[query_path]
old = function(query, "test_hostile_trust_cache_invalidation_requires_actual_budgeted_full_replay")
new = replace(old, '            assert terminal.state == "HELD"\n', '''            assert terminal.census_fresh
            assert terminal.reasons == ()
            assert terminal.remaining == ()
            assert terminal.state == "READY"
''')
query = replace(query, old, new)
old = function(query, "test_genuine_final_census_preserves_unknown_reservation_math_and_actual_debts")
new = replace(old, '''            assert case.owner._capture_root() is root
            assert root.books[RiskBook.PAPER].ledger is ledger
''', '''            current = case.owner._capture_root()
            assert current.head == root.head
            assert current.books == root.books
            assert current.receipts == root.receipts
            assert current.contexts == root.contexts
            assert current.records == root.records
            assert current.books[RiskBook.PAPER].ledger == ledger
''')
query = replace(query, old, new)
old = function(query, "test_genuine_query_private_registry_keeps_debt_until_original_physical_reap")
new = replace(old, '''            assert query.case.runtime._primary_physical_reaped()
            assert (await query.receiver.finish()).state == "HELD"
''', '''            # This successful work is consumed; the reusable Runtime itself remains live.
            assert not query.case.runtime._job.pending
            assert not query.case.runtime._job.uncollected
            assert not query.case.runtime._closed
            terminal = await query.receiver.finish()
            assert terminal.census_fresh
            assert terminal.reasons == ()
            assert terminal.remaining == ()
            assert terminal.state == "READY"
''')
query = replace(query, old, new)
texts[query_path] = query

v2_path = "tests/unit/store/test_paper_primary_effect_completion_v2_full.py"
v2 = texts[v2_path]
old = function(v2, "test_actual_query_v2_same_full_visibility_rollback_and_retirement")
new = replace(old, '            assert terminal.state == "HELD"  # Actual working UNKNOWN reservation stays held.\n',
              '''            assert terminal.census_fresh
            assert terminal.reasons == ()
            assert terminal.remaining == ()
            assert terminal.state == "READY"  # Original QUERY completed every eligible ACK debt.
''')
new = replace(new, "def test_actual_query_v2_same_full_visibility_rollback_and_retirement(\n",
              "def test_actual_query_v2_same_full_visibility_rollback_and_retirement(  # noqa: PLR0915 -- Preserve actual rollback/commit/physical census and cold-reopen oracles together.\n")
v2 = replace(v2, old, new)
texts[v2_path] = v2

# Sole production call comes after the actual retained pool join. No successful
# result/receipt is invented for a Writer-proved rollback; unknown stays debt.
native_path = "src/trader/risk/native_paper.py"
native = texts[native_path]
tree = ast.parse(native)
repository = next(node for node in tree.body
                  if isinstance(node, ast.ClassDef) and node.name == "NativePaperRiskRepository")
method = next(node for node in repository.body
              if isinstance(node, ast.FunctionDef) and node.name == "_retire_accounted_work")
lines = native.splitlines(True)
old = "".join(lines[method.lineno - 1:method.end_lineno])
new = replace(old, '''                del self._works[work]

        for configured in self._paper_configurations.values():
''', '''                del self._works[work]
            elif isinstance(work._capture.journal, _NativePaperQueryInput):  # noqa: SLF001 -- Actual failed QUERY work held until the physical publisher join.
                # The original Writer records ROLLED_BACK only after its transaction exits.
                # This method runs after Runtime joins the actual retained publisher pool.
                captured = work._capture.journal  # noqa: SLF001 -- Same actual work's captured QUERY loan.
                cell = self._query_dispositions.get(captured.lease)
                if cell is None:
                    continue
                with cell.lock:
                    rolled_back = (
                        cell.work is work
                        and cell.markers == ("ENTERED", "ROLLED_BACK")
                        and cell.body_error is not None
                    )
                if rolled_back:
                    # No Store return/receipt was produced: its success-retirement API
                    # cannot be used for this actual rolled-back transaction.
                    _finish_native_paper_journal(captured)
                    del self._works[work]

        for configured in self._paper_configurations.values():
''')
native = replace(native, old, new)
texts[native_path] = native

rows = []
for path in PATHS:
    stem = Path(path).stem
    (HERE / f"{stem}.original.py").write_bytes(originals[path])
    proc = subprocess.run(
        ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", "format", "--no-cache",
         "--stdin-filename", str(ROOT / path), "-"], cwd=ROOT,
        input=texts[path].encode(), capture_output=True, check=True,
    )
    (HERE / f"{stem}.format.stderr.txt").write_bytes(proc.stderr)
    ast.parse(proc.stdout)
    (HERE / f"{stem}.candidate.py").write_bytes(proc.stdout)
    rows.append({"path": path, "original_sha256": hashlib.sha256(originals[path]).hexdigest(),
                 "candidate_sha256": hashlib.sha256(proc.stdout).hexdigest(),
                 "changed": proc.stdout != originals[path]})
patch, inverse = "", ""
for row in rows:
    path = row["path"]
    a = originals[path].decode().splitlines(True)
    b = (HERE / f"{Path(path).stem}.candidate.py").read_text().splitlines(True)
    patch += "".join(difflib.unified_diff(a, b, "a/" + path, "b/" + path))
    inverse += "".join(difflib.unified_diff(b, a, "a/" + path, "b/" + path))
(HERE / "candidate.patch").write_text(patch, newline="\n")
(HERE / "inverse.patch").write_text(inverse, newline="\n")
(HERE / "initial-hashes.json").write_text(json.dumps({
    "status": "CACHE_CANDIDATE_ROOT_DEPENDENCY430_FOR_INDEX_STATIC_PENDING",
    "base": BASE, "claim": CLAIM, "files": rows,
    "patch_sha256": hashlib.sha256(patch.encode()).hexdigest(),
    "inverse_sha256": hashlib.sha256(inverse.encode()).hexdigest(),
}, indent=2) + "\n")
print((HERE / "initial-hashes.json").read_text())
