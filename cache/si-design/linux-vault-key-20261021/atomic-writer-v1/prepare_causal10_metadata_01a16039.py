"""Pure source/terminal analysis: describe ten in-memory mutants, execute none."""
import ast
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
source_path = here / "source/src/trader_safebox/vault/filevault.py"
source_bytes = source_path.read_bytes()
assert hashlib.sha256(source_bytes).hexdigest() == "ecaa37a9387399d533733e5d88c644c36144858f0f87b45c146f5adc9874cca1"
text = source_bytes.decode("utf-8")
tree = ast.parse(text)
functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
target = "tests/safebox/vault/test_atomic_file_replace.py::"
nodeids_path = here / "fresh-runtime-union-nodeids-01a16039.json"
ids = json.loads(nodeids_path.read_bytes())["unique_ids_each_leg"]
packet_path = here / "fresh-runtime-union-packet-01a16039.json"
assert hashlib.sha256(packet_path.read_bytes()).hexdigest() == "fa3583e9e79cf95bade7095ee7271f8dbf7f524958fc7d1e59b0423bf16cbe12"
packet = json.loads(packet_path.read_bytes())
assert len(packet["observed_legs"]) == 4


def pick(starts, ends=""):
    matches = [node for node in ids if node.startswith(target + starts) and node.endswith(ends)]
    assert len(matches) == 1, matches
    return matches[0]


def segment(name):
    node = functions[name]
    lines = text.splitlines(keepends=True)
    assert node.end_lineno is not None
    return "".join(lines[node.lineno - 1:node.end_lineno])


rows = []


def describe(code, name, original, replacement, test, oracle):
    old_function = segment(name)
    assert old_function.count(original) == 1, (code, original)
    new_function = old_function.replace(original, replacement, 1)
    assert text.count(old_function) == 1
    mutant = text.replace(old_function, new_function, 1)
    changed = ast.parse(mutant)
    before = {n.name: ast.dump(n, include_attributes=False) for n in tree.body
              if isinstance(n, ast.FunctionDef)}
    after = {n.name: ast.dump(n, include_attributes=False) for n in changed.body
             if isinstance(n, ast.FunctionDef)}
    assert before.keys() == after.keys()
    assert [key for key in before if before[key] != after[key]] == [name]
    assert ast.dump(ast.Module(body=[n for n in tree.body if not isinstance(n, ast.FunctionDef)],type_ignores=[])) == ast.dump(
        ast.Module(body=[n for n in changed.body if not isinstance(n, ast.FunctionDef)],type_ignores=[]))
    node = functions[name]
    rows.append({"id": code, "only_function": name, "source_start_line": node.lineno,
        "source_end_line": node.end_lineno, "old_segment": original, "new_segment": replacement,
        "mutant_reconstructed_raw_sha256": hashlib.sha256(mutant.encode("utf-8")).hexdigest(),
        "wholeAST_only_named_function_changed": True, "parses_with_host_python314": True,
        "unchanged_final_test_nodeid": test, "expected_functional_oracle": oracle,
        "existing_baseline": [{"leg": leg["leg"], "receipt_sha256": leg["receipt_sha256"],
            "proof_sha256": leg["proof_sha256"], "status": leg["status"],
            "target_observed_passed_in_closed_union": True} for leg in packet["observed_legs"]],
        "mutant_runtime_or_baseline_rerun_executed": False})


describe("AW01-nofollow-entry", "_write_named_file",
    "follow_symlinks=False", "follow_symlinks=True",
    pick("test_unsafe_metadata_refuses_before_temporary_creation[", "[primary-symlink]"),
    "Same-held-old-inode symlink must refuse PERMISSIONS before temporary-open spy; following it reaches spy and violates original outcome/called==[] assertions.")
describe("AW02-write-all", "_write_all", "            offset += written\n",
    "            offset += written\n            return True\n",
    pick("test_short_native_writes_reconstruct_the_complete_file"),
    "After one positive7-byte short write, returning early publishes truncated bytes; exact complete new bytes check must fail.")
positive = pick("test_complete_authenticated_replacement_has_ordered_barriers_and_preserves_old_inode")
describe("AW03-file-barrier", "_perform_write_at", "    _w_fsync(fd)\n",
    "    # AW03: deliberately omit the new-file barrier.\n", positive,
    "Exact real event order requires file-sync before close/newlink; missing event must cause assertion failure.")
describe("AW04-previous-barrier", "_perform_write_at",
    "    _w_fsync(parent)\n    attempt.barrier = \"PREVIOUS_FSYNC_RETURNED\"",
    "    # AW04: deliberately omit previous-directory barrier.\n    attempt.barrier = \"PREVIOUS_FSYNC_RETURNED\"",
    positive, "Original positive event order must detect absent first parent fsync before primary replacement.")
describe("AW05-primary-attempt-fact", "_perform_write_at",
    "    attempt.primary = \"ATTEMPTED_UNKNOWN\"\n",
    "    # AW05: deliberately omit pre-call attempted fact.\n",
    pick("test_replace_completed_then_raised_stays_unknown_without_rollback[", "[primary]"),
    "Actual primary replace then raised fault must still report ATTEMPTED_UNKNOWN; omitted pre-call fact leaves NOT_ATTEMPTED.")
link = '    _w_link("vault.tv1", name, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)\n'
bad_link = ('    try:\n    ' + link +
    '    except FileExistsError:\n'
    '        attempt.names[name] = _write_identity(_w_stat(name, dir_fd=parent, follow_symlinks=False))\n'
    '        raise\n')
describe("AW06-collision-ownership", "_link_write_previous", link, bad_link,
    pick("test_exclusive_collision_is_never_owned_even_with_matching_old_inode[", "[.vault.tv1.0123456789abcdef.prev.tmp-True]"),
    "Failed exclusive link does not own existing matching-old hardlink; fabricated ownership causes cleanup to remove foreign collision and original path/inode/data assertions fail.")
describe("AW07-commit-facts-cleanup", "_replace_complete_at",
    '    if attempt.cleanup_failed and attempt.reason == "OK":\n        attempt.reason = "STORAGE"\n',
    '    if attempt.cleanup_failed and attempt.reason == "OK":\n        attempt.reason = "STORAGE"\n'
    '        attempt.primary = "NOT_ATTEMPTED"\n        attempt.barrier = "NONE"\n',
    pick("test_every_stage_failure_retains_truthful_commit_facts_without_replay[", "[close:previous-REPLACE_RETURNED-REPLACE_RETURNED-PRIMARY_FSYNC_RETURNED]"),
    "Close-previous cleanup fault occurs after both returned replaces and final returned fsync; immutable commit facts must survive cleanup failure.")
historical = here / "history/source-epoch0001/filevault.py"
assert hashlib.sha256(historical.read_bytes()).hexdigest() == "b8110c1b01f93d455ee354da3150d0bd42be309952de6a5b83e7235f767969c7"
old_text = historical.read_bytes().decode("utf-8")
old_function = next(n for n in ast.parse(old_text).body if isinstance(n, ast.FunctionDef) and n.name == "_replace_complete_at")
assert old_function.end_lineno is not None
old_segment = "".join(old_text.splitlines(keepends=True)[old_function.lineno - 1:old_function.end_lineno])
describe("AW08-control-handler-regression", "_replace_complete_at", segment("_replace_complete_at"), old_segment,
    pick("test_control_from_errno_handler_survives_a_distinct_cleanup_control"),
    "Restore only exact historical b811 wrapper; original errno-getter KeyboardInterrupt must remain outward exact object despite cleanup SystemExit and remaining cleanup attempts.")
describe("AW09-owned-identity-cleanup", "_cleanup_write_at",
    "            if _write_identity(info) == identity:\n", "            if True:\n",
    pick("test_foreign_substitution_before_cleanup_identity_check_is_preserved"),
    "Skipped identity guard wrongly unlinks controlled foreign replacement; original cleanup/orphan/data-preservation assertions must fail.")
describe("AW10-registration-close", "_register_write_fd", "            _w_close(fd)\n",
    "            pass  # AW10: deliberately leave returned unregistered FD open.\n",
    pick("test_registration_failure_closes_unregistered_fd_once_but_leaves_unowned_name"),
    "Append MemoryError after actual returned fd must close exactly once; closed==registered and EBADF assertions detect omission.")
assert len(rows) == 10 and len({r["id"] for r in rows}) == 10
assert len({r["mutant_reconstructed_raw_sha256"] for r in rows}) == 10
output = {
    "status": "FINITE10_METADATA_PREPARATION_ONLY_NOT_RUNTIME_RELEASE_OR_MUTANT_SUCCESS",
    "source_sha256": hashlib.sha256(source_bytes).hexdigest(),
    "test_sha256": "ddadc7db2e8c1fb412204946e1d7dc11c9d301c17047cb8924760fa798e6ad88",
    "closed_union_packet_sha256": hashlib.sha256(packet_path.read_bytes()).hexdigest(),
    "original_plan_sha256": "2de67ff0deeea0da499dcf2794ae7e93a2bfe163a4ff4817f460111613e90129",
    "baseline_reruns_needed": 0,
    "proposed_environment_if_later_granted": "One fresh AMD64-B immutable b04f container at a time, original uid1000/HOME/default/no network/mount caps/tmpfs; one mutant one unchanged exact target ID per invocation. Root frame4 terminal and separate root release required first.",
    "valid_kill_rule": "Actual selected target call-phase functional FAIL with collected target exactly once, no setup/teardown/collection/import error credit; original test/source closure immutable except declared isolated mutant. Do not count source parse alone as kill.",
    "original_reader15_wholeAST_preserved_in_all_in_memory_mutants": True,
    "mutant_source_files_written": 0,
    "product_imports_test_collection_pytest_models_or_network": 0,
    "mutants": rows,
    "limits": "Ten bounded controls only, not exhaustive mutation/sameUID/powerloss/publicwriter proof. No donation of old suites; existing four-leg baseline receipts reused only for exact observed target/source/image/environment.",
}
path = here / "causal10-finite-metadata-01a16039.json"
assert not path.exists()
path.write_bytes((json.dumps(output, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                  "mutants_described": 10, "executed": 0, "source_mutant_files": 0}))
