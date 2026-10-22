"""Fresh isolated functional controls of the final fake-only dispatch seam."""
import base64
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time
import uuid

here = Path(__file__).resolve().parent
folder = here / "mutation-run0002"
folder.mkdir()
source = folder / "source"
shutil.copytree(here / "source", source)
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
pins = {p.relative_to(source).as_posix(): sha(p) for p in sorted(source.rglob("*")) if p.is_file()}
(folder / "pins.json").write_bytes((json.dumps(pins, indent=2) + "\n").encode())
innerpath = here.parents[2] / "si-design/linux-vault-key-20261021/keyintake-v1/run_mutations_inner.py"
inner = innerpath.read_bytes().decode()
inner = inner.replace("trader_safebox/vault/vaultkey.py", "trader_domain/brain_calibration_cohort.py")
inner = inner.replace("trader_safebox.vault.vaultkey", "trader_domain.brain_calibration_cohort")
inner = inner.replace("tests/safebox/vault", "tests").replace("test_key_intake.py", "unit/brain/test_calibration_cohort.py")
inner = inner.replace("    rows.append(proof)", "    rows.append(proof)\n    print('CONTROL_FINISHED '+json.dumps(proof,sort_keys=True),flush=True)")
(folder / "run_mutations_inner.py").write_bytes(inner.encode())
shutil.copyfile(here / "pytest.ini", folder / "pytest.ini")
mutants = [{'id': 'J01-timing-promotion', 'before': '_BASE = frozenset({"TIMING_UNQUALIFIED", "CLI_MAJOR_UNQUALIFIED"})', 'after': '_BASE = frozenset({"CLI_MAJOR_UNQUALIFIED"})', 'tests': ['test_every_original_time_axis_is_unqualified_even_aligned_and_aftercut']}, {'id': 'J02-CLI-qualification', 'before': '_BASE = frozenset({"TIMING_UNQUALIFIED", "CLI_MAJOR_UNQUALIFIED"})', 'after': '_BASE = frozenset({"TIMING_UNQUALIFIED"})', 'tests': ['test_generic_recorded_version_is_never_qualified_major[0]']}, {'id': 'J03-filter-before-conflict', 'before': 'if logical is not None:', 'after': 'if logical is not None and "AFTER_CUTOFF" not in ref.flags:', 'tests': ['test_label_kind_conflict_before_kind_and_cutoff_filters']}, {'id': 'J04-900-flag-erasure', 'before': 'if cell.horizon_s not in (_H1, _H4):', 'after': 'if False:', 'tests': ['test_900_has_no_forecast_or_climatology_substitution']}, {'id': 'J05-first-pack-variant', 'before': 'lookup[key] = (*lookup.get(key, ()), pack)', 'after': 'lookup[key] = (pack,)', 'tests': ['test_all_same_market_full_pack_variants_are_preserved_under_permutation']}, {'id': 'J06-wrong-accepted-attempt', 'before': 'group = groups.get(record.request_id)', 'after': 'group = next((other for key, other in groups.items() if key != record.request_id), None)', 'tests': ['test_actual_prediction_selects_accepted_repair_attempt_only']}, {'id': 'J07-orphan-drop', 'before': 'else "ORPHAN_LABEL"', 'after': 'else "NON_PREDICTION_LABEL"', 'tests': ['test_orphan_technical_attempts_and_conflicting_labels_stay_visible']}, {'id': 'J08-call-message-retention', 'before': '("cli_version", record.result.cli_version),', 'after': '("cli_version", record.result.cli_version),\n                        ("check_message", record.check_message),', 'tests': ['test_report_never_retains_call_output_or_check_message']}, {'id': 'J09-partial-chain-salvage', 'before': 'entries = verify_chain(lines)', 'after': 'entries = verify_chain(lines[:1])', 'tests': ['test_full_chain_refused_before_any_cutoff_salvage[malformed-aftercut]']}, {'id': 'J10-foreign-chain-context', 'before': 'except ChainError as error:\n        code = "CHAIN"', 'after': 'except ChainError as error:\n        raise CohortContractError("CHAIN")', 'tests': ['test_full_chain_refused_before_any_cutoff_salvage[malformed-aftercut]']}, {'id': 'J11-uniform-missing-clim', 'before': 'if not packs:\n        work.flags.add("MISSING_PACK")\n        return', 'after': 'if not packs:\n        work.flags.add("MISSING_PACK")\n        work.facts.append(("climatology_counts", (1, 1, 1)))\n        return', 'tests': ['test_missing_climatology_never_gets_uniform_or_current_data[missing]']}, {'id': 'J12-owned-entry-retention', 'before': '        entries = held_cell = cutoff = head = None', 'after': '        held_cell = cutoff = head = None', 'tests': ['test_expected_head_and_empty_genesis_contract']}, {'id': 'J13-ambiguous-horizon-flag-drop', 'before': '_known_cell_flags(cell) | _flags(group.refs) | {"AMBIGUOUS_PREDICTION"}', 'after': '_BASE | _flags(group.refs) | {"AMBIGUOUS_PREDICTION"}', 'tests': ['test_known_cell_scope_flags_survive_ambiguous_prediction[declared0-UNSUPPORTED_FORECAST_HORIZON]']}, {'id': 'J14-ambiguous-target-flag-drop', 'before': '_known_cell_flags(cell) | _flags(group.refs) | {"AMBIGUOUS_PREDICTION"}', 'after': '_BASE | _flags(group.refs) | {"AMBIGUOUS_PREDICTION"}', 'tests': ['test_known_cell_scope_flags_survive_ambiguous_prediction[declared1-UNSUPPORTED_TARGET_VERSION]']}]
baseline = sorted({test for row in mutants for test in row["tests"]})
(folder / "plan.json").write_bytes((json.dumps({"baseline_tests": baseline, "mutants": mutants}, indent=2) + "\n").encode())
image = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
argv = ["docker", "run", "--rm", "--pull=never", "--name", "original-record-cohort-mutants-" + uuid.uuid4().hex[:12],
        "--label", "codex.task=original-record-cohort-mutants-01a16039", "--platform", "linux/amd64",
        "--network", "none", "--read-only", "--memory", "512m", "--user", "1000:1000",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--tmpfs", "/tmp:rw,exec,mode=1777,size=268435456",
        "--mount", "type=bind,source=" + str(source) + ",target=/prototype,readonly",
        "--mount", "type=bind,source=" + str(folder) + ",target=/control,readonly",
        "--entrypoint", "/opt/venv/bin/python", image, "-I", "-B", "/control/run_mutations_inner.py"]
started = time.monotonic()
done = subprocess.run(argv, capture_output=True, timeout=120, check=False)
(folder / "stdout.txt").write_bytes(done.stdout)
(folder / "stderr.txt").write_bytes(done.stderr)
receipt = {"command": argv, "image": image, "exit": done.returncode,
           "seconds": round(time.monotonic() - started, 3), "source_before": pins,
           "stdout_sha256": sha(folder / "stdout.txt"), "stderr_sha256": sha(folder / "stderr.txt"),
           "network": "none", "account_mounts": False, "root_repo_mount": False,
           "raw_hash_semantics": "literal subprocess bytes and decoded literal per-child byte streams"}
for line in done.stdout.decode("ascii", errors="backslashreplace").splitlines():
    if line.startswith("INTAKE_MUTATION_RESULT "):
        receipt["proof"] = json.loads(line.split(" ", 1)[1])
for row in receipt.get("proof", {}).get("rows", []):
    for stream in ("stdout", "stderr"):
        raw = base64.b64decode(row[stream + "_b64"], validate=True)
        assert hashlib.sha256(raw).hexdigest() == row[stream + "_sha256"]
        (folder / (row["id"] + "." + stream + ".txt")).write_bytes(raw)
after = {p.relative_to(source).as_posix(): sha(p) for p in source.rglob("*") if p.is_file()}
assert after == pins
receipt["source_after"] = after
(folder / "receipt.json").write_bytes((json.dumps(receipt, indent=2) + "\n").encode())
print(json.dumps({"receipt": str(folder / "receipt.json"), "sha256": sha(folder / "receipt.json"),
                  "exit": done.returncode, "rows": len(receipt.get("proof", {}).get("rows", []))}), flush=True)
raise SystemExit(done.returncode)
