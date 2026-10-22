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
folder = here / "mutation-run0001"
folder.mkdir()
source = folder / "source"
shutil.copytree(here / "source", source)
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
pins = {p.relative_to(source).as_posix(): sha(p) for p in sorted(source.rglob("*")) if p.is_file()}
(folder / "pins.json").write_bytes((json.dumps(pins, indent=2) + "\n").encode())
innerpath = here.parents[2] / "si-design/linux-vault-key-20261021/keyintake-v1/run_mutations_inner.py"
inner = innerpath.read_bytes().decode()
inner = inner.replace("trader_safebox/vault/vaultkey.py", "trader_harness/providers/grounding.py")
inner = inner.replace("trader_safebox.vault.vaultkey", "trader_harness.providers.grounding")
inner = inner.replace("tests/safebox/vault", "tests").replace("test_key_intake.py", "test_grounded_transport.py")
inner = inner.replace("    rows.append(proof)", "    rows.append(proof)\n    print('CONTROL_FINISHED '+json.dumps(proof,sort_keys=True),flush=True)")
(folder / "run_mutations_inner.py").write_bytes(inner.encode())
shutil.copyfile(here / "pytest.ini", folder / "pytest.ini")
mutants = [{'id': 'G01-no-real-B2-parse', 'before': 'parsed = parse_output(\n                                    held_result.output_json,\n                                    held_request.output_schema_id,\n                                    held_request,\n                                    held_pack,\n                                    mode=mode,\n                                    symbol=symbol,\n                                    policy=held_policy,\n                                )', 'after': 'parsed = Parsed(OutputSchemaId.FORECAST, None)', 'tests': ['test_b1_ok_does_not_mean_b2_valid[{}-PROV.INVALID_OUTPUT]']}, {'id': 'G02-provider-rebind', 'before': 'held_result.provider_id is bound_provider', 'after': 'True', 'tests': ['test_identity_checked_before_parser[provider_id-codex_cli]']}, {'id': 'G03-B1-validation-bypass', 'before': 'held_request, held_result = _request(request), _result(result)', 'after': 'held_request, held_result = _request(request), result', 'tests': ['test_full_b1_revalidation_precedes_parser[output_sha256-0000000000000000000000000000000000000000000000000000000000000000]']}, {'id': 'G04-nested-pack-revalidation-bypass', 'before': 'held_pack = EvidencePack.model_validate(tree, strict=True)', 'after': 'held_pack = pack', 'tests': ['test_actual_mutated_nested_pack_refuses_before_parse[value0]']}, {'id': 'G05-emitted-serialization-warning', 'before': 'tree = pack.model_dump(mode="python", warnings="error")', 'after': 'tree = pack.model_dump(mode="python", warnings=True)', 'tests': ['test_actual_mutated_nested_pack_refuses_before_parse[PUBLIC_SYNTHETIC_GROUNDING_CANARY_01a16039]']}, {'id': 'G06-required-candidate-bypass', 'before': 'held_request.output_schema_id == OutputSchemaId.FORECAST.value\n                        or symbol is not None', 'after': 'True', 'tests': ['test_nonforecast_requires_explicit_candidate[brain.advisor.v1]']}, {'id': 'G07-deadline-bypass', 'before': 'if held_result.received_utc_ns <= held_request.deadline_utc_ns:', 'after': 'if True:', 'tests': ['test_held_deadline_is_not_extended[201]']}, {'id': 'G08-owned-pack-retention', 'before': '        held_request = held_result = held_pack = held_policy = tree = parsed = None', 'after': '        held_request = held_result = held_policy = tree = parsed = None', 'tests': ['test_original_context_errors_are_closed_caller_errors[pack]']}, {'id': 'G09-foreign-context', 'before': 'except Exception as error:  # noqa: BLE001 -- No foreign text, warnings or context escape.\n        answer = None', 'after': 'except Exception as error:\n        raise GroundingContractError("UNAVAILABLE")', 'tests': ['test_parser_foreign_error_has_fixed_context_and_cleared_own_refs[RuntimeError-UNAVAILABLE]']}, {'id': 'G10-candidate-substitution', 'before': 'symbol=symbol,', 'after': 'symbol=None,', 'tests': ['test_nonforecast_requires_explicit_candidate[brain.decision.v1]']}]
baseline = sorted({test for row in mutants for test in row["tests"]})
(folder / "plan.json").write_bytes((json.dumps({"baseline_tests": baseline, "mutants": mutants}, indent=2) + "\n").encode())
image = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
argv = ["docker", "run", "--rm", "--pull=never", "--name", "grounded-transport-mutants-" + uuid.uuid4().hex[:12],
        "--label", "codex.task=grounded-transport-mutants-01a16039", "--platform", "linux/amd64",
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
