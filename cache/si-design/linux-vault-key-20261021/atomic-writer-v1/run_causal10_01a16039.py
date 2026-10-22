"""Execute exactly ten released recipes, one unchanged observed target each."""
import ast
import base64
import hashlib
import json
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "source"
FILE = "src/trader_safebox/vault/filevault.py"
TEST = "tests/safebox/vault/test_atomic_file_replace.py"
GRANT_SHA = "18da1db2d719997a101e1e18ba2747bad9342bba290f0ac8ec8f0cfbfe7023bd"
RECIPE_SHA = "9a0bc6377b385456978c1c4ab21f68d09203dc1d9869b265aec26c2d4ae1eda1"
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    assert not path.exists(), path
    path.write_bytes((json.dumps(value, indent=2) + "\n").encode("utf-8"))


def pins(root):
    return {p.relative_to(root).as_posix(): sha(p) for p in sorted(root.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts}


grant_path = HERE / "causal10-runtime-root-release-01a16039-v1.json"
recipe_path = HERE / "causal10-finite-metadata-01a16039.json"
assert sha(grant_path) == GRANT_SHA and sha(recipe_path) == RECIPE_SHA
grant, recipes = read(grant_path), read(recipe_path)
union = read(HERE / "fresh-runtime-union-packet-01a16039.json")
assert sha(HERE / "fresh-runtime-union-packet-01a16039.json") == grant["closed_union_packet_sha256"]
baseline_pins = union["source21_pins"]
assert pins(SOURCE) == pins(HERE / "frozen-source21") == baseline_pins
assert baseline_pins[FILE] == grant["source"] and baseline_pins[TEST] == grant["unchanged_test"]
original = (SOURCE / FILE).read_bytes().decode("utf-8")
original_tree = ast.parse(original)
functions = {node.name: node for node in original_tree.body if isinstance(node, ast.FunctionDef)}
assert len(recipes["mutants"]) == 10
old_inner = HERE / "fresh-runtime/epoch-1792645891559586200/control/run_inner.py"
prefix = old_inner.read_bytes().decode("utf-8").split("import pytest\n", 1)[0]
assert prefix.endswith('sys.path[:0]=[str(root/"src"),str(root)]\n')
tail = r'''import pytest
recipe=json.loads(Path("/control/recipe.json").read_bytes())
target=recipe["unchanged_final_test_nodeid"]
class Proof:
    def __init__(self): self.ids=[];self.item_paths=[];self.reports=[];self.collection_errors=[]
    def pytest_collection_finish(self,session):
        self.ids=[item.nodeid for item in session.items]
        self.item_paths=[str(item.path) for item in session.items]
    def pytest_collectreport(self,report):
        if report.failed: self.collection_errors.append(report.nodeid)
    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_makereport(self,item,call):
        outcome=yield
        report=outcome.get_result()
        exception=None if call.excinfo is None else {
            "module":call.excinfo.type.__module__,"name":call.excinfo.type.__name__}
        self.reports.append({"nodeid":report.nodeid,"when":report.when,"outcome":report.outcome,
            "exception":exception,"longrepr":None if report.passed else str(report.longrepr)})
proof=Proof()
command=["--rootdir=/tmp/source","-c","/control/pytest.ini",
    "--confcutdir="+str(root/"tests/safebox/vault"),"--import-mode=importlib",
    "-p","no:cacheprovider","--basetemp=/tmp/pytest","-vv","--tb=short",
    "--junitxml=/tmp/report.xml",target]
exit_code=int(pytest.main(command,plugins=[proof]))
report_path=Path("/tmp/report.xml")
report=report_path.read_bytes() if report_path.exists() else b""
calls=[r for r in proof.reports if r["when"]=="call"]
same_target=(proof.ids==[target] and proof.item_paths==[str(root/target.split("::",1)[0])])
sound_phases=(len(proof.reports)==3 and [r["when"] for r in proof.reports]==["setup","call","teardown"]
    and proof.reports[0]["outcome"]==proof.reports[2]["outcome"]=="passed")
infra=(not same_target or not sound_phases or bool(proof.collection_errors)
    or exit_code not in (0,1) or len(calls)!=1)
exception=None if len(calls)!=1 else calls[0]["exception"]
if exception is not None and exception["name"] not in ("AssertionError","FileNotFoundError","SystemExit"):
    infra=True
import trader_safebox.vault.filevault as kernel
assert Path(kernel.__file__)==root/"src/trader_safebox/vault/filevault.py"
source_after=file_pins(root);source_mount_after=file_pins(Path("/prototype"))
assert source_after==expected and source_mount_after==expected
unexpected=[name for name in sys.modules if name=="trader" or name.startswith("trader.")
    or name=="trader_domain" or name.startswith("trader_domain.") or name.endswith("test_file_vault_read")]
assert not unexpected
result={"id":recipe["id"],"target":target,"pytest_command":command,"pytest_exit":exit_code,
    "collected_unique_nodeids":proof.ids,"item_paths":proof.item_paths,"reports":proof.reports,
    "collection_errors":proof.collection_errors,"infrastructure_or_unreviewed_failure":infra,
    "single_call_failed":not infra and calls[0]["outcome"]=="failed",
    "single_call_survived":not infra and calls[0]["outcome"]=="passed",
    "source21_before_after_exact":True,"unexpected_product_or_old_test_modules":unexpected,
    "python":sys.version,"machine":platform.machine(),"uid":os.getuid(),"gid":os.getgid(),
    "HOME":os.path.expanduser("~"),"LC_ALL":os.environ["LC_ALL"],"PYTHONUTF8":os.environ["PYTHONUTF8"],
    "TZ":os.environ.get("TZ"),"utf8_mode":sys.flags.utf8_mode,"network_interfaces":interfaces,
    "security_status":status,"mountinfo_relevant":mounts,"vault_test_mode":oct(vault_stat.st_mode & 0o7777),
    "junit_raw_base64":base64.b64encode(report).decode("ascii"),
    "junit_raw_sha256":hashlib.sha256(report).hexdigest()}
print("ATOMIC_CAUSAL_RESULT "+json.dumps(result,sort_keys=True))
raise SystemExit(93 if infra else 0)
'''
inner = (prefix + tail).encode("utf-8")
ast.parse(inner)
root = HERE / "causal10-runtime"
root.mkdir(exist_ok=True)
run = root / ("epoch-" + str(time.time_ns()))
run.mkdir()
shutil.copyfile(Path(__file__), run / "host_runner.py")
write(run / "baseline-source21-pins.json", baseline_pins)
write(run / "start.json", {"status":"START_EXACT_FINITE10_SEQUENTIAL_MAX_ONE",
    "grant_sha256":GRANT_SHA,"recipe_sha256":RECIPE_SHA,"baseline_reruns":0,
    "source_test_mutations":"Only isolated declared helper per recipe; original source/frozen untouched.",
    "inner_environment_prefix_sha256":hashlib.sha256(prefix.encode("utf-8")).hexdigest(),
    "inner_parent_path":old_inner.relative_to(HERE).as_posix(),"inner_parent_sha256":sha(old_inner)})
print(json.dumps({"event":"START","directory":str(run)}),flush=True)
results=[]
for recipe in recipes["mutants"]:
    assert pins(SOURCE)==pins(HERE/"frozen-source21")==baseline_pins
    out=run/recipe["id"]
    out.mkdir()
    snapshot=out/"source"
    shutil.copytree(SOURCE,snapshot)
    node=functions[recipe["only_function"]]
    assert node.end_lineno is not None
    segment="".join(original.splitlines(keepends=True)[node.lineno-1:node.end_lineno])
    assert segment.count(recipe["old_segment"])==1
    modified_segment=segment.replace(recipe["old_segment"],recipe["new_segment"],1)
    assert original.count(segment)==1
    mutant=original.replace(segment,modified_segment,1)
    assert hashlib.sha256(mutant.encode("utf-8")).hexdigest()==recipe["mutant_reconstructed_raw_sha256"]
    mutant_tree=ast.parse(mutant)
    original_functions={n.name:ast.dump(n,include_attributes=False) for n in original_tree.body if isinstance(n,ast.FunctionDef)}
    mutant_functions={n.name:ast.dump(n,include_attributes=False) for n in mutant_tree.body if isinstance(n,ast.FunctionDef)}
    assert [name for name in original_functions if original_functions[name]!=mutant_functions[name]]==[recipe["only_function"]]
    (snapshot/FILE).write_bytes(mutant.encode("utf-8"))
    expected=baseline_pins|{FILE:recipe["mutant_reconstructed_raw_sha256"]}
    assert pins(snapshot)==expected
    control=out/"control"
    control.mkdir()
    (control/"run_inner.py").write_bytes(inner)
    (control/"pytest.ini").write_bytes(b"[pytest]\naddopts = --strict-markers\n")
    write(control/"pins.json",expected)
    write(control/"recipe.json",recipe)
    name="atomic-causal-"+recipe["id"].split("-",1)[0].lower()+"-"+uuid.uuid4().hex[:12]
    command=["docker","run","--rm","--pull=never","--name",name,
        "--label","codex.task=atomic-writer-private-finite10","--platform","linux/amd64",
        "--network","none","--read-only","--user","1000:1000","--memory","512m",
        "--cap-drop","ALL","--security-opt","no-new-privileges",
        "--tmpfs","/tmp:rw,exec,mode=1777,size=268435456",
        "--tmpfs","/vault-test:rw,noexec,mode=0700,uid=1000,gid=1000,size=16777216",
        "--mount","type=bind,source="+str(snapshot)+",target=/prototype,readonly",
        "--mount","type=bind,source="+str(control)+",target=/control,readonly",
        "--workdir","/prototype","--env","PYTEST_DISABLE_PLUGIN_AUTOLOAD=1",
        "--env","LC_ALL=C.UTF-8","--env","PYTHONUTF8=1","--env","TZ=UTC",
        "--entrypoint","/opt/venv/bin/python",IMAGE,"-I","-B","-X","utf8=1",
        "/control/run_inner.py","B","amd64"]
    write(out/"start.json",{"command":command,"image":IMAGE,"source21_pins":expected,
        "recipe_id":recipe["id"],"target":recipe["unchanged_final_test_nodeid"],
        "inner_sha256":sha(control/"run_inner.py"),"host_runner_sha256":sha(run/"host_runner.py")})
    started=time.monotonic(); timed_out=False
    try:
        done=subprocess.run(command,capture_output=True,timeout=300,check=False)
        stdout,stderr,exit_code=done.stdout,done.stderr,done.returncode
    except subprocess.TimeoutExpired as error:
        timed_out=True
        stdout,stderr,exit_code=error.stdout or b"",error.stderr or b"",124
        killed=subprocess.run(["docker","kill",name],capture_output=True,check=False)
        (out/"timeout-kill-stdout.txt").write_bytes(killed.stdout)
        (out/"timeout-kill-stderr.txt").write_bytes(killed.stderr)
    (out/"stdout.txt").write_bytes(stdout)
    (out/"stderr.txt").write_bytes(stderr)
    values=[line.split(b" ",1)[1] for line in stdout.splitlines() if line.startswith(b"ATOMIC_CAUSAL_RESULT ")]
    proof=json.loads(values[0]) if len(values)==1 else None
    if proof is not None:
        raw_report=base64.b64decode(proof.pop("junit_raw_base64"),validate=True)
        (out/"report.xml").write_bytes(raw_report)
        assert sha(out/"report.xml")==proof["junit_raw_sha256"]
        write(out/"proof.json",proof)
    exact=(pins(SOURCE)==pins(HERE/"frozen-source21")==baseline_pins and pins(snapshot)==expected)
    vv=[(m.group(1).decode("utf-8"),m.group(2).decode("ascii")) for m in
        re.finditer(rb"^(tests/safebox/vault/test_atomic_file_replace\.py::\S+) (FAILED|PASSED)",stdout,re.MULTILINE)]
    infra=(exit_code!=0 or proof is None or proof["infrastructure_or_unreviewed_failure"]
        or not exact or len(vv)!=1 or vv[0][0]!=recipe["unchanged_final_test_nodeid"])
    classification="INFRASTRUCTURE_OR_UNREVIEWED_FAILURE_STOP" if infra else (
        "OBSERVED_CALL_FUNCTIONAL_FAILURE_PENDING_ORACLE_REVIEW" if proof["single_call_failed"]
        else "SURVIVED_OR_EQUIVALENT_NO_KILL_CREDIT")
    receipt={"id":recipe["id"],"classification":classification,"command":command,"image":IMAGE,
        "host_exit":exit_code,"timed_out":timed_out,"seconds":round(time.monotonic()-started,3),
        "source21_pins":expected,"baseline_source21_pins":baseline_pins,
        "source_baseline_frozen_and_mutant_before_after_exact":exact,
        "mutant_sha256":recipe["mutant_reconstructed_raw_sha256"],
        "unchanged_test_sha256":baseline_pins[TEST],"single_named_helper_AST_delta":True,
        "vv_outcomes":vv,"proof":proof,"expected_oracle":recipe["expected_functional_oracle"],
        "baseline_reuse":recipe["existing_baseline"],"baseline_rerun":False,
        "stdout_sha256":sha(out/"stdout.txt"),"stderr_sha256":sha(out/"stderr.txt"),
        "raw_hash_semantics":"actual subprocess/XML bytes; no normalization",
        "grant_sha256":GRANT_SHA,"recipe_sha256":RECIPE_SHA,"old_suites_executed":False}
    write(out/"receipt.json",receipt)
    results.append({"id":recipe["id"],"classification":classification,
        "receipt_sha256":sha(out/"receipt.json"),"host_exit":exit_code,
        "pytest_exit":None if proof is None else proof["pytest_exit"],"seconds":receipt["seconds"]})
    print(json.dumps({"event":"VARIANT_TERMINAL",**results[-1]}),flush=True)
    if infra: break
complete=len(results)==10 and not any(r["classification"]=="INFRASTRUCTURE_OR_UNREVIEWED_FAILURE_STOP" for r in results)
write(run/"terminal.json",{"status":"EXACT_FINITE10_TERMINAL_AWAITING_ORACLE_AUDIT" if complete else "STOPPED_FOR_DIAGNOSIS",
    "results":results,"grant_sha256":GRANT_SHA,"recipe_sha256":RECIPE_SHA,
    "baseline_reruns":0,"old_suites_executed":False,"actual_files_modified":False,
    "source21_baseline_unchanged":pins(SOURCE)==pins(HERE/"frozen-source21")==baseline_pins})
print(json.dumps({"event":"TERMINAL","directory":str(run),"completed10":complete,
                  "terminal_sha256":sha(run/"terminal.json")}),flush=True)
raise SystemExit(0 if complete else 1)
