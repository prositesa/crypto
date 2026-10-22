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
