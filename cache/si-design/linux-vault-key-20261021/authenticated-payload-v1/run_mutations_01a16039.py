"""Eight causal opaque-envelope mutants, fresh imports and independent controls."""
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
inner = inner.replace("vaultkey", "envelope").replace("test_key_intake", "test_authenticated_payload")
(folder / "run_mutations_inner.py").write_bytes(inner.encode("utf-8"))
shutil.copyfile(here / "pytest.ini", folder / "pytest.ini")
mutants = [{'id': 'E01-seal-AAD', 'before': 'subkeys.index.encrypt(nonce, payload, header)', 'after': 'subkeys.index.encrypt(nonce, payload, b"")', 'tests': ['test_independent_fixed_offset_header_and_ciphertext_golden']}, {'id': 'E02-open-AAD', 'before': 'aad, body = data[:HEADER_BYTES], data[HEADER_BYTES:]', 'after': 'aad, body = data[:HEADER_BYTES - 1], data[HEADER_BYTES:]', 'tests': ['test_independent_fixed_offset_header_and_ciphertext_golden']}, {'id': 'E03-authentication-bypass', 'before': 'plaintext = candidate.index.decrypt(header.nonce, body, aad)', 'after': 'plaintext = body[:-_TAG_BYTES]', 'tests': ['test_all_bits_of_generation_time_nonce_body_authenticate[32-40]']}, {'id': 'E04-physical-tag-cap', 'before': 'len(payload) <= MAX_FILE_BYTES - HEADER_BYTES - _TAG_BYTES', 'after': 'len(payload) <= MAX_FILE_BYTES - HEADER_BYTES', 'tests': ['test_documented_physical_mib_limit_includes_header_and_tag_before_nonce']}, {'id': 'E05-header-nonce', 'before': 'now_ns,\n                    nonce,\n                    body_len,', 'after': 'now_ns,\n                    bytes(_NONCE_BYTES),\n                    body_len,', 'tests': ['test_independent_fixed_offset_header_and_ciphertext_golden']}, {'id': 'E06-key-id-routing', 'before': 'if candidate.key_id == header.key_id:', 'after': 'if True:', 'tests': ['test_empty_candidates_missing_unmatched_id_wrong_and_neither_authenticates_a_cause']}, {'id': 'E07-foreign-context', 'before': 'except Exception:  # noqa: BLE001 -- Refuse foreign callback/crypto text without context.\n        result = None', 'after': 'except Exception:  # Unsafe regression: raise inside foreign handler.\n        raise VaultUnavailableError("vault payload seal refused")', 'tests': ['test_success_calls_nonce_once_and_callback_error_loses_text_and_context']}, {'id': 'E08-nonce-source-once', 'before': 'nonce = nonce_source(_NONCE_BYTES)', 'after': 'nonce = nonce_source(_NONCE_BYTES)\n            nonce = nonce_source(_NONCE_BYTES)', 'tests': ['test_success_calls_nonce_once_and_callback_error_loses_text_and_context']}]

baseline = sorted({test for row in mutants for test in row["tests"]})
(folder / "plan.json").write_text(json.dumps({"baseline_tests": baseline, "mutants": mutants}, indent=2) + "\n", encoding="utf-8")
image = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
argv = ["docker", "run", "--rm", "--pull=never", "--name", "si3-opaque-envelope-mutants-" + uuid.uuid4().hex[:12],
        "--label", "codex.task=si3-opaque-envelope-mutants-01a16039", "--platform", "linux/amd64",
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
