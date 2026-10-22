"""Audit completed actual7 and disjoint prior442; no functional rerun/product imports."""
import ast
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
RUN = ROOT / ".cache/linux-gate/R11-FUNDING-ORACLE7/run-0001"
TARGET = "tests/unit/binance_market/test_coin_m_funding_history.py"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
dump = lambda n: ast.dump(n, include_attributes=False)
git = lambda *a: subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=ROOT).decode().strip()

freeze_path = HERE/"oracle7-before.json"
assert sha(freeze_path)=="ba1ef62a9fb2a130ae77a08d0d7ac01c6f2b3e2c77c6e3c42d0c4a6072f1db92"
freeze = load(freeze_path)
claim_path = HERE/"oracle-repair-published-claim.json"
assert sha(claim_path)==freeze["claim_sha256"]=="bdea3a6c57d0dbf0abb7fe713bd5f910db2b553be52edae6ba8b746a9c6d7080"
claim = load(claim_path)
assert freeze["head"]=="0450c65d7ea8b8b2951f94e18c13279eb9c0099a"
pins = freeze["pins"]
assert len(pins)==980 and freeze["expected_snapshot_files"]==981
assert freeze["only_test_oracle_changed"]==claim["repair_path"]==TARGET
assert freeze["shared_memory_pins"]==claim["shared_memory_pins"] and len(freeze["shared_memory_pins"])==2
assert pins["docs/HANDOFF.md"]==claim["postclaim_handoff_sha256"]
assert freeze["status_porcelain"]=="M "+TARGET
extra = freeze["ignored_extra_file_pins_hash_only_no_config_content"]
assert set(extra)=={".claude/settings.local.json"}
inventory_path = HERE.parent/"native-configured-binding-v1/observe_whole_freeze_v1.py"
assert sha(inventory_path)=="e8f7f1071444916de33f7ce55385b8cd4d8aee08d58003f7d21cf2b090834a9e"
inventory = runpy.run_path(str(inventory_path),run_name="metadata_inventory_only")["inventory"]
def stable():
    assert all(sha(ROOT/n)==d for n,d in pins.items())
    assert all(sha(Path(n))==d for n,d in freeze["shared_memory_pins"].items())
    assert all(sha(ROOT/n)==d for n,d in extra.items())
    assert inventory()==set(pins)|set(extra)
    assert set(git("ls-files").splitlines())==set(pins)
    assert git("rev-parse","HEAD")==git("rev-parse","origin/main")==freeze["head"]
    assert git("status","--porcelain")==freeze["status_porcelain"]
stable()
original_freeze_path = HERE/"actual15-adoption-and-freeze.json"
assert sha(original_freeze_path)=="ecee7d05ce6079970964ff168b4e1aa54fc8344887eff4955a63dec210ecfcbb"
original_pins = load(original_freeze_path)["actual_expected980_pins"]
assert set(original_pins)==set(pins)
assert {n for n in pins if pins[n]!=original_pins[n]}=={"docs/HANDOFF.md",TARGET}
assert claim["actual980_before_checkpoint"]==original_pins
assert all(pins[n]==d for n,d in claim["actual15_pins"].items() if n!=TARGET)
packet_path = ROOT/claim["repair_packet"]
assert sha(packet_path)==claim["repair_packet_sha256"]=="04bb48779373a26422bb1b06c0a413460bb0ed86c2ca4758445dd5bad5479159"
packet = load(packet_path)
assert sha(ROOT/packet["candidate"])==pins[TARGET]==packet["candidate_sha256"]=="04c8f6beff39fd3c0dd46c63bca5f62b79f8d6362c46612c5e88aef565df0945"
assert original_pins[TARGET]==packet["preimage_sha256"]=="7109a7b4952a83848cc111fe9493efe2ecb1622de17692b8955cb1931e4693eb"
for name,d in packet["evidence_pins"].items():
    assert sha(packet_path.parent/name)==d
proof = load(packet_path.parent/"inverse-ast-proof.json")
original_test = (HERE/"test-oracle-repair-v1/original-test.py").read_bytes()
assert hashlib.sha256(original_test).hexdigest()==original_pins[TARGET]
after_tree = ast.parse((ROOT/TARGET).read_bytes())
normalized = deepcopy(after_tree)
reverse = {r["new"]:r["old"] for r in proof["changes"]}
changed = []
for function in normalized.body:
    if not isinstance(function,ast.FunctionDef):
        continue
    for call in ast.walk(function):
        if isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute) and isinstance(call.func.value,ast.Name) and call.func.value.id=="pytest" and call.func.attr=="raises":
            for keyword in call.keywords:
                if keyword.arg=="match" and isinstance(keyword.value,ast.Constant) and keyword.value.value in reverse:
                    changed.append(function.name)
                    keyword.value.value=reverse[keyword.value.value]
assert len(changed)==5 and len(set(changed))==5
assert dump(normalized)==dump(ast.parse(original_test))
assert Counter(dump(x) for x in ast.walk(after_tree) if isinstance(x,ast.Assert))==Counter(dump(x) for x in ast.walk(ast.parse(original_test)) if isinstance(x,ast.Assert))
statics_path = packet_path.parent/"statics-receipt.json"
assert sha(statics_path)=="c615b7be67de08666ae61a5c32446c0b0408460323e8c7586579273f75d0c06b"
statics = load(statics_path)
assert statics["candidate_sha256"]==pins[TARGET] and all(x["exit"]==0 for x in statics["tools"])
for row in statics["tools"]:
    for channel in ("stdout","stderr"):
        assert sha(packet_path.parent/row[channel])==row[channel+"_sha256"]
assert len(statics["closure153_pins"])==153
for name,row in statics["closure153_pins"].items():
    assert sha(packet_path.parent/"closure"/name)==row["sha256"]
    assert sha(ROOT/name)==row["sha256"]
assert sha(ROOT/"pyproject.toml")==statics["pyproject_sha256"]

host_path = HERE/"oracle7-host-result.json"
assert sha(host_path)=="528b5bd4445a434e7fdf3ed7c9ca3f61ba6fe7a1c2c8b19b039bde6eba20ad12"
host = load(host_path)
assert host["exit"]==0 and host["freeze_sha256"]==sha(freeze_path)
assert host["all980_SAME2_inventory981_hashonly_HEAD_origin_status_exact"]
assert not host["component_or_whole_acceptance"]
selectors = freeze["failed7"]
assert selectors==claim["failed7"]==packet["exact_seven_selectors"] and len(set(selectors))==7
expected_command = ["C:/Python314/python.exe","-I","scripts/linux_gate.py","pytest","--label","R11-FUNDING-ORACLE7","--leg","B","--","--tb=line","-vv",*selectors]
assert host["command"]==expected_command
summary_path = RUN/"summary.json"
summary = load(summary_path)
assert summary["label"]=="R11-FUNDING-ORACLE7" and summary["head"]==freeze["head"] and summary["verdict"]=="GREEN" and summary["findings"]==[]
raw_path = RUN/"pytest-B.log"
raw = raw_path.read_text(encoding="utf-8")
records = [json.loads(line.removeprefix("LINUX-GATE-RESULT ")) for line in raw.splitlines() if line.startswith("LINUX-GATE-RESULT ")]
assert len(records)==1
record = records[0]
assert {k:summary[k] for k in record}==record
assert record["python"]=="3.14.8" and record["machine"]=="x86_64"
assert set(record["steps"])=={"snapshot","install","pytest-B"} and all(r["exit"]==0 for r in record["steps"].values())
assert record["steps"]["snapshot"]["files"]==981 and record["steps"]["snapshot"]["skipped"]==0
assert record["steps"]["pytest-B"]["report"]=={"exit_status":0,"outcomes":{"passed":7},"deselected":0,"failures":[],"skips":{}}
assert re.search(r"(?m)^collecting .* collected 7 items$",raw) and re.search(r"(?m)^=+ 7 passed in [0-9.]+s =+$",raw)
new_ids = re.findall(r"(?m)^(tests/.+?) PASSED \[\s*\d+%\]$",raw)
assert len(new_ids)==len(set(new_ids))==7 and new_ids==selectors
pytest_command = "===== pytest-B: /opt/venv/bin/python -m pytest -p scripts.linux_gate --linux-gate-report /scratch/report-pytest-B.json --basetemp=/scratch/basetemp --continue-on-collection-errors -o verbosity_assertions=2 -q --tb=line -vv "+" ".join(selectors)
assert [line for line in raw.splitlines() if line.startswith("===== pytest-B:")]==[pytest_command]
assert "===== install: /opt/venv/bin/python -m pip install --isolated --no-index --no-deps --no-build-isolation --disable-pip-version-check --quiet -e /work" in raw
assert (HERE/"oracle7-host.stderr.txt").read_bytes()==b""
assert raw_path.read_bytes() in (HERE/"oracle7-host.stdout.txt").read_bytes()
assert (HERE/"oracle7-host.stdout.txt").read_bytes().endswith(b"GREEN R11-FUNDING-ORACLE7: pytest-B\r\n")

red_peer_path = HERE/"funding-focused-independent-completed-audit-linux-01a16039-v1.json"
assert sha(red_peer_path)=="9bfe670161b73992e601d5bf2490d9d0faea59403170cf0a562f921fa42039b5"
old_raw_path = ROOT/".cache/linux-gate/R11-FUNDING-HISTORY-FOCUSED/run-0001/pytest-B.log"
assert sha(old_raw_path)=="232ca70e09e8ef62042a855457d45f08151308080ced59dacf805d491a890ef8"
old_raw = old_raw_path.read_text(encoding="utf-8")
old_nodes = re.findall(r"(?m)^(tests/.+?) (PASSED|FAILED) \[\s*\d+%\]$",old_raw)
assert len(old_nodes)==len({n for n,_ in old_nodes})==449
old_pass = [n for n,state in old_nodes if state=="PASSED"]
old_fail = [n for n,state in old_nodes if state=="FAILED"]
assert len(old_pass)==442 and old_fail==selectors
assert not set(old_pass)&set(new_ids)
assert not {n.split("::")[1].split("[")[0] for n in old_pass if n.startswith(TARGET+"::")} & set(changed)
union = old_pass+new_ids
assert len(union)==len(set(union))==449 and set(union)=={n for n,_ in old_nodes}
counts = dict(Counter(n.split("::")[0] for n in union))
assert counts=={"tests/unit/domain/test_funding_history.py":84,TARGET:77,"tests/unit/binance_market/test_market_endpoints.py":81,"tests/unit/binance_read/test_scope_law.py":149,"tests/unit/binance_market/test_market_client.py":58}
driver = HERE/"apply_oracle_run7_root.py"
assert sha(driver)=="a0c460ec5886e4e532602a1d62c9cce23cc6611ec52061753ae881ad99a10e4d"
stable()
ids_path = HERE/"funding449-union442-plus7-independent-nodeids-r11-v1.json"
assert not ids_path.exists()
ids_path.write_text(json.dumps({"reused442":old_pass,"fresh7":new_ids,"union449":union,"disjoint":True},indent=2)+"\n",encoding="utf-8")
out = {"status":"ACTUAL_REPAIRED7_PASS_AND_DISJOINT_REUSED442_UNION449_INDEPENDENT_ARTIFACT_AUDIT","reviewer":"/root/r11_feasibility","actual7_pass":True,"fresh7_pass":True,"funding449_unique_union_pass":True,"single_final449_run":False,"reused442_rerun":False,"source980_SAME2_inventory981_hashonly_head_status_exact_before_after":True,"head_origin":freeze["head"],"freeze_sha256":sha(freeze_path),"claim_sha256":sha(claim_path),"host_receipt_sha256":sha(host_path),"packet_sha256":sha(packet_path),"candidate_sha256":pins[TARGET],"five_match_Constants_inverse_whole_AST_exact":True,"all_original_assertions_decorators_parameters_preserved":True,"only_raw_deltas_vs_old_source980":["docs/HANDOFF.md",TARGET],"production_and_other978_files_exact":True,"observed":{"fresh_passed":7,"collected":7,"failures":0,"errors":0,"skips":0,"deselected":0,"snapshot_files":981,"snapshot_skipped":0,"python":record["python"],"machine":record["machine"],"leg":"B","step_seconds":record["steps"]["pytest-B"]["seconds"],"host_seconds":host["seconds"]},"union":{"reused_old_passed":442,"fresh_repaired_passed":7,"disjoint_unique":449,"module_counts":counts,"nodeids_evidence_sha256":sha(ids_path),"source_limit":"Whole-module inverse changes only match Constants in exactly five functions, all seven previously failed IDs. Original442 passes belong to untouched functions; all other978 files except allowedHF/test and all production bytes are identical. This supports disjoint reuse; it does not turn the original449 RED raw into GREEN."},"fresh_ids":new_ids,"normal_CLI":expected_command,"normal_pytest_command":pytest_command,"statics_receipt_sha256":sha(statics_path),"old_RED_peer_sha256":sha(red_peer_path),"old_RED_raw_sha256":sha(old_raw_path),"raw_pins":{"pytest-B.log":sha(raw_path),"summary.json":sha(summary_path),"oracle7-host.stdout.txt":sha(HERE/"oracle7-host.stdout.txt"),"oracle7-host.stderr.txt":sha(HERE/"oracle7-host.stderr.txt")},"config_conftest_gate_pins":{n:pins[n] for n in ("pyproject.toml","tests/conftest.py","scripts/linux_gate.py")},"adopter_review":"Read original root single-test apply/runner; published claim/current980 before exclusive test replacement, then full980/SAME2/inventory981/head/status checks before and after. Output actual test is byte-exact final cache candidate and all production unchanged.","reviewer_no_product_import_test_tool_rerun_or_actual_edit":True,"ignored_config_content_inspected_or_displayed":False,"component_or_whole_acceptance":False,"whole_or_full_R11_acceptance":False,"findings":[],"limits":"Focused7 and prior442 union only; normal combined whole gate still required. No time/currentness/source role/prediction/funding pair/69/effective18P/compiler/ENTRY authority granted.","auditor_sha256":sha(Path(__file__))}
target = HERE/"oracle7-independent-completed-peer-r11-v1.json"
assert not target.exists()
target.write_text(json.dumps(out,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"path":target.relative_to(ROOT).as_posix(),"sha256":sha(target),"actual7_pass":True,"union449":True,"whole_or_full_R11_acceptance":False}))
