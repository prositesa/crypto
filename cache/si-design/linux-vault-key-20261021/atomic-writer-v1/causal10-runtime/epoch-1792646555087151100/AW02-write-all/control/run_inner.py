import base64,hashlib,json,locale,os,platform,shutil,socket,sys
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
