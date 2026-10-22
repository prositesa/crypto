"""Completed actual normal-CLI RED audit, read/hash only, no tests or imports."""
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
assert ROOT.name=="CRYPTO"
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())
git=lambda *args:subprocess.check_output(["git","--no-optional-locks","-c","core.fsmonitor=false",*args],cwd=ROOT).decode().strip()
fp=HERE/"actual-focus-before-root-v1.json"
hp=HERE/"actual-focus-host-result-root-v1.json"
assert sha(fp)=="69b1c6dbd461662b091672fbcae65c62cb967c65cb9ad94db257ff7ece0fbaab"
assert sha(hp)=="2fc7a56d71d7600d6133e81135da69c794624214a6576e8df7ff54ae946083c2"
freeze,host=read(fp),read(hp)
assert host["exit"]==1 and host["actual982_SAME2_inventory983_hashonly_HEAD_origin_status_exact"] is True
assert host["freeze_sha256"]==sha(fp) and host["command"]==freeze["command"]
pins=freeze["expected982_pins"]
assert len(pins)==982 and len(freeze["same2_pins"])==2 and set(freeze["hash_only_extras"])=={".claude/settings.local.json"}
observe=HERE.parent/"native-configured-binding-v1/observe_whole_freeze_v1.py"
assert sha(observe)=="e8f7f1071444916de33f7ce55385b8cd4d8aee08d58003f7d21cf2b090834a9e"
inventory=runpy.run_path(str(observe),run_name="metadata_only")["inventory"]
packet=read(HERE/"source-static-packet-v4.json")
def stable():
 assert all(sha(ROOT/rel)==h for rel,h in pins.items())
 assert all(sha(Path(rel))==h for rel,h in freeze["same2_pins"].items())
 assert all(sha(ROOT/rel)==h for rel,h in freeze["hash_only_extras"].items())
 assert inventory()==set(pins)|set(freeze["hash_only_extras"]) and len(inventory())==983
 assert set(git("ls-files","--cached","--others","--exclude-standard").splitlines())==set(pins)
 assert git("rev-parse","HEAD")==git("rev-parse","origin/main")==freeze["head"]=="a3cf3b65068f86a8d352a6d879b891689037ac68"
 assert git("branch","--show-current")=="main" and git("status","--porcelain")==freeze["status"]
 assert set(git("diff","--name-only").splitlines())==set(packet["preimage_pins"])
 assert not git("diff","--cached","--name-only")
stable()
for rel,h in freeze["source_review_and_plan_pins"].items():assert sha(HERE/rel)==h
assert sha(HERE/"source-static-independent-peer-r11-v1.json")=="ed5b3deca3df20a0d771f742e07876bdfc38f99d1c29024d12d93e6707fee2bd"
assert sha(HERE/"source-static-packet-v4.json")=="9a8b3acee6141dbc11e20866baa6a4c7df82b20aa3d9ea531b8ff372365d4de9"
for rel,h in packet["candidate_pins"].items():assert sha(ROOT/rel)==sha(HERE/packet["source"]/rel)==pins[rel]==h
for rel,h in packet["preimage_pins"].items():assert sha(HERE/"preimages"/rel)==h
assert sha(ROOT/"scripts/linux_ledger.json")==freeze["ledger_sha256"]=="0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa"
assert sha(ROOT/"scripts/linux_gate.py")=="314d7a54d0ac41793e4ded2a8e54b7527b389dfec9262c6a77f9f51da75fc4b8"
assert freeze["image"]=="sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
run=ROOT/".cache/linux-gate/R11-FUNDING-KNOWLEDGE-FOCUS-B/run-0001"
rawpath=run/"pytest-B.log"
raw=rawpath.read_text(encoding="utf-8")
payloads=[json.loads(line.split(" ",1)[1]) for line in raw.splitlines() if line.startswith("LINUX-GATE-RESULT ")]
assert len(payloads)==1
result=payloads[0];summary=read(run/"summary.json")
for key,value in result.items():assert summary[key]==value
assert summary["head"]==freeze["head"] and summary["label"]==freeze["label"]=="R11-FUNDING-KNOWLEDGE-FOCUS-B"
assert summary["verdict"]=="RED"
failed="tests/unit/binance_read/test_scope_law.py::test_the_package_imports_nothing_outside_its_allow_list[client.py]"
assert summary["findings"]==["step pytest-B failed with exit 1","failed: "+failed]
assert result["python"]=="3.14.8" and result["machine"]=="x86_64"
steps=result["steps"]
assert set(steps)=={"snapshot","install","pytest-B"} and steps["snapshot"]["exit"]==steps["install"]["exit"]==0 and steps["pytest-B"]["exit"]==1
assert steps["snapshot"]["files"]==983 and steps["snapshot"]["skipped"]==0
report=steps["pytest-B"]["report"]
assert report["exit_status"]==1 and report["outcomes"]=={"failed":1,"passed":3368} and report["deselected"]==0 and report["skips"]=={}
assert len(report["failures"])==1
failure=report["failures"][0]
assert failure["id"]==failed and failure["kind"]=="failed" and failure["fingerprint"]=="c6112fc080ba5aa10c33ecfd5d2936fe1e7fbedd9d6fb75e7b607b2c1f57fd8c"
elines=[line for line in raw.splitlines() if line.startswith("E ")]
assert elines==failure["lines"] and len(elines)==1
assert hashlib.sha256("\n".join(elines).encode("utf-8",errors="backslashreplace")).hexdigest()==failure["fingerprint"]
assert "hashlib" in elines[0] and "Extra items in the left set:" in raw
passed=re.findall(r"^(tests/[^\r\n]+?::[^\r\n]+?) PASSED\s+\[\s*\d+%\]",raw,re.MULTILINE)
failedvv=re.findall(r"^(tests/[^\r\n]+?::[^\r\n]+?) FAILED\s+\[\s*\d+%\]",raw,re.MULTILINE)
assert len(passed)==len(set(passed))==3368 and failedvv==[failed] and failed not in passed
assert not re.findall(r"^tests/.+? (?:ERROR|SKIPPED|XFAILED|XPASSED)\s+\[",raw,re.MULTILINE)
allids=passed+failedvv
counts=Counter(n.split("::",1)[0] for n in allids)
assert len(allids)==len(set(allids))==3369 and len(counts)==52
newmodules={"tests/contract/transport/test_response_observation.py":12,"tests/unit/binance_market/test_funding_history_observation.py":28}
assert all(counts[p]==n and sum(v.startswith(p+"::") for v in passed)==n for p,n in newmodules.items())
assert "collecting ... collected 3369 items" in raw and "1 failed, 3368 passed" in raw
assert "rootdir: /work" in raw and "configfile: pyproject.toml" in raw and "pytest-9.1.1" in raw and "hypothesis-6.168.5" in raw
command=freeze["command"]
assert command[:9]==["C:/Python314/python.exe","-I","scripts/linux_gate.py","pytest","--leg","B","--label",freeze["label"],"--"]
extra=command[9:]
assert extra[:2]==["-vv","--tb=line"]
expected_pytest="===== pytest-B: /opt/venv/bin/python -m pytest -p scripts.linux_gate --linux-gate-report /scratch/report-pytest-B.json --basetemp=/scratch/basetemp --continue-on-collection-errors -o verbosity_assertions=2 -q "+" ".join(extra)
headers=[line for line in raw.splitlines() if line.startswith("===== ")]
assert headers==["===== snapshot","===== install: /opt/venv/bin/python -m pip install --isolated --no-index --no-deps --no-build-isolation --disable-pip-version-check --quiet -e /work",expected_pytest]
hoststdout=(HERE/"actual-focus-host.stdout.txt").read_text(encoding="utf-8")
assert (HERE/"actual-focus-host.stderr.txt").read_bytes()==b""
assert [json.loads(line.split(" ",1)[1]) for line in hoststdout.splitlines() if line.startswith("LINUX-GATE-RESULT ")]==payloads
assert "RED R11-FUNDING-KNOWLEDGE-FOCUS-B" in hoststdout
law=ROOT/"tests/unit/binance_read/test_scope_law.py"
lawtree=ast.parse(law.read_bytes())
allow=next(n for n in lawtree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="ALLOWED_IMPORT_ROOTS" for t in n.targets))
allowtext=ast.unparse(allow.value)
assert "hashlib" not in allowtext
clienttree=ast.parse((ROOT/"src/trader/adapters/binance/client.py").read_bytes())
assert any(isinstance(n,ast.ImportFrom) and n.module=="hashlib" and [a.name for a in n.names]==["sha256"] for n in clienttree.body)
stable()
out={"status":"INDEPENDENT_COMPLETED_ACTUAL_FACTS9_FOCUS_RED_AUDIT_CLOSED","reviewer":"r11_feasibility / SAME root claim / 01a16039","actual_focused_pass":False,"actual3369_observed":True,"observed_passed":3368,"observed_failed":1,"observed_module_count":52,"observed_module_counts":dict(counts),"observed_successful_unique_vv_IDs":passed,"observed_failed_vv_IDs":failedvv,"NEW40_actual_passed_by_vv12plus28":newmodules,"sole_failure":failure,"failure_Eline_full_fingerprint_recomputed":True,"freeze_sha256":sha(fp),"host_sha256":sha(hp),"actual982_SAME2_inventory983_hashonly_HEAD_origin_status_exact_before_after":True,"actual_candidate9_and_retained_preimages_exact":True,"source_static_peer_sha256":sha(HERE/"source-static-independent-peer-r11-v1.json"),"original_normal_runner_and_ledger_unchanged":True,"normal_hook_evidence_limit":"Original PytestRecorder passed counts are call reports; setup/teardown failures would be error. Final report has exactly one CALL failure and zero setup/teardown errors/collection/skips/deselect. It does not retain a full successful3phaseIDmap, so no such map is invented.","original_config_conftest":"Full actual tests/conftest.py and pyproject bytes pinned in normal983 snapshot; /work root and canonical config observed. No stub/projection, --maxfail or reporter substitution.","image_evidence":"Root driver checked normal tag ID and pinned exact original image in freeze. Normal focus summary does not independently attest daemon image ID/UID/env; no additional attestation is inferred.","gate_result":"RED, not component acceptance; NEW40 successful cases do not erase the failing original package allow-list check.","raw_pins":{"pytest-B.log":sha(rawpath),"summary.json":sha(run/"summary.json"),"host.stdout":sha(HERE/"actual-focus-host.stdout.txt"),"host.stderr":sha(HERE/"actual-focus-host.stderr.txt")},"source_finding":{"path":"src/trader/adapters/binance/client.py","new_import":"from hashlib import sha256","existing_policy_test":"tests/unit/binance_read/test_scope_law.py","policy_sha256":sha(law),"explanation":"Exact original ALLOWED_IMPORT_ROOTS lacks hashlib. No scanner, allow-list, method or product limit was changed by this audit; root must decide/review any necessary scope amendment after dual RED closure."},"bounded_facts_only_native_clock_coordinate_UTC_current_authority_unresolved":True,"whole_or_full_R11_acceptance":False,"no_test_import_runtime_source_HF_SAME2_git_sync_or_policy_changes_by_reviewer":True}
target=HERE/"actual-focus-RED-independent-completed-peer-r11-v1.json"
assert not target.exists();target.write_bytes((json.dumps(out,indent=2)+"\n").encode())
print(json.dumps({"output":str(target),"sha256":sha(target),"status":out["status"],"passed":3368,"failed":1,"NEW40passed":True,"source_freeze_exact":True}))
