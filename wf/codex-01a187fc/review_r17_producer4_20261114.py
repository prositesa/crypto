"""Independent source-only review of the real first-flat MARKET producer."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import difflib
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
C = R / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1"
E = Path("\\\\?\\" + str(C / "first-unit-real-guard-account-producer-r17-v1"))
Q = E / "source9-quote-metadata-typing-r3-v1/no-helper-class-refinement-r5-v1"
sha = lambda b: hashlib.sha256(b).hexdigest()
assert sha((Q / "SOURCE_FREEZE_R5.json").read_bytes()) == "907011d0c1142023bc8b5230d37794107d91f3a9dae183a6355c52cf692b6cb8"
assert sha((E / "positive-publication-oracle-r2-v1/SOURCE_FREEZE_R2.json").read_bytes()) == "5a3228090128e480b6ce5e0fe2e3f9127e98890816be6d382291922ebadbdf6e"
specs = [
    ("src/trader/sys/service/paper_financial_source.py", "bca726645edd0e0dae234333b53f4fd99d3969880944c581f75442e8723eb492", "a0aed01180ca19215d9e7486223882417c84689ae6a990287df5ef7aae06cea4"),
    ("src/trader/sys/service/paper_recovery.py", "dacc8af91d306050424c99dd283086cf88f4fbc72b2f702f52138f2c2e4895d6", "3f4c3e9ff03a4e0d053180f200a29bbaaae400c153a8c7b04e5570ced936ce38"),
    ("tests/unit/service/test_native_paper_market_refresh.py", "5170218c01a3b553fb93a1a25a7b7cee08a12fe1b440eda873abaf35d27c26bb", "5dc99b6486ad14fcb806208cfbb8a11f1292e0db227d55a1850b817e0a0d6885"),
    ("tests/unit/service/test_native_paper_primary_observed.py", "74b23b69a02599ac53320d25b135c828ab2369a40cfd911d57c205f828eca80c", "d2eeea08e04bf08842c5739e84d45d8ed1d29dd48afc6d031be64ef51f6e5ee0"),
]
rows = []
patch = ""
for name, before, after in specs:
    old = (W / name).read_bytes()
    new = (Q / "delivery-r17-r5" / name).read_bytes()
    assert sha(old) == before and sha(new) == after, name
    old_text, new_text = old.decode("utf-8"), new.decode("utf-8")
    old_ast, new_ast = ast.parse(old_text), ast.parse(new_text)
    old_functions = {n.name: ast.dump(n, include_attributes=False) for n in ast.walk(old_ast) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    new_functions = {n.name: ast.dump(n, include_attributes=False) for n in ast.walk(new_ast) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    changed = sorted(n for n in old_functions if old_functions[n] != new_functions.get(n))
    added = sorted(n for n in new_functions if n not in old_functions)
    expected = {
        specs[0][0]: (["_new_market_operation", "_read_startup_mode"], ["_check_flat_market_source", "observe_flat_market"]),
        specs[1][0]: (["_joined_flat_census"], []),
        specs[2][0]: ([], ["_actual_never_primary_flat", "_assert_flat_market_pair", "_assert_original_flat_reopen", "_reopen_original_flat_market", "_rollback_original_flat_pair", "returned", "test_actual_never_primary_flat_market_cold_writer_reopens_without_genesis_or_primary", "test_actual_never_primary_flat_market_expiry_refuses_before_work_and_restores", "test_actual_never_primary_flat_market_full_keeps_legacy_refusal_and_pairs_guard_account", "test_actual_never_primary_flat_market_pair_rollback_has_no_full_then_restores"]),
        specs[3][0]: (["_prepare_original_primary_for_source_error"], ["_observe_original_first_flat_market"]),
    }
    # Nested scenario/returned names can repeat; qualify whole original top-level
    # functions below rather than accepting the lossy name map for test functions.
    if name.startswith("src/"):
        assert changed == expected[name][0] and added == expected[name][1], (name, changed, added)
    else:
        old_top = {n.name: ast.dump(n, include_attributes=False) for n in old_ast.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        new_top = {n.name: ast.dump(n, include_attributes=False) for n in new_ast.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        changed_top = sorted(n for n in old_top if old_top[n] != new_top.get(n))
        expected_top = [] if name == specs[2][0] else ["_prepare_original_primary_for_source_error"]
        assert changed_top == expected_top, (name, changed_top)
    patch += "".join(difflib.unified_diff(old_text.splitlines(True), new_text.splitlines(True), "a/" + name, "b/" + name))
    rows.append({"path": name, "before_sha256": before, "after_sha256": after, "changed_original_functions": changed, "new_function_names": added})

output = E / "root-independent-source4-review-r17-v1"
assert not output.exists()
review = {
    "at": datetime.now(timezone.utc).isoformat(),
    "status": "INDEPENDENT_FULL_DELTA_SOURCE_REVIEW_CLOSED0_TYPES_RUNTIME_UNRUN",
    "reviewer": "Root01a1d35d; independent of postcommit_controls author",
    "scope_lease": "93d1727c0cb045e67556df903decb36acbfaec0277843bb7ee85479489297ca6",
    "files": rows,
    "whole_final_four_diffs_read": True,
    "checks": [
        "Original refresh_market exact and still refuses no-primary; new observe_flat_market reuses original ownership/admission/one retained market task/original paired Writer/FULL/retirement; no read-time financial mutation or restamping.",
        "Same actual cut and machine empty census before funding/venue callbacks; same public prices, owned clock, actual funding capture, original market CURRENT and Writer/install checks.",
        "Startup selection treats non-GENESIS original saved rows as OPERATING; never-primary flat recovery is a strict same-Writer saved MARKET/genesis census and continues every original physical/risk-state/accounting check without early return.",
        "Positive new controls follow real publication_id advance while preserving exact order/dispatch contents; rollback still demands original object identity, original exception and original Writer transaction rollback.",
        "Cold restart uses a fresh actual Writer, same persisted SQL history and original OPERATING restore after manual Native hub exits; no manufactured GENESIS/PRIMARY.",
        "Existing first-admission helper's pre-market conservation remains before new genuine MARKET producer; no old assertions or phase acceptance relaxed.",
        "PFS typed-base two-expression repair bca726 is preserved in a0aed; Source5/journal4/economic5 and Native9/10/4/8 table/Root shapes remain unchanged."
    ],
    "historical_unqualified_preserved": "R17 R1 positive machine-identity assertion was false for real paired publication; R2 corrected only NEW positive oracles. PFS rejected extra-helper/late-global variants retained.",
    "runtime_obligations": ["Fresh source4 configured types/public checks", "Actual four new controls plus previously failed first-primary E2 on changed dependencies", "Affected architecture/hardening then full phase acceptance; no old focused pass becomes new whole GREEN"],
    "phase5": "OPEN; genuine input factory/Core OMS/admin bridge and earlier origin/observation producer debts remain."
}
output.mkdir()
(output / "FINAL_TYPED_SOURCE4.patch").write_bytes(patch.encode("utf-8"))
review["full_patch_sha256"] = sha(patch.encode("utf-8"))
raw = json.dumps(review, indent=2).encode("utf-8") + b"\n"
(output / "ROOT_SOURCE4_REVIEW.json").write_bytes(raw)
print("ROOT_SOURCE4_REVIEW", sha(raw), "PATCH", review["full_patch_sha256"])
