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
inner = inner.replace("trader_safebox/vault/vaultkey.py", "trader_harness/providers/dispatch.py")
inner = inner.replace("trader_safebox.vault.vaultkey", "trader_harness.providers.dispatch")
inner = inner.replace("tests/safebox/vault", "tests").replace("test_key_intake.py", "test_provider_dispatch.py")
inner = inner.replace("    rows.append(proof)", "    rows.append(proof)\n    print('CONTROL_FINISHED '+json.dumps(proof,sort_keys=True),flush=True)")
(folder / "run_mutations_inner.py").write_bytes(inner.encode())
shutil.copyfile(here / "pytest.ini", folder / "pytest.ini")
mutants = [
    {"id": "D01-truthy-readiness", "before": "return type(value) is bool", "after": "return True", "tests": ["test_non_bool_readiness_never_delegates[1]"]},
    {"id": "D02-wrong-seat", "before": "provider = chain[0]", "after": "provider = chain[-1]", "tests": ["test_first_seat_missing_never_skips[both]"]},
    {"id": "D03-request-not-detached", "before": "prepared = _request(requests[provider])", "after": "prepared = requests[provider]", "tests": ["test_detached_selection_survives_caller_mutation"]},
    {"id": "D04-postcallback-identity-reread", "before": "and checked.account_id == expected_account", "after": "and checked.account_id == prepared.account_id", "tests": ["test_external_mutation_of_detached_request_cannot_rebind_identity_or_deadline"]},
    {"id": "D05-deadline-equality", "before": "if now < deadline:", "after": "if now <= deadline:", "tests": ["test_deadline_equality_is_already_closed[200]"]},
    {"id": "D06-b1-validation-bypass", "before": "checked = _result(offered)", "after": "checked = offered", "tests": ["test_result_revalidates_full_b1_invariants[output_sha256-" + "0" * 64 + "]"]},
    {"id": "D07-provider-rebind", "before": "checked.provider_id is provider", "after": "True", "tests": ["test_result_identity[provider_id-codex_cli]"]},
    {"id": "D08-chronology-bypass", "before": "if now <= checked.started_utc_ns <= checked.received_utc_ns <= deadline:", "after": "if True:", "tests": ["test_supplied_chronology_rejects_outside_window[100-201]"]},
    {"id": "D09-status-reference-retention", "before": "        method = offered = snapshot = None", "after": "        method = snapshot = None", "tests": ["test_status_strict_validation[installed-1-STATUS]"]},
    {"id": "D10-foreign-error-context", "before": "except Exception:  # noqa: BLE001 -- Refuse transport text and validation context safely.\n        result = None", "after": "except Exception:\n        raise ProviderContractError(code)", "tests": ["test_foreign_refusal_no_context_or_owned_locals[call]"]},
    {"id": "D11-status-provider-rebind", "before": "if snapshot.provider_id is provider:", "after": "if True:", "tests": ["test_status_strict_validation[provider_id-codex_cli-IDENTITY]"]},
    {"id": "D12-role-bypass", "before": "if prepared.role is role:", "after": "if True:", "tests": ["test_strict_request_refusal_precedes_external_call[role-BEAR]"]},
]
baseline = sorted({test for row in mutants for test in row["tests"]})
(folder / "plan.json").write_bytes((json.dumps({"baseline_tests": baseline, "mutants": mutants}, indent=2) + "\n").encode())
image = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
argv = ["docker", "run", "--rm", "--pull=never", "--name", "provider-dispatch-mutants-" + uuid.uuid4().hex[:12],
        "--label", "codex.task=provider-dispatch-mutants-01a16039", "--platform", "linux/amd64",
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
