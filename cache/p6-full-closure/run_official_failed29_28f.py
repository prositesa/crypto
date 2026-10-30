from pathlib import Path
import ast
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import tarfile
import time

root=Path("C:/Users/NSDAA/CRYPTO")
repo=Path("C:/Users/NSDAA/.codex/worktrees/p6-native-validation/CRYPTO")
base=root/".cache/p6-full-closure"
target=base/"target-validation-976"
frozen=base/"target-validation-976/native-short-fixture-28f"
manifest=json.loads((frozen/"manifest.json").read_text(encoding="utf-8"))
assert manifest["head"].startswith("28f966360")
ready=json.loads((base/"target-validation-976/short-fixture-repair/ready-static.json").read_text(encoding="utf-8"))
selected=ready["selectors"]
assert len(selected)==15 and ready["selected_cases"]==29
selected=list(dict.fromkeys(selected))
for selector in selected:
    name,*parts=selector.split("::")
    parsed=ast.parse((repo/name).read_text(encoding="utf-8"))
    scope=parsed.body
    for part in parts:
        matches=[n for n in scope if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.name==part]
        assert len(matches)==1,selector
        scope=matches[0].body
    for n in ast.walk(parsed):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=="parametrize":
            arg=n.args[0] if n.args else next(v.value for v in n.keywords if v.arg=="argnames")
            if isinstance(arg,ast.Constant) and isinstance(arg.value,str):
                assert "request" not in [v.strip() for v in arg.value.split(",")]
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def git(*args):
    return subprocess.check_output(["git",*args],cwd=repo,encoding="utf-8").strip()
def identity():
    assert git("rev-parse","HEAD")==manifest["head"]
    assert git("status","--porcelain")==""
    assert sha(frozen/"frozen.zip")==manifest["archive_sha256"]
    for name,pin in manifest["files"].items():
        assert sha(repo/name)==pin,name
identity()
sys.dont_write_bytecode=True
spec=importlib.util.spec_from_file_location("root_frozen_official_target_976",repo/"scripts/linux_gate.py")
assert spec and spec.loader
gate=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=gate
spec.loader.exec_module(gate)
names=gate.snapshot_files(repo)
assert set(names)==set(manifest["files"])
accepted=[name for name in names if gate.snapshot_refusal(name) is None]
refused={name:gate.snapshot_refusal(name) for name in names if gate.snapshot_refusal(name) is not None}
assert refused=={"deploy/router/bootstrap.toml":"secret name"}
label="P6-NATIVE-FAILED29-28f"
evidence=target/"official-failed29-28f"
evidence.mkdir()
job=gate.RouterJob("pytest","B",tuple(selected))
counts=gate.write_pack(repo,names,evidence/"expected-pack.tar.gz",gate.job_document(label,job,venv=gate.venv_key(repo)))
assert counts["files"]==len(accepted) and counts["skipped"]==0
with tarfile.open(evidence/"expected-pack.tar.gz") as archive:
    members=[m for m in archive if m.isfile() and m.name.startswith("work/")]
    assert {m.name[5:] for m in members}==set(accepted)
    for member in members:
        stream=archive.extractfile(member)
        assert stream is not None
        assert hashlib.sha256(stream.read()).hexdigest()==manifest["files"][member.name[5:]]
result={"state":"RUNNING","head":manifest["head"],"zip":manifest["archive_sha256"],"tracked_files":manifest["file_count"],
        "expected_pack_counts":counts,"refused":refused,"expected_pack_sha256":sha(evidence/"expected-pack.tar.gz"),
        "selectors":selected,"literal_AST_preflight":True,"reserved_request_absent":True,"unique_selector_count":len(selected),
        "source_basis":"Clean detached managedreviewcopy fastforward976->28f; canonical cache/memory only. Exactshortfixture7 source, activeIR14/15workerWIP excluded andpreserved.",
        "target":"trader-test trader@172.31.0.3 officialrouter-pytest B only",
        "scope":"ONLY29failedtargetpreconditions fromoriginal395PASS29FAIL2aa61; nativeownedshortfixture correction, oldtest247defs/548asserts held. No395passedtargetreplay.",
        "limits":"Actualuid1000/synthetic-role DATA controls, notRoot1120/Core1001/crosscontainerRO/P0/provider/auth/wholephase/release/deploy. No emulation/RouterOS/producttests."}
(evidence/"result.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
print(json.dumps({"state":"RUNNING","source":manifest["head"],"pack":counts,"unique_selectors":len(selected)}),flush=True)
command=[sys.executable,"-I",str(repo/"scripts/linux_gate.py"),"router-pytest","--leg","B","--label",label,"--",*selected]
start=time.perf_counter()
log=evidence/"official-router.log"
with log.open("w",encoding="utf-8",newline="\n") as stream:
    completed=subprocess.run(command,cwd=repo,stdout=stream,stderr=subprocess.STDOUT)
identity()
runs=sorted((repo/".cache/linux-gate"/label).glob("run-*/summary.json"))
summary=json.loads(runs[-1].read_text(encoding="utf-8")) if runs else {}
reports=[step["report"] for step in summary.get("steps",{}).values() if "report" in step]
qualified=bool(completed.returncode==0 and summary.get("verdict")=="GREEN" and summary.get("machine")=="aarch64" and summary.get("python")=="3.14.8"
 and summary.get("head")==manifest["head"] and summary.get("findings")==[] and summary.get("router",{}).get("host")=="trader@172.31.0.3"
 and summary.get("router",{}).get("removed") is True and summary.get("pack")==counts and len(reports)==1
 and set(reports[0].get("outcomes",{}))=={"passed"} and reports[0]["outcomes"]["passed"]==29
 and reports[0].get("deselected")==0 and reports[0].get("failures")==[] and reports[0].get("skips")=={} and reports[0].get("exit_status")==0)
if runs:
    copied=evidence/"official-results"
    shutil.copytree(runs[-1].parent,copied)
    for p in runs[-1].parent.rglob("*"):
        if p.is_file():
            assert sha(p)==sha(copied/p.relative_to(runs[-1].parent))
result.update(state="QUALIFIED_FOCUSED_TARGET_ONLY" if qualified else "RED_OR_UNQUALIFIED_TARGET",qualified=qualified,exit=completed.returncode,seconds=time.perf_counter()-start,
              source_before_after_held=True,summary=summary,log_sha256=sha(log),production_acceptance=False)
(evidence/"result.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
print(json.dumps({k:result[k] for k in ("state","qualified","exit","seconds","log_sha256")}),flush=True)
print(log.read_text(encoding="utf-8")[-5000:],flush=True)
raise SystemExit(0 if qualified else 1)
