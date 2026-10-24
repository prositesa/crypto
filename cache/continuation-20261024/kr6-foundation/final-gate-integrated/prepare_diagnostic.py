"""Prepare one test-only failure-context patch, without importing or running project code."""

from __future__ import annotations

import ast
import difflib
import hashlib
import json
from pathlib import Path


ROOT = Path("C:/Users/NSDAA/CRYPTO")
ARCHIVE = ROOT / ".cache/continuation-20261024/linux-archives/KR6-FOUNDATION-INTEGRATED"
OUT = ROOT / ".cache/continuation-20261024/kr6-foundation/final-gate-integrated/diagnostic-proposal"
RELATIVE = "tests/unit/ctl/test_stage_a_wiring.py"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def assertions(source: str) -> list[str]:
    return [ast.dump(node.test, include_attributes=False) for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Assert)]


def main() -> None:
    before_bytes = (ARCHIVE / "source" / RELATIVE).read_bytes()
    before = before_bytes.decode("utf-8")
    after = before.replace(
        "from trader_domain.clock import NS_PER_MS, SystemClock\n",
        "from trader_domain.clock import NS_PER_MS, OffsetBracketObservation, SystemClock\n",
        1,
    )
    helper = '''def _history_failure_context(bundle: Any) -> dict[str, Any]:
    """Observe original local state only after a history preparation refusal."""
    return {
        "market_diagnostics_after_failure": bundle.market.diagnostics(),
        "clock_estimate_after_failure": bundle.service.estimate(),
        "pool_snapshots_after_failure": tuple(
            (host, pool.snapshot()) for host, pool in bundle._budgets.items()
        ),
    }


def _configuration_failure_context(error: custody.PaperConfigurationUnavailable) -> object:
    """Read only the exact native _prepare bracket already retained by its traceback."""
    trace = error.__traceback__
    while trace is not None:
        frame = trace.tb_frame
        if (
            frame.f_globals.get("__name__") == custody.__name__
            and frame.f_code.co_name == "_prepare"
        ):
            observed = frame.f_locals.get("observed")
            if type(observed) is OffsetBracketObservation:
                return {
                    "selected_sample_index_at_failure": observed.selected_sample_index,
                    "selection_stable_at_failure": observed.selection_stable,
                    "state_reasons_stable_at_failure": observed.state_reasons_stable,
                    "before_estimate_at_failure": observed.before.estimate,
                    "after_estimate_at_failure": observed.after.estimate,
                }
        trace = trace.tb_next
    return "native _prepare bracket not retained in this original traceback"


'''
    marker = "def _world(*, history: bool = True, short_history: bool = False, coin_m: bool = False) -> _World:\n"
    assert after.count(marker) == 1
    after = after.replace(marker, helper + marker, 1)
    old_block = '''    runtime = asyncio.run(
        native.build_virtual_account_runtime(
            bootstrap=valid_bootstrap(),
            rows=(),
            transport=http,
            clock=clock,
            budgets=default_budgets(
                BinanceReadSettings(futures_origin="https://stage-a.example.invalid"), clock
            ),
            book=RiskBook.PAPER,
        )
    )
'''
    assert after.count(old_block) == 1
    new_block = "    try:\n" + "".join("    " + line if line.strip() else line for line in old_block.splitlines(keepends=True)) + '''    except custody.PaperConfigurationUnavailable as error:
        error.add_note(repr(_configuration_failure_context(error)))
        raise
'''
    after = after.replace(old_block, new_block, 1)
    assert after.count("            assert report.complete, report\n") == 1
    after = after.replace("            assert report.complete, report\n", "            assert report.complete, (report, _history_failure_context(bundle))\n", 1)
    old_hook = '''        with _on_return(observed, mutate), pytest.raises(NativeStageAUnavailable):
            world.source.collect_stage_a(world.intent())
        assert changed == [True]
'''
    new_hook = '''        with _on_return(observed, mutate), pytest.raises(NativeStageAUnavailable) as refusal:
            world.source.collect_stage_a(world.intent())
        assert changed == [True], (
            type(refusal.value).__name__,
            str(refusal.value),
            type(refusal.value.__cause__).__name__,
            str(refusal.value.__cause__),
        )
'''
    assert after.count(old_hook) == 1
    after = after.replace(old_hook, new_hook, 1)
    assert assertions(before) == assertions(after)
    before_tree, after_tree = ast.parse(before), ast.parse(after)
    prior = {node.name: ast.dump(node, include_attributes=False) for node in before_tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    updated = {node.name: ast.dump(node, include_attributes=False) for node in after_tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    changed = [name for name in prior if prior[name] != updated[name]]
    added = sorted(updated.keys() - prior.keys())
    assert changed == ["_world", "test_native_stage_a_rechecks_private_configured_source_after_heavy_work"]
    assert added == ["_configuration_failure_context", "_history_failure_context"]
    OUT.mkdir(parents=True, exist_ok=True)
    proposed = OUT / "source" / RELATIVE
    proposed.parent.mkdir(parents=True, exist_ok=True)
    proposed.write_bytes(after.encode("utf-8"))
    patch = OUT / "diagnostic-only.patch"
    patch.write_text("".join(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True), fromfile="a/" + RELATIVE, tofile="b/" + RELATIVE)), encoding="utf-8")
    receipt = {
        "status": "CACHE_ONLY_DIAGNOSTIC_PROPOSAL_SOURCE_AND_RUNTIME_NOT_RELEASED",
        "source_head": "b3dd4a80aba49f4da64a8138f1d7149b4fb779fa",
        "path": RELATIVE,
        "before_sha256": sha(before_bytes), "proposed_sha256": sha(proposed.read_bytes()),
        "patch_sha256": sha(patch.read_bytes()),
        "all_assertion_conditions_ast_identical": True,
        "changed_existing_definitions": changed, "new_failure_only_helpers": added,
        "changed_healthy_path": "Only a try/except around the identical native runtime call, plus pytest.raises exception binding. No added clock or diagnostic reads unless a current assertion or native configuration preparation fails.",
        "failure_context": {
            "history": "Existing market.diagnostics() supplies exact local native rule samples; pool.snapshot() shows current window/cap/ban/throttle, service.estimate() current corrected-clock state. Label explicitly after_failure; these are not asserted to be the historical exact refusal-time values. snapshot() can expire stale accounting entries only on the already-failing path.",
            "after_derive": "Original native exception and cause class/message retained in assertion context; injection, expected exception class, changed==[True], root identity and restore oracles unchanged.",
            "configuration": "Exact original _prepare traceback frame only, exact OffsetBracketObservation only, five selected/stability/estimate fields. No arbitrary locals, response body, headers, config, account, or credential dump. No new probe or projection.",
        },
        "native_selection_if_root_claims_and_releases": [
            row["nodeid"] for row in json.loads((OUT.parent / "terminal-review.json").read_text(encoding="utf-8"))["new_rows"]
        ],
        "no_execution": ["No project imports", "No tests/native/Docker/network", "No tracked/Git/docs edits", "No retry", "No product changes", "No altered numeric/time/clock/quality/limit policy"],
        "remaining": "Root must publish/sync the exact one-file claim before any tracked application, checkpoint or native diagnostic run. Successful isolated rerun would not itself prove old cause or qualify the full gate.",
    }
    target = OUT / "review.json"
    target.write_text(json.dumps(receipt, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    print(json.dumps({"receipt": str(target), "sha256": sha(target.read_bytes()), "patch": str(patch), "patch_sha256": receipt["patch_sha256"], "proposed_sha256": receipt["proposed_sha256"]}))


if __name__ == "__main__":
    main()
