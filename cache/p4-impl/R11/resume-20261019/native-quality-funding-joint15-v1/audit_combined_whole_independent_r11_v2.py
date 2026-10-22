"""Prepared terminal-only combined whole artifact audit; no product imports/tests."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
git=lambda *a:subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=ROOT).decode().strip()
canon=lambda x:json.dumps(x,sort_keys=True,separators=(",",":"))
digest=lambda b:hashlib.sha256(b).hexdigest()

def main():
    # Only invoke after root's explicit terminal notice; require its receipt hash.
    expected_host_sha,=sys.argv[1:]
    host_path=HERE/"combined-whole-host-result.json"
    assert sha(host_path)==expected_host_sha
    host=load(host_path)
    freeze_path=HERE/"combined-whole-before.json"
    assert sha(freeze_path)==host["freeze_sha256"]=="58be854910cec3741664edb41a4619621b1fb3ddd56367606f5528f4eefb1cbd"
    freeze=load(freeze_path);pins=freeze["pins"]
    assert len(pins)==980 and freeze["head"]=="354b3dbfcb4e97f192039cc430084387ddc533c2"
    assert freeze["label"]=="R11-QUALITY-FUNDING-CANONICAL" and freeze["expected_snapshot_regular_files"]==981
    assert host["all980_SAME2_inventory981_hashonly_HEAD_origin_cleanstatus_exact"] and host["exit"] in (0,1)
    assert host["command"]==["C:/Python314/python.exe","-I","scripts/linux_gate.py","gate","--label",freeze["label"]]
    inventory_path=HERE.parent/"native-configured-binding-v1/observe_whole_freeze_v1.py"
    assert sha(inventory_path)=="e8f7f1071444916de33f7ce55385b8cd4d8aee08d58003f7d21cf2b090834a9e"
    inventory=runpy.run_path(str(inventory_path),run_name="inventory_metadata_only")["inventory"]
    extra=freeze["ignored_extra_file_pins_hash_only_no_config_content"]
    assert set(extra)=={".claude/settings.local.json"} and len(freeze["shared_memory_pins"])==2
    def stable():
        assert all(sha(ROOT/n)==d for n,d in pins.items())
        assert all(sha(Path(n))==d for n,d in freeze["shared_memory_pins"].items())
        assert all(sha(ROOT/n)==d for n,d in extra.items())
        assert inventory()==set(pins)|set(extra)
        assert set(git("ls-files").splitlines())==set(pins)
        assert git("rev-parse","HEAD")==git("rev-parse","origin/main")==freeze["head"] and not git("status","--porcelain")
    stable()
    utility=HERE.parent/"minimum-feasibility-v1/audit_combined_full_01a16039.py"
    assert sha(utility)=="58fb83307bca1b3b88114d7e4a06b097da2b22f26cf7ed24c658e6edd8ed3814"
    utilities=runpy.run_path(str(utility),run_name="raw_metadata_utilities_only")
    raw_failure,utc_ns=utilities["raw_failure"],utilities["utc_ns"]
    prior=ROOT/".cache/linux-gate/R11-GUARD-BINDING/run-0002"
    prior_peer_path=HERE.parent/"native-guard-policy-binding-v1/import-runtime-v21/whole2-independent-completed-audit-r11-v1.json"
    assert sha(prior_peer_path)=="a19bd21dad1755565deb2bc613b4e4a9272bb9497792ac75bce446e3c119b45c"
    prior_peer=load(prior_peer_path)
    assert prior_peer["acceptance_eligible"] and not prior_peer["audit_findings"]
    assert all(sha(prior/n)==d for n,d in prior_peer["raw_pins"].items())
    assert sha(prior/"summary.json")==freeze["prior_green_summary_sha256"]=="88497129a4b6663828f1479c96aacd4b5bff0e0c6950490c8db632d8afe30720"
    prior_summary=load(prior/"summary.json")
    assert prior_summary["verdict"]=="GREEN"
    for n,key,expected in [
        ("oracle7-independent-completed-peer-r11-v1.json","peer7_sha256","dc0d76771c15029481edd9c07ccbf87f08f1f4a70c4b6df6257bd104693a355e"),
        ("oracle7-completed-root-audit.json","root7_sha256","51338a150a85e0033c50b43d76114142163ee86c6e5ec470378e5ccecb32e5dd"),
        ("joint-focused-completed-root-audit.json","focused_native_root_sha256","86eaa13dfb45c870d39e60e60bc5a8efbb8c5a2e6044c337532f10b1abc3456c")]:
        assert sha(HERE/n)==freeze[key]==expected
    assert load(HERE/"oracle7-independent-completed-peer-r11-v1.json")["fresh7_pass"]
    native_peer=HERE/"native172-independent-completed-peer-r11-v1.json"
    assert sha(native_peer)=="950461cdcdc0868df41ff9a1e4e2179e7fc760fafe15e186687ed931c2fb7bfd"
    assert load(native_peer)["native172_pass"]
    run=ROOT/".cache/linux-gate"/freeze["label"]/"run-0001"
    summary=load(run/"summary.json")
    assert summary["head"]==freeze["head"] and summary["label"]==freeze["label"] and summary["run"]=="run-0001"
    assert summary["image"]==prior_summary["image"] and summary["image"]["id"]==freeze["image"]=="sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
    assert summary["locks"]==prior_summary["locks"] and all(sha(ROOT/n)==d for n,d in summary["locks"].items())
    assert summary["ledger_sha256"]==freeze["ledger_sha256"]==sha(ROOT/"scripts/linux_ledger.json")=="0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa"
    assert summary["baseline_sha256"]==freeze["baseline_sha256"]==prior_summary["baseline_sha256"]=="41f3dfa99dda77dc2ccaedaa4a867903b062c316bddc6c01f3314d6caf733cdb"
    assert set(summary["containers"])=={"tools","pytest-A","pytest-B"}
    ledger=load(ROOT/"scripts/linux_ledger.json")
    findings=[]
    def need(ok,name,detail=None):
        if not ok:findings.append({"check":name,"detail":detail})
    def payload(path):
        text=path.read_text(encoding="utf-8")
        items=[json.loads(line.removeprefix("LINUX-GATE-RESULT ")) for line in text.splitlines() if line.startswith("LINUX-GATE-RESULT ")]
        assert len(items)==1
        return text,items[0]
    texts={};reports={};chronology={}
    install="===== install: /opt/venv/bin/python -m pip install --isolated --no-index --no-deps --no-build-isolation --disable-pip-version-check --quiet -e /work"
    for name in ("tools","pytest-A","pytest-B"):
        text,report=payload(run/(name+".log"));texts[name]=text;reports[name]=report
        container=summary["containers"][name]
        assert report["python"]==container["python"]=="3.14.8" and report["machine"]==container["machine"]=="x86_64"
        assert report["started_utc"]==container["started_utc"] and report["max_rss_kib"]==container["max_rss_kib"]
        assert {n:r["seconds"] for n,r in report["steps"].items()}==container["durations"]
        assert report["steps"]["snapshot"]["exit"]==report["steps"]["install"]["exit"]==0
        assert report["steps"]["snapshot"]["files"]==981 and report["steps"]["snapshot"]["skipped"]==0
        assert [line for line in text.splitlines() if line.startswith("===== install:")]==[install]
        chronology[name]=utc_ns(report["started_utc"])-freeze_path.stat().st_mtime_ns
        assert chronology[name]>0
    host_stdout=HERE/"combined-whole-host.stdout.txt";host_stderr=HERE/"combined-whole-host.stderr.txt"
    assert host_stderr.read_bytes()==b""
    printed=[json.loads(line.removeprefix("LINUX-GATE-RESULT ")) for line in host_stdout.read_text().splitlines() if line.startswith("LINUX-GATE-RESULT ")]
    assert printed==[]  # Normal host wrapper prints statuses; raw3 retain original payloads.
    host_text=host_stdout.read_text(encoding="utf-8")
    assert host_text.splitlines()[0]==f"gate {freeze['label']}: image {summary['image']['tag']}, logs .cache/linux-gate/{freeze['label']}/run-0001"
    assert {line for line in host_text.splitlines() if line.startswith("started ")}=={"started tools","started pytest-A","started pytest-B"}
    for finding in summary["findings"]:
        assert host_text.count("  - "+finding)==1
    for note in summary["notes"]:
        assert host_text.count("  note: "+note)==1
    expected_status=f"{summary['verdict']} {freeze['label']}: {len(summary['findings'])} finding(s) against the ledger; pytest-B {summary['counts']['pytest-B']}; pytest-A {summary['counts']['pytest-A']}; .cache/linux-gate/{freeze['label']}/run-0001"
    assert host_text.splitlines()[-1]==expected_status
    tools=reports["tools"]["steps"]
    assert set(tools)=={"snapshot","install","ruff-check","ruff-format","mypy","lint-imports","lock-verify"}
    commands=[line for line in texts["tools"].splitlines() if line.startswith("===== ") and line not in {"===== snapshot",install}]
    assert commands==["===== ruff-check: ruff check .","===== ruff-format: ruff format --check .","===== mypy: mypy --strict","===== lint-imports: lint-imports --cache-dir .cache/import-linter-linux","===== lock-verify: python -I scripts/lock.py verify"]
    need(all(tools[n]["exit"]==0 for n in tools if n!="mypy"),"ordinary non-mypy tools all0",{n:r["exit"] for n,r in tools.items()})
    old_tools=payload(prior/"tools.log")[1]["steps"]
    mykey=lambda r:(r["file"],r["code"],r["message"])
    actual_mypy=Counter(map(mykey,tools["mypy"].get("errors",[])));known_mypy=Counter(map(mykey,old_tools["mypy"]["errors"]))
    need(tools["mypy"]["exit"]==1 and actual_mypy==known_mypy and sum(actual_mypy.values())==6,"original6 mypy exact")
    mypattern=re.compile(r"^(.+?):(\d+): error: (.+)  \[([^\]]+)\]$")
    raw_mypy=Counter((m[1],int(m[2]),m[4],m[3]) for line in texts["tools"].splitlines() if (m:=mypattern.fullmatch(line)))
    assert raw_mypy==Counter((r["file"],r["line"],r["code"],r["message"]) for r in tools["mypy"].get("errors",[]))
    skips={r["reason"]:r["ceiling"] for r in ledger["skips"]}
    assert sum(skips.values())==115
    full_failures=[];per_leg={}
    for leg in ("A","B"):
        name="pytest-"+leg
        assert set(reports[name]["steps"])=={"snapshot","install",name}
        step=reports[name]["steps"][name];report=step["report"]
        assert step["exit"]==report["exit_status"] and report["outcomes"]==summary["counts"][name]
        command=f"===== {name}: /opt/venv/bin/python -m pytest -p scripts.linux_gate --linux-gate-report /scratch/report-{name}.json --basetemp=/scratch/basetemp --continue-on-collection-errors -o verbosity_assertions=2 -q"
        assert [line for line in texts[name].splitlines() if line.startswith("===== "+name+":")]==[command]
        known={(r["id"],r["kind"]):r["fingerprint"] for r in ledger["pytest"] if r["leg"]==leg}
        actual={(r["id"],r["kind"]):r["fingerprint"] for r in report["failures"]}
        assert len(actual)==len(report["failures"])
        need(actual==known and len(actual)==8,"original8 failures/fingerprints exact:"+leg,[{"id":key[0],"kind":key[1],"fingerprint":value} for key,value in actual.items()])
        counts=report["outcomes"]
        need(step["exit"]==1 and counts.get("failed")==5 and counts.get("collect")==3 and counts.get("skipped")==115,"known5FAIL3collect115skip only:"+leg,counts)
        need(report["deselected"]==0 and report["skips"]==skips,"original skip reasons/no deselect:"+leg)
        assert counts.get("passed",0)>0 and re.search(r"\b"+str(counts["passed"])+r" passed\b",texts[name])
        reconstructed=[]
        for failure in report["failures"]:
            lines=raw_failure(texts[name],failure)
            fingerprint=digest("\n".join(lines).encode("utf-8",errors="backslashreplace"))
            assert fingerprint==failure["fingerprint"] and failure["lines"]==[line[:400] for line in lines[:80]]
            reconstructed.append({"id":failure["id"],"kind":failure["kind"],"fingerprint":fingerprint,"full_E_lines":lines})
            full_failures.append({**failure,"leg":leg})
        per_leg[leg]={"observed_outcomes":counts,"original_debt_exact":actual==known,"skips":report["skips"],"deselected":report["deselected"],"full_E_reconstructions":reconstructed}
    need(summary["counts"]["pytest-A"]==summary["counts"]["pytest-B"],"observed A/B outcomes equal")
    observed=load(run/"observed-ledger.json");failure_doc=load(run/"failures.json")
    for doc in (observed,failure_doc):
        assert doc["head"]==freeze["head"] and doc["label"]==freeze["label"] and doc["run"]=="run-0001"
    prior_observed=load(prior/"observed-ledger.json")
    for field in ("mypy","skips","pytest"):
        need(Counter(map(canon,observed[field]))==Counter(map(canon,prior_observed[field])),"complete original observed ledger exact:"+field)
    assert Counter(map(canon,failure_doc["failures"]))==Counter(map(canon,full_failures))
    need(summary["verdict"]=="GREEN" and summary["findings"]==[] and host["exit"]==0,"normal gate GREEN without findings",summary["findings"])
    assert (summary["verdict"]=="GREEN")==(host["exit"]==0)
    stable()
    eligible=not findings
    rawpins={n:sha(run/n) for n in ("summary.json","tools.log","pytest-A.log","pytest-B.log","observed-ledger.json","failures.json")}
    out={"status":"COMPLETED_COMBINED_WHOLE_INDEPENDENT_RAW_SOURCE_AUDIT","reviewer":"/root/r11_feasibility","gate_verdict":summary["verdict"],"gate_findings":summary["findings"],"audit_findings":findings,"acceptance_eligible":eligible,"whole_green_component_acceptance_eligible":eligible,"source980_SAME2_inventory981_hashonly_HEAD_origin_clean_exact_before_after":True,"freeze_sha256":sha(freeze_path),"host_receipt_sha256":sha(host_path),"head_origin":freeze["head"],"raw_pins":rawpins,"host_raw_pins":{"stdout":sha(host_stdout),"stderr":sha(host_stderr)},"observed_counts":summary["counts"],"count_boundary":"Actual whole raw outcomes observed; no successful IDs inferred from nonverbose whole, no fabricated additive exact count. Focused native172 and funding449 union remain separate evidence.","pytest":per_leg,"original_mypy6_exact":actual_mypy==known_mypy,"original_image_locks_ledger_baseline_exact":True,"original_known_failure8_each_leg_and_skip115_preserved":all(x["original_debt_exact"] for x in per_leg.values()),"prior_guard2_peer_and_raws_retained":True,"software_pre_snapshot_UTC_minus_freeze_mtime_ns":chronology,"chronology_limit":"Software same-host UTC/mtime comparison, not independent daemon/process timing attestation.","prior_quality_whole_RED_and_funding449_RED_preserved":True,"review_operations":"Completed raw/JSON/hash and read-only git only; no product import/tool/test rerun, actual/HF/SAME2 edits or ignored config-content inspection.","full_R11_69_18P_ENTRY_UTC_nonflat_durableorders_protection_providers_learning_economics_accepted":False,"whole_or_full_R11_acceptance":False,"auditor_sha256":sha(Path(__file__))}
    target=HERE/"combined-whole-independent-completed-peer-r11-v2.json"
    assert not target.exists()
    target.write_text(json.dumps(out,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"path":str(target),"sha256":sha(target),"gate_verdict":summary["verdict"],"acceptance_eligible":eligible,"audit_findings":findings,"counts":summary["counts"]}))

if __name__=="__main__":
    main()
