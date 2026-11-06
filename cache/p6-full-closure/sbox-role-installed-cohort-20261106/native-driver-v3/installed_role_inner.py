"""Fixed native x86 installed-bootstrap component only; no target/release authority."""
import grp, hashlib, json, os, platform, pwd, runpy, stat, subprocess, sys, tarfile
from pathlib import Path

assert os.getresuid() == (0,0,0) and os.getpid()>0
assert platform.machine() == "x86_64" and sys.version_info[:3] == (3,14,8)
os.umask(0o022)
ROOT=Path("/work")
PACKET=Path("/cohort-artifacts")
PINS={'deploy/router/Dockerfile': '6878505742839ef6d55acd44dc2ce2771556c0305e7a80e10a4c526312af21b2', 'tests/unit/deploy/test_safebox_role.py': '4b34cc08d1d9acc4c98d8b6e4d3f085b03fcd9588e37f99bd9ccc5425c76eb27', 'scripts/linux_gate.py': '4cf03430f40d582f289270ebec281fad7d23b823905416c2f3b9979b29581fd8', 'deploy/router/supervisor.py': '7fcd9178e68b048ed5ab704f7b6c52a823101e4c5d04990377b8b4a25efc3407', 'deploy/router/supervisor_image.py': '7464e62b4d1e5b0d3888cdd4838052d6638b2db577bb3c484e2942ccc100c892', 'deploy/router/brain_spawn_helper.py': '5b73edeac54c39e81d887bdaf482088a9c28ceb31f57070aa8a95f6ca2da21d8', 'deploy/router/brain_root_policy.py': '4c8e992223b330f509f3fce6a710ca4d0d76fb93ce3b6932f8299513c08bed33', 'deploy/router/brain_release.py': 'a30f931241f1ff730fced91d7814930b4b694896fb956c37322c210f6ed9b3bb', 'deploy/router/brain_account_operations.py': 'fa50336be2ffec5de45458143d67af06946b4c3033f6bb9544eef315b3045459', 'deploy/router/brain_account_homes.py': 'e17a5a6ca2617b51ab48783c7fd4e100118cceec5e5d44502a211818fdd6d4a7', 'deploy/router/brain_clock_probe.py': '259b6ddff0f614e0e164498865614f6230748413c074484b558af55c678e9cf3', 'deploy/router/brain_startup.py': '7e031c05610546e5cdf60039a04887d46a4248d0bf8aace80aa4fc1d633abe68', 'deploy/router/brain_runtime_policy.py': '965ec5801a1e2a48e27971c843867e3c15dcb36c6aaa0c45c0e0dd2f6d108d59', 'deploy/router/brain_startup_coordinator.py': '1354689f8e0a3b00317fc172b6eb945da001b2ab5f5cd41afcd7492b8bc9041f'}
ARTIFACTS={'safebox.lock': {'sha256': '3543514eb79cd5cc7a8631efc1b71f93b0e33c3cee69e63886ca13f76944f98d', 'size': 2443}, 'trader_safebox_bootstrap-0-py3-none-any.whl': {'sha256': '3be3b0b31f79caf28fa9c63ba738ecd84f1fb6f39a34cdabcc3849e6dadd17bf', 'size': 2117410}, 'source.json': {'sha256': 'be173afc1f5d13f25922179ed85a2bb4b3d3ac2be25ef35709ea2a64f85d139c', 'size': 19335}, 'cffi-2.1.1-cp314-cp314-manylinux2014_x86_64.manylinux_2_17_x86_64.whl': {'sha256': 'b0431303acaea1089ad4b3e9ce4e6518193def1118d4073ca848635ee4ea2e96', 'size': 221525}, 'cryptography-50.0.2-cp311-abi3-manylinux_2_34_x86_64.whl': {'sha256': '9dab55f57c74c3cad24c323bacbbd04be4705ba6eb0d92e920b1fc4837ed5079', 'size': 4752576}, 'pycparser-3.0-py3-none-any.whl': {'sha256': 'b727414169a36b7d524c1c3e31839a521725078d7b2ff038656844266160a992', 'size': 48172}, 'websockets-17.2-cp314-cp314-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl': {'sha256': '42cbca10f82a8b2fb1536e8a0830ca6ceeb6bb3d8d64b766e0795369135654a8', 'size': 225430}}
assert hashlib.sha256((PACKET/"ARTIFACT_PACKET.json").read_bytes()).hexdigest()=="0c6ecab5c193b79316ede78f1929c754543b76c0b9051aa9d497083b40292d63"
SOURCES={name:(ROOT/name).read_bytes() for name in PINS}
for name,pin in PINS.items():
    assert hashlib.sha256(SOURCES[name]).hexdigest()==pin
PAYLOADS={name:(PACKET/name).read_bytes() for name in ARTIFACTS}
for name,row in ARTIFACTS.items():
    data=PAYLOADS[name]
    assert len(data)==row["size"] and hashlib.sha256(data).hexdigest()==row["sha256"]
# Container-only absent fixed destinations. Never overwrite an existing installation.
for path in ("/usr/local/lib/trader-vps","/opt/wheels","/opt/bootstrap","/opt/sbox-bootstrap","/run/sbox-local","/run/trader-image-control"):
    assert not os.path.lexists(path), "fixed destination was not absent"
for function in (pwd.getpwuid,grp.getgrgid):
    try:
        function(1010)
    except KeyError:
        pass
    else:
        raise AssertionError("UID/GID1010 already installed")

def copy_new(data,destination,mode):
    fd=os.open(destination,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,mode)
    try:
        remaining=memoryview(data)
        while remaining:
            count=os.write(fd,remaining)
            assert count>0
            remaining=remaining[count:]
        os.fchmod(fd,mode)
        os.fsync(fd)
    finally:
        os.close(fd)
    info=Path(destination).lstat()
    assert stat.S_ISREG(info.st_mode) and info.st_uid==0 and info.st_nlink==1
    assert stat.S_IMODE(info.st_mode)==mode
    assert Path(destination).read_bytes()==data

# Docker COPY layer semantics: actual source/payload, Root-owned fixed modes, no aliases.
Path("/usr/local/lib/trader-vps").mkdir(mode=0o755)
COPY_MODES={'supervisor.py': 420, 'supervisor_image.py': 420, 'brain_spawn_helper.py': 420, 'brain_root_policy.py': 420, 'brain_release.py': 420, 'brain_account_operations.py': 420, 'brain_account_homes.py': 365, 'brain_clock_probe.py': 365, 'brain_startup.py': 420, 'brain_runtime_policy.py': 420, 'brain_startup_coordinator.py': 420}
for name,mode in COPY_MODES.items():
    copy_new(SOURCES["deploy/router/"+name],"/usr/local/lib/trader-vps/"+name,mode)
Path("/opt/wheels").mkdir(mode=0o755)
Path("/opt/wheels/safebox").mkdir(mode=0o755)
Path("/opt/bootstrap").mkdir(mode=0o755)
Path("/opt/sbox-bootstrap").mkdir(mode=0o755)
for name in ARTIFACTS:
    if name=="safebox.lock": destination="/opt/wheels/safebox.lock"
    elif name=="source.json": destination="/opt/sbox-bootstrap/source.json"
    elif name=="trader_safebox_bootstrap-0-py3-none-any.whl": destination="/opt/bootstrap/"+name
    else: destination="/opt/wheels/safebox/"+name
    copy_new(PAYLOADS[name],destination,0o444)
# Execute ONLY the exact captured Docker RUN instruction for this installed cohort.
physical=SOURCES["deploy/router/Dockerfile"].decode("utf-8")
logical=[]; current=""
for line in physical.splitlines():
    current += line[:-1] if line.endswith("\\") else line
    if not line.endswith("\\"):
        logical.append(current); current=""
assert current==""
commands=[line.removeprefix("RUN ") for line in logical
          if line.startswith("RUN ") and "groupadd --gid 1010 sbox;" in line]
assert len(commands)==1
command=commands[0]
assert "python3 -I -B -m venv --copies --without-pip /opt/sbox-bootstrap/venv" in command
assert "--no-index --no-deps --no-compile --require-hashes" in command
assert "--no-index --no-deps --no-compile /opt/bootstrap/" in command
assert "find /opt/sbox-bootstrap -type d -exec chmod 0555" in command
subprocess.run(("/bin/sh","-ec",command),check=True,timeout=120,
    env={"PATH":"/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin","HOME":"/"})
# ABI/import compatibility is observed by the actual isolated installed interpreter.
probe=("import importlib,pathlib; root=pathlib.Path('/opt/sbox-bootstrap/venv/lib/python3.14/site-packages'); "
       "names=('cffi','_cffi_backend','cryptography.hazmat.bindings._rust','pycparser','websockets'); "
       "modules=[importlib.import_module(name) for name in names]; "
       "assert all(pathlib.Path(module.__file__).resolve().is_relative_to(root) for module in modules)")
subprocess.run(("/opt/sbox-bootstrap/venv/bin/python","-I","-B","-c",probe),
               check=True,timeout=60,
               env={"PATH":"/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin","HOME":"/"})
site=Path("/opt/sbox-bootstrap/venv/lib/python3.14/site-packages")
assert site.is_dir() and site.lstat().st_uid==0
# Test process sees the real installed SafeBox before the gate's editable source path.
# Product child uses its own installed isolated interpreter through actual IMAGE code.
assert not any(name=="trader_safebox" or name.startswith("trader_safebox.") for name in sys.modules)
sys.path.insert(0,str(site)); sys.path.insert(1,"/work")
import trader_safebox
assert Path(trader_safebox.__file__).resolve()==site/"trader_safebox/__init__.py"
assert not Path(trader_safebox.__file__).resolve().is_relative_to(ROOT)
module="tests.unit.deploy.test_safebox_role"
sys.argv=[module,"--root-sbox-role"]
try:
    try:
        runpy.run_module(module,run_name="__main__")
    except subprocess.CalledProcessError as error:
        # The unchanged manual test invokes this exact captured command BEFORE public KAT read.
        expected=(sys.executable,"-I","-B","/usr/local/lib/trader-vps/supervisor_image.py","--prepare-role","sbox")
        if error.cmd == expected:
            raw=error.stderr
            if isinstance(raw,bytes):
                print(json.dumps({"status":"PREPARE_ROLE_BEFORE_KAT_REFUSED_DIAGNOSTIC_ONLY",
                    "stderr_prefix":raw[:2048].decode("utf-8",errors="replace"),
                    "truncated":len(raw)>2048}),flush=True)
        raise
    except SystemExit as outcome:
        if type(outcome.code) is not int or outcome.code!=0:
            raise
finally:
    # Only fixed freshly-created Role/runtime metadata; never vault/key/credential paths.
    with tarfile.open("/evidence/retained-role-metadata.tar","w",format=tarfile.PAX_FORMAT) as archive:
        for fixed in ("/run/trader-image-control","/run/sbox-local"):
            path=Path(fixed)
            if path.is_dir() and not path.is_symlink():
                archive.add(path,arcname=path.name,recursive=True)
assert not Path("/run/sbox-local/root.sock").exists()
for name,pin in PINS.items():
    assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==pin
for name,row in ARTIFACTS.items():
    assert hashlib.sha256((PACKET/name).read_bytes()).hexdigest()==row["sha256"]
print(json.dumps({"status":"INSTALLED_SBOX_COHORT_COMPONENT_ONLY_PASS",
    "controls":["fixed-destinations-absent","actual-source-copy-layer","actual-native4-locked-run-layer","native-four-imported","installed-safebox-import","original-root-sbox-role","endpoint-retired"],
    "source_head":"34f648edbed67523d403e46158f78e0b23d73297",
    "slot_or_initialization_accepted":False,"image_or_release_accepted":False,
    "arm_target_accepted":False}),flush=True)
