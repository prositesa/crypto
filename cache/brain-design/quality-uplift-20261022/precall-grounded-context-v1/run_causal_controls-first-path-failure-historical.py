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
innerpath = here.parents[3] / "si-design/linux-vault-key-20261021/keyintake-v1/run_mutations_inner.py"
inner = innerpath.read_bytes().decode()
inner = inner.replace("trader_safebox/vault/vaultkey.py", "trader_harness/providers/context.py")
inner = inner.replace("trader_safebox.vault.vaultkey", "trader_harness.providers.context")
inner = inner.replace("tests/safebox/vault", "tests").replace("test_key_intake.py", "test_grounded_context.py")
inner = inner.replace("    rows.append(proof)", "    rows.append(proof)\n    print('CONTROL_FINISHED '+json.dumps(proof,sort_keys=True),flush=True)")
(folder / "run_mutations_inner.py").write_bytes(inner.encode())
shutil.copyfile(here / "pytest.ini", folder / "pytest.ini")
mutants = [{'id': 'PC01-request-alias', 'before': 'held_request = _copy_request(request)', 'after': 'held_request = request', 'tests': ['test_true_precall_owner_survives_caller_and_transport_mutation']}, {'id': 'PC02-pack-alias', 'before': 'held_pack = EvidencePack.model_validate(tree, strict=True)', 'after': 'held_pack = pack', 'tests': ['test_true_precall_owner_survives_caller_and_transport_mutation']}, {'id': 'PC03-outbound-alias', 'before': 'return "UNAVAILABLE", _copy_request(owner._request)', 'after': 'return "UNAVAILABLE", owner._request', 'tests': ['test_every_outbound_and_inspection_is_a_fresh_detached_value']}, {'id': 'PC04-market-as-fullpack', 'before': 'hashlib.sha256(pack_bytes(pack)).hexdigest()', 'after': 'pack.content_sha256()', 'tests': ['test_fullpack_hash_does_not_collapse_selfreview_into_market_hash']}, {'id': 'PC05-context-check-omission', 'before': '_checked_call(held_request.output_schema_id, held_request, held_pack, symbol)', 'after': 'pass', 'tests': ['test_invalid_context_refuses_before_any_parser_or_transport[role]']}, {'id': 'PC06-candidate-omission', 'before': 'if held_request.output_schema_id != OutputSchemaId.FORECAST.value and symbol is None:', 'after': 'if False:', 'tests': ['test_invalid_context_refuses_before_any_parser_or_transport[candidate_missing]']}, {'id': 'PC07-outbound-self-retained', 'before': 'code, answer = _outbound_closed(self)\n        except Exception:  # noqa: BLE001 -- Outer shell never exports foreign failures.\n            answer = None\n        finally:\n            del self', 'after': 'code, answer = _outbound_closed(self)\n        except Exception:  # noqa: BLE001 -- Outer shell never exports foreign failures.\n            answer = None\n        finally:\n            pass', 'tests': ['test_all_public_copy_failures_clear_owned_frames_and_keep_owner_usable[outbound_request-_copy_request]']}, {'id': 'PC08-inspection-self-retained', 'before': 'code, answer = _inspection_closed(self)\n        except Exception:  # noqa: BLE001 -- Same lifetime boundary for inspection.\n            answer = None\n        finally:\n            del self', 'after': 'code, answer = _inspection_closed(self)\n        except Exception:  # noqa: BLE001 -- Same lifetime boundary for inspection.\n            answer = None\n        finally:\n            pass', 'tests': ['test_all_public_copy_failures_clear_owned_frames_and_keep_owner_usable[inspection-replace]']}, {'id': 'PC09-factory-input-retained', 'before': 'del bound_provider, request, pack, mode, symbol, policy', 'after': 'pass', 'tests': ['test_invalid_context_refuses_before_any_parser_or_transport[role]']}, {'id': 'PC10-validation-self-retained', 'before': 'del self, result', 'after': 'del result', 'tests': ['test_supplied_result_cannot_rebind_original_context[model-other-model-IDENTITY]']}]
baseline = sorted({test for row in mutants for test in row["tests"]})
(folder / "plan.json").write_bytes((json.dumps({"baseline_tests": baseline, "mutants": mutants}, indent=2) + "\n").encode())
image = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
argv = ["docker", "run", "--rm", "--pull=never", "--name", "precall-grounded-context-mutants-" + uuid.uuid4().hex[:12],
        "--label", "codex.task=precall-grounded-context-mutants-01a16039", "--platform", "linux/amd64",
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
