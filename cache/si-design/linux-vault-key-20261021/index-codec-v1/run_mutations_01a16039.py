"""Thirteen causal index controls; fresh imported source and functional FAIL required."""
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
inner = inner.replace("vaultkey", "index_codec").replace("test_key_intake", "test_index_codec")
(folder / "run_mutations_inner.py").write_bytes(inner.encode("utf-8"))
shutil.copyfile(here / "pytest.ini", folder / "pytest.ini")
mutants = [{'id': 'I01-physical-budget', 'before': 'if expected <= _MAX_JSON_BYTES:', 'after': 'if True:', 'tests': ['test_exact_overbudget_rejected_before_any_base64_or_json_output[one-over]']}, {'id': 'I02-native-bool', 'before': 'return type(value) is int and 0 <= value <= _UINT64_MAX', 'after': 'return isinstance(value, int) and 0 <= value <= _UINT64_MAX', 'tests': ['test_timestamp_native_domain[True-created_utc_ns]']}, {'id': 'I03-canonical-roundtrip', 'before': 'if canonical == data:', 'after': 'if True:', 'tests': ['test_noncanonical_bytes_never_silently_normalized[ {"entries":[],"namespace":"trader","schema":1}]']}, {'id': 'I04-namespace-context', 'before': 'if model is not None and model.namespace == expected_namespace:', 'after': 'if model is not None:', 'tests': ['test_expected_namespace_mismatch_is_corrupt_and_not_key_routing']}, {'id': 'I05-array-sort', 'before': 'captured.sort(key=lambda fields: fields[0])', 'after': 'pass', 'tests': ['test_name_sorted_tuple_and_entry_count_boundary[512]']}, {'id': 'I06-native-buffer', 'before': 'and type(nonce) is bytes', 'after': 'and isinstance(nonce, bytes)', 'tests': ['test_native_guards_before_any_overridden_protocol']}, {'id': 'I07-encoded-size-predecode', 'before': 'and len(value) <= _b64_size(maximum)', 'after': 'and True', 'tests': ['test_one_over_sealed_decoded_size_and_encoded_length_before_allocation']}, {'id': 'I08-graph-depth', 'before': 'if _depth_ok(text):', 'after': 'if True:', 'tests': ['test_input_byte_and_graph_depth_caps_precede_json_parser[depth4]']}, {'id': 'I09-preparse-byte-budget', 'before': 'if namespace_valid and type(data) is bytes and len(data) <= _MAX_JSON_BYTES:', 'after': 'if namespace_valid and type(data) is bytes:', 'tests': ['test_input_byte_and_graph_depth_caps_precede_json_parser[bytes]']}, {'id': 'I10-entry-count', 'before': '_MAX_ENTRIES = 512', 'after': '_MAX_ENTRIES = 513', 'tests': ['test_513_entries_refuse_without_binary_encoding']}, {'id': 'I11-duplicate-hook', 'before': 'if len(result) != len(pairs):', 'after': 'if False:', 'tests': ['test_closed_parser_hook_refusal_drops_own_payloads[pairs]']}, {'id': 'I12-captured-model-snapshot', 'before': 'records = tuple(_EntryRecord(*fields) for fields in captured)', 'after': 'records = entries', 'tests': ['test_make_index_snapshots_original_records']}, {'id': 'I13-foreign-context', 'before': 'except Exception:  # noqa: BLE001 -- Drop foreign parse/base64/validation context first.\n        result = None', 'after': 'except Exception:  # Unsafe test mutant retains parser context.\n        raise VaultFileCorruptError', 'tests': ['test_foreign_errors_never_escape_text_context_or_own_raw_refs[parser]']}]

baseline = sorted({test for row in mutants for test in row["tests"]})
(folder / "plan.json").write_text(json.dumps({"baseline_tests": baseline, "mutants": mutants}, indent=2) + "\n", encoding="utf-8")
image = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
argv = ["docker", "run", "--rm", "--pull=never", "--name", "si3-index-codec-mutants-" + uuid.uuid4().hex[:12],
        "--label", "codex.task=si3-index-codec-mutants-01a16039", "--platform", "linux/amd64",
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
