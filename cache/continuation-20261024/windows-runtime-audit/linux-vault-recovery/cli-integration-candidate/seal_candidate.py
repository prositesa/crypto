"""Seal exact fifteen cache candidates and old assertion lineage; no product execution."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
BASE = Path(__file__).resolve().parent
proposal_path = BASE.parent / "cli-integration-proposal/proposal.json"
proposal = json.loads(proposal_path.read_bytes())
rows = proposal["proposed_ROOT_cli_claim_exact_15_paths"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def tree(name, original=False):
    return ast.parse((BASE / ("originals" if original else "source") / name).read_bytes(), filename=name)


def definitions(module):
    return {n.name: n for n in module.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}


def norm(node):
    return ast.dump(node, include_attributes=False)


records, patch = [], []
expected_paths = {r["path"] for r in rows}
actual_paths = {p.relative_to(BASE / "source").as_posix() for p in (BASE / "source").rglob("*") if p.is_file()}
assert actual_paths == expected_paths
for row in rows:
    name = row["path"]
    candidate = (BASE / "source" / name).read_bytes()
    ast.parse(candidate, filename=name)
    original = b""
    if row["preimage"]["exists"]:
        original = (BASE / "originals" / name).read_bytes()
        assert sha(original) == row["preimage"]["sha256"]
        assert (ROOT / name).read_bytes() == original, name
    else:
        assert not (ROOT / name).exists(), name
    patch.extend(difflib.unified_diff(original.decode().splitlines(True), candidate.decode().splitlines(True), fromfile="a/" + name if original else "/dev/null", tofile="b/" + name))
    records.append({"path": name, "action": row["action"], "before_sha256": None if not original else sha(original), "after_sha256": sha(candidate), "bytes": len(candidate), "candidate_path": str(BASE / "source" / name)})
(BASE / "implementation.patch").write_bytes("".join(patch).encode())

name = "src/trader/admin/vault/commands.py"
old, new = definitions(tree(name, True)), definitions(tree(name))
changed = [n for n in old if norm(old[n]) != norm(new[n])]
assert set(changed) == {"CommandContext", "command_registry", "run_command"}, changed
old_handlers = [n for n in old if n.startswith("_key_") or n.startswith("_secret_")]
assert all(norm(old[n]) == norm(new[n]) for n in old_handlers)
assert norm(definitions(tree("src/trader/admin/vault/vault.py", True))["Vault"]) == norm(definitions(tree("src/trader/admin/vault/vault.py"))["Vault"])
old_console, new_console = definitions(tree("src/trader/admin/vault/console.py", True)), definitions(tree("src/trader/admin/vault/console.py"))
assert norm(old_console["Console"]) == norm(new_console["Console"])
old_std = {n.name:n for n in old_console["StdConsole"].body if isinstance(n,ast.FunctionDef)}
new_std = {n.name:n for n in new_console["StdConsole"].body if isinstance(n,ast.FunctionDef)}
assert all(norm(old_std[n]) == norm(new_std[n]) for n in ("read_hidden", "read_visible"))

assertion_lineage = []
for name, controls in proposal["existing_named_controls_preserve_not_new_credit"].items():
    if not (BASE / "source" / name).exists():
        assertion_lineage.extend({"path": name, "test": control, "source_untouched_not_reexecuted": True} for control in controls)
        continue
    old, new = definitions(tree(name, True)), definitions(tree(name))
    for control in controls:
        before = [n for n in ast.walk(old[control]) if isinstance(n, ast.Assert)]
        after = [n for n in ast.walk(new[control]) if isinstance(n, ast.Assert)]
        assert len(after) >= len(before)
        disposition = "original_assertions_AST_exact"
        if control == "test_the_registry_lists_exactly_the_documented_commands":
            original = ast.literal_eval(before[0].test.comparators[0])
            current = ast.literal_eval(after[0].test.comparators[0])
            assert current == original | {("vault",verb) for verb in ("new-key","init","status","check","rotate","backup","restore")}
            disposition = "exact9_preserved_plus_exact7_documented_vault_commands"
        else:
            if control == "test_entry_routes_the_risk_group_to_its_route_before_any_vault":
                for n in ast.walk(before[-1]):
                    if isinstance(n,ast.Constant) and n.value == "WindowsVault":
                        n.value = "_main_private"
                disposition = "same_live_forbidden_route_assertion_renamed_lazy_seam"
            assert [norm(n) for n in before] == [norm(n) for n in after], (name,control)
        assertion_lineage.append({"path":name,"test":control,"disposition":disposition,"assertions":len(before)})

statics = []
latest = {}
for run_name in ("statics-stdin-r3","statics-stdin-r4","statics-stdin-r5","statics-stdin-r6"):
    path = BASE / run_name / "result.json"
    run = json.loads(path.read_bytes())
    assert run["diagnostics"] == []
    for r in run["records"]:
        assert r["final_check_exit"] == 0
        latest[r["path"]] = {"source_sha256":r["after_sha256"],"receipt":str(path),"receipt_sha256":sha(path.read_bytes())}
    statics.append({"path":str(path),"sha256":sha(path.read_bytes()),"files":len(run["records"]),"final_Ruff_diagnostics":0})
assert all(latest[r["path"]]["source_sha256"] == r["after_sha256"] for r in records)

new_cases = []
for name in ("tests/unit/vault/test_linux_cli.py","tests/unit/vault/test_vault_commands.py"):
    tests = []
    for fn in tree(name).body:
        if not isinstance(fn,ast.FunctionDef) or not fn.name.startswith("test_"):
            continue
        count = 1
        for decorator in fn.decorator_list:
            if isinstance(decorator,ast.Call) and getattr(decorator.func,"attr",None) == "parametrize":
                value=decorator.args[1]
                if isinstance(value,(ast.List,ast.Tuple)):
                    count *= len(value.elts)
                elif ast.unparse(value) == "list(VaultState)":
                    count *= 10
                else:
                    raise ValueError(ast.unparse(value))
        tests.append({"name":fn.name,"static_expected_cases":count})
    new_cases.append({"path":name,"tests":tests,"static_expected_cases":sum(t["static_expected_cases"] for t in tests)})

legacy = [f"{name}::{test}" for name,tests in proposal["existing_named_controls_preserve_not_new_credit"].items() for test in tests]
console_tests = ["test_the_real_console_refuses_a_hidden_prompt_when_stdin_is_not_a_terminal","test_the_real_console_refuses_when_there_is_no_stdin","test_the_real_console_uses_getpass_on_a_terminal","test_the_real_console_refuses_an_echoing_fallback","test_require_interactive_passes_only_when_stdin_and_stdout_are_both_terminals","test_require_interactive_refuses_when_either_stream_is_not_a_terminal","test_require_interactive_refuses_a_missing_stream","test_require_interactive_refuses_a_terminal_claim_without_a_descriptor","test_require_interactive_refuses_a_closed_stream","test_require_interactive_refuses_the_null_device_although_isatty_says_yes","test_the_operating_system_says_a_pipe_a_file_and_the_null_device_are_not_consoles"]
old_controls = definitions(tree("tests/unit/vault/test_commands.py"))
assert set(console_tests) <= old_controls.keys()
selectors = [c["path"] for c in new_cases] + legacy + ["tests/unit/vault/test_commands.py::" + name for name in console_tests] + ["tests/unit/ctl/test_public_composition.py::test_public_dependency_imports_load_no_credentials_in_a_fresh_interpreter[trader.admin.ctl.entry]","tests/unit/ctl/test_public_composition.py::test_actual_public_entry_and_module_routes_load_no_custody_or_read_a_key_fd"]
assert len(selectors) == len(set(selectors))
native = {"status":"PROPOSED_NOT_RUN_ROOT_CHECKPOINT_FIRST","selectors":selectors,"new_two_modules_static_expected_cases":sum(c["static_expected_cases"] for c in new_cases),"new_public_cases_static_expected":9,"old_named_selectors_preserved":24,"additional_affected_console_named_controls":len(console_tests),"aggregate_actual_collection_count":"PENDING_NATIVE","environment":"Unmodified official Linux gate UID1000; --basetemp=/scratch/basetemp. New tests assert owned0700 tmp_path and create0700 children. No special mount, no ancestor permission repair. Historical SI3 /vault-test results not donated.","typecheck":"ONLY_ACTUAL_WORKTREE_AFTER_ROOT_APPLY","native_test_imports_or_mutants_executed":0}
(BASE / "native-selection-proposed.json").write_text(json.dumps(native,indent=2)+"\n",encoding="utf-8")

ready = {
    "status":"CACHE_CLI15_FROZEN_RUFF_GREEN_NATIVE0_ACTUAL_WT_MYPY_AND_OWNER_V2_BINDING_PENDING",
    "author":"/root/mv14c_review",
    "approved_claim_proposal":{"path":str(proposal_path),"sha256":sha(proposal_path.read_bytes())},
    "source":records,
    "patch":{"path":str(BASE / "implementation.patch"),"sha256":sha((BASE / "implementation.patch").read_bytes())},
    "syntax15":"PASS_WITH_AST_ONLY_NO_PRODUCT_IMPORT",
    "Ruff":{"method":"stdin logical path from actual Linux worktree cwd; --no-cache; format applied and final check0","final_source_bindings":latest,"receipts":statics},
    "mypy":"NOT_RUN_ROOT_ACTUAL_WORKTREE_REQUIRED_NO_MIRROR_TYPECHECK_CREDIT",
    "initial_static_attempts_retained":{"statics-r1":"Direct-cache Ruff path context wrong (test/package rules not applicable); no GREEN credit.","statics-r2":"Actual-source cache context copied and used only for Ruff before ROOT corrected method. No imports/typecheck/tests. Excluded from15 source payload and no acceptance credit; do not use as product baseline."},
    "original_key_secret_handler_ASTs_exact":old_handlers,
    "Vault_Protocol_AST_exact":True,
    "Console_Protocol_and_hidden_visible_methods_AST_exact":True,
    "optional_masker_default":"Original create behavior when masker=None; injected actual native Masker retained in both emitters/KeyManager observer.",
    "old24_assertion_lineage":assertion_lineage,
    "guard_boundary":"After public market/risk dispatch, native guard before actual master/private-key intake/derive/generate/FileVault construction/operations in both secret-capable roots. Existing eager package definition imports are NOT claimed hardened before import. Original __init__ exports unchanged.",
    "runtime_factory":"Native FileVault with fixed /data/vault, actual euid, namespace trader, existing SystemClock/FileKeys; no Windows/environment/proc intake, dummy/success fallback, backend crypto/transaction rewrite or private _config reads. Typed redacted bundle/context retain no master, and new lifecycle handlers demand exact native FileVault identity.",
    "interrupt_truth":"Only native VaultCommandContext reports unverified outcome/status before retry; old9 legacy context behavior/assertions retained. New before/after real publication controls source-authored but native pending.",
    "owner_dependency":{"key_format_receipt":str(BASE.parent / "format-key-candidate/proof/source-ready.json"),"writer_API_reviewed_receipt":str(BASE.parent / "transaction-owner-candidate/proof/source-ready.json"),"writer_receipt_sha256":sha((BASE.parent / "transaction-owner-candidate/proof/source-ready.json").read_bytes()),"writer_v2":"ROOT says3 minimal fixes in progress, same ABI. Bind final owner pins before apply/native; no donor source acceptance.","guard":"ROOT-owned actual2, API guard_process/ProcessGuardError. Native evidence separate and not rerun by this author."},
    "new_test_case_inventory":new_cases,
    "native_selection":{"path":str(BASE / "native-selection-proposed.json"),"sha256":sha((BASE / "native-selection-proposed.json").read_bytes())},
    "explicit_remaining_debt":["ROOT independent source peer, actual-worktree mypy15 and coherent native selection/results remain pending.","init --replace/lost archive is not implemented; explicit usage2 test preserves no-overwrite. No false fullL6 claim.","Export only supports safe sameUID directory. Unsafe/symlink/oversized current restore remains fail-closed; no relaxed permissions or fabricated recovery success.","ROOT owns FileVault contract/static/grant/locked-state real-wiring integration and actual x64+ARM/ledger closure; historical1429/old gates not relabeled.","L7 Windows-source/test removal, SI9 migration/service wrappers/actual deployment remain distinct unfinished tasks."],
    "actions":{"tracked_source_Git_docs_scope_contract_Handoff_changes":0,"project_imports_pytest_native_mutants":0,"credentials_network_provider_router_access":0},
    "NEXT":"ROOT/peer reviews exact15 patch/current pins, binds final writer4 and guard2, applies only claimed paths, runs actual-worktree scoped static checks, freezes/checkpoints then ONE meaningful Linux selection. Preserve initial failures and actual outcomes; no broad completed campaign replay."
}
path = BASE / "source-ready.json"
path.write_text(json.dumps(ready,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"path":str(path),"sha256":sha(path.read_bytes()),"files":len(records),"patch_sha256":ready["patch"]["sha256"],"new_two_module_static_expected_cases":native["new_two_modules_static_expected_cases"],"native_selectors":len(selectors),"native_runs":0},indent=2))
