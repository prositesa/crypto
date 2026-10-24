"""Read-only product analysis and a cache-only ROOT claim proposal; no imports/tests."""
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
BASE = ROOT / ".cache/continuation-20261024/windows-runtime-audit/linux-vault-recovery"
OUT = BASE / "cli-integration-proposal"
OUT.mkdir(exist_ok=True)


def pin(relative):
    path = ROOT / relative
    if not path.exists():
        return {"path": relative, "exists": False}
    data = path.read_bytes()
    return {"path": relative, "exists": True, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def record(relative, action, role):
    return {"path": relative, "action": action, "role": role, "preimage": pin(relative)}


production = [
    record("src/trader/admin/ctl/entry.py", "CHANGE", "Public-first/cold-safe module and actual lazy Linux production factory; all protected app/real_wiring/CommandContext/console imports move off public module path. Preserve production_market_wiring and existing market error/exit behavior."),
    record("src/trader/admin/vault/__main__.py", "CHANGE", "Use the same real Linux factory/intake; process guard before secret intake/derivation/native vault operations; no Windows imports or fallback."),
    record("src/trader/admin/vault/production.py", "NEW", "Small shared protected composition: fixed /data/vault directory, actual euid, trusted SystemClock, native FileKeys/FileVault plus registered native Masker, FIFO intake delegated to existing owner. No crypto/backend implementation, environment/proc input, implicit vault initialization or health fabrication."),
    record("src/trader/admin/vault/vault_commands.py", "NEW", "Exactly seven documented vault verbs: new-key, init, status, check, rotate, backup [--export], restore; delegate persistence/state/publication to FileVault; new-key alone explicitly renders a newly generated master and writes nothing."),
    record("src/trader/admin/vault/commands.py", "CHANGE", "Append vault registry entries and Linux public-key copy note. Preserve every old handler and argument/exit/secret policy. If chosen by ROOT, add only optional keyword-only masker injection to CommandContext.create to retain the intake's already registered master masker; old default behavior exact."),
    record("src/trader/admin/vault/console.py", "CHANGE", "Remove Windows ctypes/wintypes/msvcrt/GetConsoleMode branch; keep _fd_is_console seam using os.isatty, hidden getpass fallback refusal and stdin+stdout interactive checks. Replace PowerShell remedy by RouterOS container shell/ssh -t."),
    record("src/trader/admin/vault/vault.py", "CHANGE", "Only planned DEFAULT_NAMESPACE trader plus platform descriptions; Vault Protocol/signatures, name validators, target ABI and Secret/KeyManager/Masker behavior unchanged.")
]
tests = [
    record("tests/unit/ctl/test_entry.py", "CHANGE", "Rename only Windows constructor seam to actual production factory. Retain usage2, key list, console refusal/no signer/no transport, deletion/no-input, argv and subprocess encoding assertions."),
    record("tests/unit/ctl/test_market_entry.py", "CHANGE", "Point forbidden vault door and AST ordering control at new real lazy factory/protected route; retain no console/key/request/environment and all market verdict/usage assertions."),
    record("tests/unit/ctl/test_key_model_wiring.py", "CHANGE", "Rename production factory seam only; retain actual configured key-model identity and all exact permissions wording/old output oracles."),
    record("tests/unit/ctl/test_risk_command.py", "CHANGE", "Adapt only existing extracted main routing harness to lazy protected-route/factory name; retain live positive forbidden-door control, exact risk exits/output and actual fresh process no-credential closure."),
    record("tests/unit/ctl/test_public_composition.py", "CHANGE", "Add fresh interpreter actual entry + python -m market/risk routes proving zero trader.admin.vault/safebox/signing/read_adapter loads and no env/FD reads, including public usage refusal. Existing signer identity/clock/public-helper assertions remain unchanged."),
    record("tests/unit/vault/test_commands.py", "CHANGE", "Append seven vault catalogue rows; only new Linux factory seam/terminal wording changes elsewhere. Keep private-export forbidden names over original key/secret groups, plus new explicit encrypted-vault-backup negative controls; never delete private-key prohibition."),
    record("tests/unit/vault/test_linux_cli.py", "NEW", "Actual Linux factory/FIFO/process ordering/privacy/closed-state and root composition tests, with synthetic keys/temp owned directory and recording no-network transport; no real /data/user vault access."),
    record("tests/unit/vault/test_vault_commands.py", "NEW", "Actual FileVault delegated new lifecycle commands, exact state/exit truth, nonimplicit init, encrypted backup/restore/rotation and no plaintext/private output; do not reimplement backend crash/crypto suites.")
]
root_guard = [
    record("src/trader/admin/vault/process_guard.py", "NEW_ROOT_EXISTING_OWNER", "Native Linux PR_SET_DUMPABLE0, RLIMIT_CORE0, umask077; fixed safe failure, no unsupported-platform fallback; root owns implementation."),
    record("tests/unit/vault/test_process_guard.py", "NEW_ROOT_EXISTING_OWNER", "True subprocess native state observations + each failure before intake/vault/signing; no changing host pytest process limits/umask.")
]
read_only_dependencies = [
    "src/trader/admin/ctl/__main__.py", "src/trader/admin/ctl/__init__.py", "src/trader/admin/ctl/app.py",
    "src/trader/admin/ctl/real_wiring.py", "src/trader/admin/vault/__init__.py", "src/trader/admin/vault/keypairs.py",
    "src/trader/admin/vault/secret.py", "src/trader/admin/vault/scrub.py", "src/trader_domain/key_model.py",
    "tests/unit/ctl/test_app.py", "tests/unit/ctl/test_real_wiring.py", "tests/unit/vault/test_no_secret_leak.py",
    "tests/unit/vault/test_static_rules.py", "tests/unit/vault/test_vault_contract.py", "tests/unit/vault/conftest.py",
    ".cache/linux-design/PLAN.md", ".cache/linux-design/result.json", "docs/spec/readme-answers.md",
    ".cache/si-impl/SI3/candidate/provenance.json",
    ".cache/continuation-20261024/windows-runtime-audit/linux-vault-recovery/receipt.json"
]
existing_controls = {
    "tests/unit/ctl/test_entry.py": ["test_main_without_arguments_prints_the_usage_and_exits_with_two", "test_main_runs_a_key_command_against_the_vault", "test_main_status_with_no_key_stops_before_any_request", "test_a_piped_answer_cannot_delete_a_key_or_a_secret", "test_a_person_at_a_console_can_still_delete_after_typing_the_label", "test_main_reads_sys_argv_when_no_argument_is_given", "test_the_module_prints_the_usage_and_exits_with_two", "test_the_module_is_importable_without_side_effects"],
    "tests/unit/ctl/test_market_entry.py": ["test_a_market_command_runs_without_the_vault_the_key_or_the_console", "test_a_usage_error_never_reaches_the_vault_either", "test_the_market_group_is_routed_before_the_vault_is_built_in_the_source"],
    "tests/unit/ctl/test_key_model_wiring.py": ["test_the_entry_point_wires_the_production_model"],
    "tests/unit/ctl/test_risk_command.py": ["test_entry_routes_the_risk_group_to_its_route_before_any_vault", "test_the_route_loads_no_vault_key_store_or_signing_code"],
    "tests/unit/vault/test_commands.py": ["test_the_registry_lists_exactly_the_documented_commands", "test_no_command_can_print_or_export_a_private_key", "test_an_unknown_command_is_not_echoed", "test_secret_set_never_accepts_the_secret_as_an_argument", "test_python_dash_m_without_arguments_prints_usage_and_exits_2", "test_python_dash_m_refuses_a_secret_from_a_pipe_and_stores_nothing", "test_main_runs_a_command_with_the_pieces_it_composes", "test_main_without_a_terminal_stores_nothing"],
    "tests/unit/vault/test_no_secret_leak.py": ["test_no_secret_reaches_stdout_stderr_or_the_log", "test_no_secret_reaches_the_output_when_a_handler_fails_unexpectedly"]
}
for name, controls in existing_controls.items():
    tree = ast.parse((ROOT / name).read_bytes())
    available = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    assert set(controls) <= available, (name, set(controls) - available)

provenance = json.loads((ROOT / ".cache/si-impl/SI3/candidate/provenance.json").read_bytes())
guard_names = {"process_guard.py", "vault_commands.py"}
assert not any(Path(name).name in guard_names for name in provenance["paths"])
retained_copies = []
old_root = ROOT / ".cache/si-design/linux-vault-key-20261021/native-duration-prerequisite-v1/runtime-source"
for name in ["src/trader/admin/ctl/entry.py", "src/trader/admin/ctl/__main__.py", "src/trader/admin/vault/__main__.py"]:
    p = old_root / name
    if p.exists():
        text = p.read_text(encoding="utf-8")
        retained_copies.append({**pin(str(p.relative_to(ROOT))), "has_hard_WindowsVault": "from trader.admin.vault.windows import WindowsVault" in text, "has_FIFO_intake_or_guard": "read_key_intake" in text or "process_guard" in text})

receipt = {
    "status": "CACHE_ONLY_ROOT_CLAIM_PROPOSAL_NO_SOURCE_EDITS_NO_NATIVE",
    "author": "/root/mv14c_review",
    "goal": "Real CORE Linux CLI integration of the existing claimed key/format/transaction components, preserving public zero-vault routes and legacy command truth. Not L6/L7/SI9 full acceptance.",
    "authority": {"L6_PLAN": {"path": ".cache/linux-design/PLAN.md", "lines": [302,356]}, "API_report": ".cache/linux-design/result.json research[1].report sections11-13", "A3": {"path": "docs/spec/readme-answers.md", "lines": [800,808], "effect": "CORE owns native vault/current KeyManager until SI9; no safebox cross import/TMP shim/INVARIANT change; existing5s budget unchanged"}},
    "recovery_first": {
        "assembly_provenance_sha256": pin(".cache/si-impl/SI3/candidate/provenance.json")["sha256"],
        "retained_receipt": pin(".cache/continuation-20261024/windows-runtime-audit/linux-vault-recovery/receipt.json"),
        "assembly_CLI_or_process_guard_candidate_found": False,
        "basis": "Consolidated42 path inventory contains no process_guard/vault_commands/root CLI; retained receipt explicitly lists actual CLI/processguard/key-fd integration missing. Targeted filename inspection of SI3 assembly and known original linux-vault-key-20261021 stores found only old runtime roots, not new implementations.",
        "old_runtime_copies": retained_copies,
        "no_original_candidate_reimplemented_or_overwritten": True
    },
    "actual_causal_seams": [
        {"path": "src/trader/admin/ctl/entry.py", "lines": [28,36], "cause": "Eager WindowsVault plus app.run/run_market->vault.commands and real_wiring->vault.errors/keypairs/scrub imports precede group dispatch; a constructor-only replacement cannot make public imports zero-vault."},
        {"path": "src/trader/admin/ctl/entry.py", "lines": [48,57], "minimal_public_change": "Keep context/config error behavior; call existing neutral market.run_market(context,wiring,arguments[1:]) instead of importing app's credentialed module. All protected imports remain behind actual non-public route."},
        {"path": "src/trader/admin/ctl/__main__.py", "lines": [12,17], "disposition": "Existing risk-first route is valid; no required edit. Once entry is cold-safe, module market route becomes cold-safe without duplicating a second dispatcher."},
        {"path": "src/trader/admin/vault/__main__.py", "lines": [14,25], "cause": "Second unconditional Windows root; must use identical real FileVault factory/intake rather than a fake or ImportError catch."},
        {"path": "src/trader/admin/vault/console.py", "lines": [30,41,68,80,106], "cause": "Current Windows branch/PowerShell remediation remains; Linux terminal/native no-echo checks must be retained."},
        {"path": "src/trader/admin/vault/commands.py", "lines": [132,143], "cause": "CommandContext.create allocates a fresh Masker; do not lose the intake master's already registered redaction encodings when wiring stdout/stderr/KeyManager."},
        {"path": "tests/unit/vault/test_commands.py", "lines": [56,67,85,87], "catalogue_only_delta": "Append7 vault verbs to exact9 original registry. Restrict unchanged private-export banned-name assertion to original key/secret groups; add an independent exact encrypted-backup/no-private-export assertion for vault. No removal of private-key protection."}
    ],
    "proposed_ROOT_cli_claim_exact_15_paths": production + tests,
    "ROOT_existing_process_guard_2_paths_separate_from_backend_owners": root_guard,
    "no_source_change_required_audited_dependencies": [pin(x) for x in read_only_dependencies],
    "backend_ownership_and_binding": {
        "KR4_frozen12_receipt": pin(str((BASE / "format-key-candidate/proof/source-ready.json").relative_to(ROOT))),
        "KR4_vaultkey": pin(str((BASE / "format-key-candidate/source/src/trader/admin/vault/vaultkey.py").relative_to(ROOT))),
        "KR4_fileformat": pin(str((BASE / "format-key-candidate/source/src/trader/admin/vault/fileformat.py").relative_to(ROOT))),
        "API": "read_key_intake(fd:int)->KeyIntake(current,next,problems), FIFOonly<=1KiB/ownsclose; derive_intake->FileKeys(current:Subkeys|None,next:Subkeys|None,problems). Caller wipes original masters in finally after deriving; do not claim immutable AEAD/Python copies fully wiped.",
        "handoff_owner4_proposal": pin(str((BASE / "transaction-owner-proposal/proposal.json").relative_to(ROOT))),
        "FileVault_binding": "Owner currently FileVault(directory,FileKeys,*,expected_uid,namespace,clock), explicit create/open/assess/status/check/rotate/backup/restore/export_backup. Owner still IN_PROGRESS: bind FINAL API/pins before implementation/checkpoint, never transplant/duplicate owner logic.",
        "production_constructor": "Constructor captures validated configuration but opens/creates no primary. Use actual FileVault, never InMemoryVault/dummy/unavailable-success. Missing/locked states stay genuine; only explicit init creates."
    },
    "proposed_order_and_nonnegotiable_controls": [
        "Route actual market/risk before ANY vault/protected app/real_wiring import, environment read or key-FD read. Keep direct Python entry and module paths both covered. Public options/usage cannot silently consume supplied key descriptors.",
        "On credential-bearing roots, native process_guard is first before intake/derivation/key material/native vault operation. Public zero-vault routes remain exempt from importing the vault-resident guard. No unsupported-host fallback; Python import of code alone is not a key read or hardening proof.",
        "Parse --vault-key-fd N as descriptor metadata only, never key material; malformed/duplicate/secret-looking input is fixed usage2 without echo. Keep existing argv behavior and command argument checks/usage ahead of any storage-dependent refusal. Do not invent --vault-key text, --vault-dir, environment or /proc/1/environ input.",
        "Fixed reviewed directory /data/vault and namespace trader; actual Linux euid and trusted Clock. Unit/native fixtures use explicit synthetic temporary owner directory injection, never actual user's /data/vault or credentials.",
        "read_key_intake owns/closes FIFO descriptor; register valid current/next forms with native Masker before any output, derive once via frozen FileKeys helper, wipe both original masters in finally including exceptions. Keep safe closed intake problems rather than falling back or echoing text.",
        "Reuse CommandContext.create/KeyManager with same actual registered masker and observer; old call default semantics exact. All old key/secret hidden-prompt, public-PEM-only, no-private-fetch, no-network/no-console and exit assertions retained.",
        "vault new-key is the sole render_text caller, prints once using documented stream, writes nothing and never auto-initializes; init requires delivered key and refuses existing vault; locked states permit only documented new-key/init/status/restore commands.",
        "Native owner returns closed REFUSED/COMMIT_UNCERTAIN/COMMITTED_CLEANUP_FAILED facts. CLI must not print 'nothing changed' or ordinary retry-safe failure after uncertain/published operations. Exact new lifecycle exit wording must reflect the final owner API, no fabricated success.",
        "No crypto/transaction/format/backend reimplementation, safebox import, new grant, frozen oracle change, process spawn/network, service installation, account/provider action or Windows product fallback."
    ],
    "existing_named_controls_preserve_not_new_credit": existing_controls,
    "unique_new_coverage_plan_not_executed": [
        "Fresh isolated interpreter actual entry import and actual module market/risk help/limits/usage: zero vault/safebox/signing/read_adapter modules and zero key-FD/environment reads; test direct module and entry function, not extracted source alone.",
        "True inherited FIFO descriptor accepted/closed exactly once; wrong type/regular file/bad/closed fd/malformed payload/overlimit rejected without original input in stdout/stderr/logs/own captured frames. Delegate parser proofs rather than replay full format suite.",
        "Actual guard before key intake/derive/vault/signing, each failed guard stage no operations; independent native subprocess dumpable/corelimit/umask observation; no mutation of test runner process security state.",
        "Actual FileVault+KeyManager synthetic lifecycle: delivered key init then public key generation/list/set-id/verify/delete and hidden secret lifecycle; real encrypted storage, private-half observation and no raw master/private output; no live exchange request.",
        "All ten actual owner states produce truthful status/refusal and zero signed requests; include current/next role handling. Only valid OPEN states enable normal existing key/secret/exchange path. No fabricated fallback success.",
        "Exact7 new vault verbs and argument rejection, sole new-key text render, no implicit create; encrypted backup/export/restore/rotate delegation and explicit uncertain/postcommit outcomes. Reuse owner backend crash/lock/KAT proofs rather than duplicate them.",
        "Master redaction owner retained across context out/err and KeyManager secret observer; canary fault after registration/derive/factory/handler has no input fragments or secret-bearing exception context."
    ],
    "ROOT_other_claims_or_required_integration_debt_NOT_silently_closed": [
        "tests/unit/ctl/test_real_wiring.py append actual locked-state zero-signed-request controls; proposed separate ROOT claim if not already covered.",
        "tests/unit/vault/test_static_rules.py currently says only DPAPI writer/no other file writes; ROOT's coordinated L6 static/grant policy needs exact new owner names and sole new-key render caller without weakening existing no-env/network/private-export restrictions. Not edited here.",
        "FileVault contract fixture parameter/adoption and x64+ARM/current ledger closure remain ROOT's actual integration/gate obligations. Former5pytest/3collect/6mypy are not relabeled closed from this source proposal.",
        "Guard first, command-state exits and optional masker injection are explicit implementation conditions for ROOT review; no new business/auth/risk policy or silent fallback."
    ],
    "actions": {"project_imports": 0, "tests_static_native_mutants": 0, "Git_source_docs_Handoff_contract_scope_edits": 0, "credential_provider_network_reads": 0},
    "NEXT": "ROOT reviews exact15 CLI/test paths plus existing separate guard2 and coordinated backend/static ownership, commits+syncs claim before any source implementation. Bind owner FINAL FileVault API/pins, then one coherent checkpoint and focused true Linux native checks; no broad passed suite/campaign replay."
}
path = OUT / "proposal.json"
path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "proposed_cli_paths": len(production) + len(tests), "guard_paths_separate": len(root_guard), "preserved_named_selectors": sum(map(len, existing_controls.values())), "source_edits_tests": 0}, indent=2))
