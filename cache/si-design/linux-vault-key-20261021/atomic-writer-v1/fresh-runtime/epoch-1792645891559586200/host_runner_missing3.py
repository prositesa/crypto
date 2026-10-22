"""Three missing legs only; preserve and explicitly reuse diagnosed AMD64-A53."""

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
GRANT_SHA = "35f2f539b9164cb46297b20aef5a6c51bae57c18f3747bb3d402ffa4d2b2961d"
PACKET_SHA = "2d145530d6f466c4dd586c46b9441f64be77ade9233ebf9ba0f89208ae21f4ca"
TEST = "tests/safebox/vault/test_atomic_file_replace.py"
SOURCE = HERE / "source"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pins(root):
    return {p.relative_to(root).as_posix(): digest(p) for p in sorted(root.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts}


def write_json(path, value):
    path.write_bytes((json.dumps(value, indent=2, ensure_ascii=True) + "\n").encode("utf-8"))


grant_path = HERE / "fresh-runtime-root-grant-01a16039-v1.json"
packet_path = HERE / "source-static-preparation-packet-01a16039.json"
assert digest(grant_path) == GRANT_SHA
assert digest(packet_path) == PACKET_SHA
grant = json.loads(grant_path.read_bytes())
packet = json.loads(packet_path.read_bytes())
expected = packet["source21_pins"]
assert len(expected) == 21 and pins(SOURCE) == expected
assert pins(HERE / "frozen-source21") == expected
assert expected["src/trader_safebox/vault/filevault.py"] == grant["exact_source"]
assert expected[TEST] == grant["exact_new_test"]
assert json.loads((HERE / "base20-pins.json").read_bytes()) == packet["base20_pins"]
assert all(expected[p] == h for p, h in packet["base20_pins"].items()
           if p != "src/trader_safebox/vault/filevault.py")
scanner_root = HERE / "statics/run0007/scanners"
scanner_pins = pins(scanner_root)
assert len(scanner_pins) == 13
run_root = HERE / "fresh-runtime"
run_root.mkdir(exist_ok=True)
run = run_root / ("epoch-" + str(time.time_ns()))
run.mkdir()
write_json(run / "source21-pins.json", expected)
write_json(run / "base20-pins.json", packet["base20_pins"])
write_json(run / "scanner13-pins.json", scanner_pins)
snapshot = run / "source"
shutil.copytree(SOURCE, snapshot)
assert pins(snapshot) == expected
control = run / "control"
control.mkdir()
write_json(control / "pins.json", expected)
(control / "pytest.ini").write_bytes(b"[pytest]\naddopts = --strict-markers\n")
INNER = r'''import base64,hashlib,json,locale,os,platform,shutil,socket,sys
from pathlib import Path
leg, architecture = sys.argv[1:]
assert leg in ("A", "B") and architecture in ("amd64", "arm64")
assert platform.python_version() == "3.14.8"
assert platform.machine() == {"amd64":"x86_64", "arm64":"aarch64"}[architecture]
assert os.getuid() == os.getgid() == 1000
assert os.path.expanduser("~") == "/home/tester"
assert sys.flags.isolated and sys.dont_write_bytecode
assert sys.flags.utf8_mode == (0 if leg == "A" else 1)
assert os.environ["LC_ALL"] == ("C" if leg == "A" else "C.UTF-8")
assert os.environ["PYTHONUTF8"] == ("0" if leg == "A" else "1")
assert leg != "B" or os.environ["TZ"] == "UTC"
interfaces = [name for _, name in socket.if_nameindex()]
assert interfaces == ["lo"]
status = {}
for line in Path("/proc/self/status").read_text().splitlines():
    if line.startswith(("CapEff:", "NoNewPrivs:")):
        key,value = line.split(":",1);status[key] = value.strip()
assert status == {"CapEff":"0000000000000000", "NoNewPrivs":"1"}
mounts = [line for line in Path("/proc/self/mountinfo").read_text().splitlines()
          if line.split()[4] in ("/", "/tmp", "/vault-test", "/prototype", "/control")]
assert len(mounts) == 5
mount_by_path = {line.split()[4]:line.split()[5].split(",") for line in mounts}
assert all("ro" in mount_by_path[p] for p in ("/", "/prototype", "/control"))
assert "rw" in mount_by_path["/tmp"] and "rw" in mount_by_path["/vault-test"]
vault_stat=Path("/vault-test").stat()
assert vault_stat.st_uid == vault_stat.st_gid == 1000 and vault_stat.st_mode & 0o7777 == 0o700
root = Path("/tmp/source")
shutil.copytree("/prototype", root)
for p in root.rglob("*"):
    p.chmod(0o755 if p.is_dir() else 0o644)
def file_pins(base):
    return {p.relative_to(base).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(base.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}
expected=json.loads(Path("/control/pins.json").read_bytes())
assert len(expected)==21 and file_pins(root)==expected
assert file_pins(Path("/prototype"))==expected
os.chdir(root)
sys.path[:0]=[str(root/"src"),str(root)]
import pytest
target="tests/safebox/vault/test_atomic_file_replace.py"
class Proof:
    def __init__(self): self.ids=[];self.reports=[];self.collection_errors=[]
    def pytest_collection_finish(self,session):
        self.ids=[item.nodeid for item in session.items]
    def pytest_collectreport(self,report):
        if report.failed: self.collection_errors.append(report.nodeid)
    def pytest_runtest_logreport(self,report):
        self.reports.append({"nodeid":report.nodeid,"when":report.when,"outcome":report.outcome})
proof=Proof()
command=["--rootdir=/tmp/source","-c","/control/pytest.ini","--confcutdir="+str(root/"tests/safebox/vault"),
         "--import-mode=importlib","-p","no:cacheprovider","--basetemp=/tmp/pytest",
         "-vv","--tb=short","--junitxml=/tmp/report.xml",target]
exit_code=int(pytest.main(command,plugins=[proof]))
report_path=Path("/tmp/report.xml")
report=report_path.read_bytes() if report_path.exists() else b""
families=sorted({node.split("[",1)[0] for node in proof.ids})
calls=[r for r in proof.reports if r["when"]=="call"]
all_pass=(exit_code==0 and not proof.collection_errors and len(proof.ids)==53
    and len(set(proof.ids))==53 and len(families)==22 and len(calls)==53
    and all(r["outcome"]=="passed" for r in proof.reports)
    and all(node.startswith(target+"::") for node in proof.ids))
source_after=file_pins(root);source_mount_after=file_pins(Path("/prototype"))
unexpected_modules=[name for name in sys.modules if name=="trader" or name.startswith("trader.")
    or name=="trader_domain" or name.startswith("trader_domain.")
    or name.endswith("test_file_vault_read")]
assert not unexpected_modules
assert source_after==expected and source_mount_after==expected
result={"leg":leg,"architecture":architecture,"python":sys.version,"machine":platform.machine(),
    "uid":os.getuid(),"gid":os.getgid(),"HOME":os.path.expanduser("~"),"locale":locale.setlocale(locale.LC_ALL,None),
    "LC_ALL":os.environ["LC_ALL"],"PYTHONUTF8":os.environ["PYTHONUTF8"],"TZ":os.environ.get("TZ"),
    "utf8_mode":sys.flags.utf8_mode,"network_interfaces":interfaces,"security_status":status,
    "mountinfo_relevant":mounts,"vault_test_mode":oct(vault_stat.st_mode & 0o7777),
    "source21_before_after_exact":True,"pytest_command":command,"pytest_exit":exit_code,
    "collected_unique_nodeids":proof.ids,"families":families,"reports":proof.reports,
    "collection_errors":proof.collection_errors,"unexpected_product_or_old_test_modules":unexpected_modules,
    "junit_raw_base64":base64.b64encode(report).decode("ascii"),
    "junit_raw_sha256":hashlib.sha256(report).hexdigest(),"all53_passed_no_skips_errors":all_pass}
print("ATOMIC_RUNTIME_RESULT "+json.dumps(result,sort_keys=True))
raise SystemExit(exit_code if exit_code else (0 if all_pass else 92))
'''
(control / "run_inner.py").write_bytes(INNER.encode("utf-8"))
write_json(run / "harness-pins.json", {"host_runner": digest(Path(__file__)),
           "control/run_inner.py": digest(control / "run_inner.py"),
           "control/pytest.ini": digest(control / "pytest.ini"),
           "control/pins.json": digest(control / "pins.json")})
write_json(run / "start.json", {"status":"STARTING_SEQUENTIAL_MAX_ONE_CONTAINER",
           "grant_sha256":GRANT_SHA,"source_static_packet_sha256":PACKET_SHA,
           "source21_pins":expected,"scanner13_pins":scanner_pins,
           "missing_three_leg_order":["amd64-B","arm64-A","arm64-B"],
           "module":TEST,"forecast_only":53,"causal_checks_authorized":False})
print(json.dumps({"event":"START","directory":str(run)}),flush=True)
rows=[]
for architecture, leg in (("amd64","B"),("arm64","A"),("arm64","B")):
    assert pins(SOURCE)==expected and pins(snapshot)==expected and pins(HERE/"frozen-source21")==expected
    assert pins(scanner_root)==scanner_pins
    out=run/(architecture+"-"+leg)
    out.mkdir()
    image=grant["image_amd64" if architecture=="amd64" else "image_arm64"]
    name="atomic-new53-"+architecture+"-"+leg.lower()+"-"+uuid.uuid4().hex[:12]
    command=["docker","run","--rm","--pull=never","--name",name,
        "--label","codex.task=atomic-writer-private-new53","--platform","linux/"+architecture,
        "--network","none","--read-only","--user","1000:1000","--memory","512m",
        "--cap-drop","ALL","--security-opt","no-new-privileges",
        "--tmpfs","/tmp:rw,exec,mode=1777,size=268435456",
        "--tmpfs","/vault-test:rw,noexec,mode=0700,uid=1000,gid=1000,size=16777216",
        "--mount","type=bind,source="+str(snapshot)+",target=/prototype,readonly",
        "--mount","type=bind,source="+str(control)+",target=/control,readonly",
        "--workdir","/prototype","--env","PYTEST_DISABLE_PLUGIN_AUTOLOAD=1",
        "--env","LC_ALL="+("C" if leg=="A" else "C.UTF-8"),
        "--env","PYTHONUTF8="+("0" if leg=="A" else "1")]
    if leg=="B": command.extend(["--env","TZ=UTC"])
    command.extend(["--entrypoint","/opt/venv/bin/python",image,"-I","-B","-X",
                    "utf8="+("0" if leg=="A" else "1"),"/control/run_inner.py",leg,architecture])
    write_json(out/"start.json",{"command":command,"source21_pins":expected,"image":image})
    started=time.monotonic(); timed_out=False
    try:
        done=subprocess.run(command,capture_output=True,timeout=300,check=False)
        stdout,stderr,code=done.stdout,done.stderr,done.returncode
    except subprocess.TimeoutExpired as error:
        timed_out=True
        stdout,stderr,code=error.stdout or b"",error.stderr or b"",124
        killed=subprocess.run(["docker","kill",name],capture_output=True,check=False)
        (out/"timeout-kill-stdout.txt").write_bytes(killed.stdout)
        (out/"timeout-kill-stderr.txt").write_bytes(killed.stderr)
    (out/"stdout.txt").write_bytes(stdout)
    (out/"stderr.txt").write_bytes(stderr)
    matches=[line.split(b" ",1)[1] for line in stdout.splitlines()
             if line.startswith(b"ATOMIC_RUNTIME_RESULT ")]
    proof=json.loads(matches[0]) if len(matches)==1 else None
    if proof is not None:
        raw_report=base64.b64decode(proof.pop("junit_raw_base64"),validate=True)
        (out/"report.xml").write_bytes(raw_report)
        assert digest(out/"report.xml")==proof["junit_raw_sha256"]
        write_json(out/"proof.json",proof)
    source_exact=(pins(SOURCE)==expected and pins(snapshot)==expected
                  and pins(HERE/"frozen-source21")==expected and pins(scanner_root)==scanner_pins)
    vv_ids=[m.group(1).decode("utf-8") for m in
            re.finditer(rb"^(tests/safebox/vault/test_atomic_file_replace\.py::\S+) PASSED",stdout,re.MULTILINE)]
    green=(code==0 and proof is not None and proof["all53_passed_no_skips_errors"]
           and len(vv_ids)==len(set(vv_ids))==53
           and vv_ids==proof["collected_unique_nodeids"] and source_exact)
    receipt={"status":"GREEN_NEW53_ONLY" if green else "RED_STOP_REMAINING_LEGS",
        "architecture":architecture,"leg":leg,"image":image,"command":command,
        "exit":code,"timed_out":timed_out,"seconds":round(time.monotonic()-started,3),
        "stdout_sha256":digest(out/"stdout.txt"),"stderr_sha256":digest(out/"stderr.txt"),
        "raw_hash_semantics":"actual subprocess bytes; no text normalization",
        "source21_pins":expected,"source_frozen_scanners_before_after_exact":source_exact,
        "successful_unique_vv_nodeids":vv_ids,"proof":proof,
        "source_static_packet_sha256":PACKET_SHA,"grant_sha256":GRANT_SHA,
        "original_reader70_composition133_and_old_suites_executed":False,
        "causal_checks_executed":False,"actual_source_docs_memory_git_router_network_models_modified":False}
    write_json(out/"receipt.json",receipt)
    rows.append({"directory":out.name,"receipt_sha256":digest(out/"receipt.json"),
                 "status":receipt["status"],"exit":code,"seconds":receipt["seconds"],
                 "passed_unique_vv_count":len(vv_ids)})
    print(json.dumps({"event":"LEG_TERMINAL",**rows[-1]}),flush=True)
    if not green: break
complete=len(rows)==3 and all(row["status"]=="GREEN_NEW53_ONLY" for row in rows)
write_json(run/"terminal.json",{"status":"ALL_THREE_MISSING_GREEN_NEW_MODULE_ONLY" if complete else "RED_STOPPED",
    "legs":rows,"source21_pins":expected,"grant_sha256":GRANT_SHA,
    "source_static_packet_sha256":PACKET_SHA,"old_suites_or_causal_executed":False,
    "scope":"Private borrowed-FD/cooperative conditional mechanics; no public owner/actual acceptance."})
print(json.dumps({"event":"TERMINAL","directory":str(run),"complete_three_missing_green":complete,
                  "terminal_sha256":digest(run/"terminal.json")}),flush=True)
raise SystemExit(0 if complete else 1)
