"""Thirteen causal composition controls; fresh final source and functional FAIL required."""
import base64
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time
import uuid

here = Path(__file__).resolve().parent
folder = here / "mutation-run0001"
folder.mkdir()
source = folder / "source"
shutil.copytree(here / "source", source)
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
pins = {p.relative_to(source).as_posix(): sha(p) for p in sorted(source.rglob("*")) if p.is_file()}
(folder / "pins.json").write_text(json.dumps(pins, indent=2) + "\n", encoding="utf-8")
inner = (here.parent / "keyintake-v1/run_mutations_inner.py").read_text(encoding="utf-8")
inner = inner.replace("vaultkey", "composition").replace("test_key_intake", "test_composition")
(folder / "run_mutations_inner.py").write_bytes(inner.encode("utf-8"))
shutil.copyfile(here / "pytest.ini", folder / "pytest.ini")
mutants = [{'id': 'C01-no-index-validation', 'before': 'index = _codec.decode_index(payload, expected_namespace=expected_namespace)', 'after': 'index = _codec.make_index("trader", ())', 'tests': ['test_authenticated_bad_index_is_corrupt_without_entry_open[not JSON]']}, {'id': 'C02-namespace-default', 'before': 'index = _codec.decode_index(payload, expected_namespace=expected_namespace)', 'after': 'index = _codec.decode_index(payload, expected_namespace="trader")', 'tests': ['test_expected_namespace_only_after_successful_auth[other-VaultFileCorruptError]']}, {'id': 'C03-parser-precedence', 'before': 'header, payload, selected = _envelope.open_payload(data, candidates)', 'after': 'if not _namespace(expected_namespace):\n            _name_refusal()\n        header, payload, selected = _envelope.open_payload(data, candidates)', 'tests': ['test_parser_key_auth_precede_even_invalid_namespace[short-VaultFileCorruptError]']}, {'id': 'C04-metadata-before-nonce', 'before': 'if _uint64(created_utc_ns) and _uint64(updated_utc_ns):', 'after': 'if True:', 'tests': ['test_invalid_explicit_time_never_reaches_nonce_or_value_seal[-1-created]']}, {'id': 'C05-physical-encode-bypass', 'before': 'payload = _codec.encode_index(held_index)', 'after': 'payload = b"{}"', 'tests': ['test_file_validation_and_budget_refuse_before_nonce[index-overbudget]']}, {'id': 'C06-private-value-on-index-open', 'before': 'index = _codec.decode_index(payload, expected_namespace=expected_namespace)', 'after': 'index = _codec.decode_index(payload, expected_namespace=expected_namespace)\n        if index.entries:\n            item = index.entries[0]\n            _entry.open_value(selected, index.namespace, item.name, _entry.SealedValue(item.nonce, item.sealed))', 'tests': ['test_index_open_calls_auth_before_decode_and_never_opens_private_value']}, {'id': 'C07-stored-name-routing', 'before': 'result = _entry.open_value(held_keys, namespace, fields[0], sealed)', 'after': 'result = _entry.open_value(held_keys, namespace, "beta", sealed)', 'tests': ['test_full_index_and_explicit_entry_record_roundtrip']}, {'id': 'C08-stage-reason-forgery', 'before': 'return _REASONS.get(stage, {}).get(type(error), "UNAVAILABLE")', 'after': 'return _REASONS["FILE_OPEN"].get(type(error), "UNAVAILABLE")', 'tests': ['test_stage_closed_error_table_and_wrapper_own_local_privacy[VaultFormatError-decode]']}, {'id': 'C09-own-payload-retention', 'before': '        header = payload = selected = index = None', 'after': '        header = selected = index = None', 'tests': ['test_expected_namespace_only_after_successful_auth[other-VaultFileCorruptError]']}, {'id': 'C10-foreign-context', 'before': 'except Exception as error:  # noqa: BLE001 -- No opaque data or foreign context escapes.\n        reason = _failure(stage, error)', 'after': 'except Exception as error:  # Unsafe test mutant raises inside foreign handler.\n        raise VaultFileCorruptError', 'tests': ['test_parser_key_auth_precede_even_invalid_namespace[short-VaultFileCorruptError]']}, {'id': 'C11-selected-key-identity', 'before': 'result = header, index, selected', 'after': 'result = header, index, candidates[0]', 'tests': ['test_independent_literal_file_golden_and_selected_key_identity']}, {'id': 'C12-explicit-timestamps', 'before': 'created_utc_ns=created_utc_ns,', 'after': 'created_utc_ns=updated_utc_ns,', 'tests': ['test_full_index_and_explicit_entry_record_roundtrip']}, {'id': 'C13-caller-secret-consumption', 'before': 'stage = "RECORD_FACTORY"', 'after': 'stage = "RECORD_FACTORY"\n                value.wipe()', 'tests': ['test_full_index_and_explicit_entry_record_roundtrip']}]

baseline = sorted({test for row in mutants for test in row["tests"]})
(folder / "plan.json").write_text(json.dumps({"baseline_tests": baseline, "mutants": mutants}, indent=2) + "\n", encoding="utf-8")
image = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
argv = ["docker", "run", "--rm", "--pull=never", "--name", "si3-composition-mutants-" + uuid.uuid4().hex[:12],
        "--label", "codex.task=si3-composition-mutants-01a16039", "--platform", "linux/amd64",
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
(folder / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(folder / "receipt.json"), "sha256": sha(folder / "receipt.json"),
                  "exit": done.returncode, "rows": len(receipt.get("proof", {}).get("rows", []))}), flush=True)
raise SystemExit(done.returncode)
