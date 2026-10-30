"""Prepared postrepair Root6 bounded control template. ROOT alone finalizes/executes it.

No source freeze, Git, router, extra capability, native substitute or provider
operation is performed. The supplied frozen directory must already be qualified.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import re
import stat
import subprocess
import sys
import time
from pathlib import Path

PROJECT = Path("C:/Users/NSDAA/CRYPTO")
CACHE = PROJECT / ".cache/p6-full-closure"
HERE = CACHE / "installed-projection-v1/helper-generation-source-v1/root6-native-driver"
TAG = "trader-linux-test:c4c2f8cdce5c"
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
PINS = {'deploy/router/supervisor.py': '788a29f54ee945d3e8327df116557dd1b169d9e47d2f1885bd999cd52ed6dd04', 'deploy/router/supervisor_image.py': '110af082072e1a619bc0cd35f75b4d109b08413490b7b39bf14deea1e397d25f', 'scripts/linux_gate.py': 'd51039f5b44fdb679f97dad2514e31e743c3b43f137c94e1c1e529c00b830b67', 'tests/unit/deploy/test_brain_helper_barrier.py': '5271f5b5debc4980e671baefe3c49ddf9277278e6153600df91b85118ca13667', 'tests/unit/deploy/test_supervisor.py': 'aec6dd2055a359477ee237e2bdecd9c99869d9d829923f3c3856a46b86149bf6', 'deploy/router/brain_spawn_helper.py': '8d14ef14c623aa941fb83135bb16ad5978c9d043be5a9905fb2435b0eae4ff8f'}
CASES = ("brain", "brain-ssh", "vps", "core", "ready", "refused")
MANIFEST_TARGET = "/root-state-frozen-manifest.json"

CONTAINER_DRIVER = "\nfrom pathlib import Path\nimport errno,hashlib,json,os,runpy,stat,sys\nsys.dont_write_bytecode=True\nsys.path.insert(0,'/work')\ndef closed_hook(_kind,error,_tb):\n    name=type(error).__name__\n    allowed={'AssertionError','RuntimeError','OSError','PermissionError','FileNotFoundError','ValueError','TypeError','KeyError','ImportError','AttributeError','KeyboardInterrupt'}\n    print(json.dumps({'status':'ROOT_STATE_DRIVER_EXCEPTION','exception_class':name if name in allowed else 'UNLISTED_EXCEPTION','provider_calls':0,'phase_ready':False}),flush=True)\nsys.excepthook=closed_hook\nexpected_manifest,expected_head,expected_archive,expected_count=sys.argv[1:]\nmanifest_path=Path('/root-state-frozen-manifest.json')\nmanifest_raw=manifest_path.read_bytes()\nassert hashlib.sha256(manifest_raw).hexdigest()==expected_manifest\nmanifest=json.loads(manifest_raw.decode('utf-8'))\nassert manifest['head']==expected_head and manifest['archive_sha256']==expected_archive and manifest['file_count']==int(expected_count)\nassert sys.version.split()[0]=='3.14.8' and os.uname().machine=='x86_64'\nwork=Path('/work')\nPINS={'deploy/router/supervisor.py': '788a29f54ee945d3e8327df116557dd1b169d9e47d2f1885bd999cd52ed6dd04', 'deploy/router/supervisor_image.py': '110af082072e1a619bc0cd35f75b4d109b08413490b7b39bf14deea1e397d25f', 'scripts/linux_gate.py': 'd51039f5b44fdb679f97dad2514e31e743c3b43f137c94e1c1e529c00b830b67', 'tests/unit/deploy/test_brain_helper_barrier.py': '5271f5b5debc4980e671baefe3c49ddf9277278e6153600df91b85118ca13667', 'tests/unit/deploy/test_supervisor.py': 'aec6dd2055a359477ee237e2bdecd9c99869d9d829923f3c3856a46b86149bf6', 'deploy/router/brain_spawn_helper.py': '8d14ef14c623aa941fb83135bb16ad5978c9d043be5a9905fb2435b0eae4ff8f'}\ndef digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()\ndef identity():\n    changed=[name for name,pin in manifest['files'].items() if digest(work/name)!=pin]\n    assert not changed\n    assert hashlib.sha256(manifest_path.read_bytes()).hexdigest()==expected_manifest\n    for name,pin in PINS.items():assert digest(work/name)==pin and digest(Path('/src')/name)==pin\ndef root_identity():\n    fields={line.split(':',1)[0]:line.split(':',1)[1].strip() for line in Path('/proc/self/status').read_text(encoding='ascii').splitlines() if ':' in line}\n    assert os.getresuid()==(0,0,0) and os.getresgid()==(0,0,0)\n    assert fields.get('CapEff')==fields.get('CapBnd')=='00000000a80425fb'\n    return {'pid':os.getpid(),'uid':list(os.getresuid()),'gid':list(os.getresgid()),'cap_eff':fields['CapEff'],'cap_bnd':fields['CapBnd']}\ndef children():\n    raw=Path(f'/proc/self/task/{os.getpid()}/children').read_text(encoding='ascii')\n    return tuple(int(value) for value in raw.split())\ndef no_owned_waitable_children():\n    try:observed=os.waitpid(-1,os.WNOHANG)\n    except ChildProcessError:return\n    raise AssertionError('owned waitable child remains')\ndef descriptor_identity():\n    result={}\n    vanished=[]\n    for name in os.listdir('/proc/self/fd'):\n        assert name.isascii() and name.isdecimal()\n        fd=int(name)\n        try:info=os.fstat(fd)\n        except OSError as error:\n            assert error.errno==errno.EBADF\n            vanished.append(fd)\n        else:result[str(fd)]=[info.st_dev,info.st_ino,info.st_mode,info.st_uid,info.st_gid,info.st_nlink,info.st_rdev]\n    assert len(vanished)<=1  # the closed directory stream used by listdir itself\n    return result\ndef protected_identity():\n    # The input is a real read-only /src mount. /work is the original gate's\n    # disposable snapshot, never represented as product installation custody.\n    assert os.statvfs('/src').f_flag & os.ST_RDONLY\n    result={}\n    for top in (Path('/src'),work):\n        for name,pin in PINS.items():\n            path=top/name\n            assert path.resolve(strict=True)==path\n            before=path.lstat()\n            assert stat.S_ISREG(before.st_mode) and before.st_nlink==1 and 0<before.st_size<=1024*1024\n            fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)\n            try:\n                held=os.fstat(fd)\n                key=lambda info:[info.st_dev,info.st_ino,info.st_mode,info.st_uid,info.st_gid,info.st_nlink,info.st_size,info.st_mtime_ns,info.st_ctime_ns]\n                assert key(held)==key(before)\n                chunks=[]\n                remaining=before.st_size\n                while remaining:\n                    part=os.read(fd,min(8192,remaining))\n                    assert part\n                    chunks.append(part)\n                    remaining-=len(part)\n                assert not os.read(fd,1)\n                assert hashlib.sha256(b''.join(chunks)).hexdigest()==pin\n                assert key(os.fstat(fd))==key(before)==key(path.lstat())\n                result[str(path)]=key(before)\n            finally:os.close(fd)\n    return result\nidentity()\nroot_before=root_identity()\nprotected_before=protected_identity()\nassert children()==()\nno_owned_waitable_children()\nfixtures=(Path(f'/run/brain-state-barrier-fixture-{os.getpid()}'),Path(f'/run/brain-helper-startup-fixture-{os.getpid()}'))\nassert all(not os.path.lexists(path) for path in fixtures)\nfd_before=descriptor_identity()\nprint(json.dumps({'status':'ROOT_STATE_PRECONDITIONS','root':root_before,'python':sys.version.split()[0],'machine':os.uname().machine,'source_head':expected_head,'source_archive':expected_archive,'test_sha256':PINS['tests/unit/deploy/test_brain_helper_barrier.py'],'kernel_sha256':PINS['deploy/router/supervisor.py'],'source_readonly':bool(os.statvfs('/src').f_flag & os.ST_RDONLY),'protected_source_identity':protected_before,'fixture_paths':[str(path) for path in fixtures],'fixture_preexisting':False,'provider_calls':0}),flush=True)\nauthored_returned=False\nstate_returned=False\nstartup_returned=False\nhad_failure=False\nmodule='tests.unit.deploy.test_brain_helper_barrier'\ntry:\n    try:\n        namespace=runpy.run_module(module,run_name='p6_frozen_root_state_control')\n        control=namespace['_native_root_state_control']\n        startup=namespace['_native_helper_ready_control']\n        assert callable(control) and control.__code__.co_filename=='/work/tests/unit/deploy/test_brain_helper_barrier.py'\n        assert callable(startup) and startup.__code__.co_filename=='/work/tests/unit/deploy/test_brain_helper_barrier.py'\n        assert Path(namespace['sup'].__file__).resolve()==work/'deploy/router/supervisor.py'\n        assert Path(namespace['image'].__file__).resolve()==work/'deploy/router/supervisor_image.py'\n        identity()\n        control()  # exactly the unchanged original closed four-case function\n        state_returned=True\n        assert children()==() and all(not os.path.lexists(path) for path in fixtures)\n        no_owned_waitable_children()\n        assert descriptor_identity()==fd_before and root_identity()==root_before\n        assert protected_identity()==protected_before\n        identity()\n        startup()  # exactly the authored two-case Root startup/sweep/marker control\n        startup_returned=True\n        authored_returned=True\n    except BaseException:\n        had_failure=True\n        raise\nfinally:\n    complete=False\n    after_children=None\n    fd_after=None\n    root_after=None\n    protected_after=None\n    source_held=False\n    fixture_absent=False\n    try:\n        after_children=children()\n        no_owned_waitable_children()\n        fixture_absent=all(not os.path.lexists(path) for path in fixtures)\n        identity()\n        source_held=True\n        protected_after=protected_identity()\n        root_after=root_identity()\n        fd_after=descriptor_identity()\n        complete=(after_children==() and fixture_absent and source_held and protected_after==protected_before and root_after==root_before and fd_after==fd_before)\n    except BaseException as cleanup_error:\n        closed_hook(type(cleanup_error),cleanup_error,None)\n    print(json.dumps({'status':'ROOT6_DRIVER_FINAL','authored_returned':authored_returned,'state_returned':state_returned,'startup_returned':startup_returned,'original_failure_reraised':had_failure,'controls_requested':6,'root_before':root_before,'root_after':root_after,'children_before':[],'children_after':None if after_children is None else list(after_children),'actual_child_wait_complete':complete,'fd_before':fd_before,'fd_after':fd_after,'fd_identity_held':fd_before==fd_after,'source_identity_held':source_held,'protected_source_identity_before':protected_before,'protected_source_identity_after':protected_after,'protected_source_identity_held':protected_after==protected_before,'fixture_removed':fixture_absent,'native_cleanup_complete':complete,'service_children_acceptance':False,'provider_calls':0,'phase_ready':False,'target_or_P0_acceptance':False}),flush=True)\n    if not had_failure and not complete:raise RuntimeError('ROOT_STATE_CLEANUP_UNCONFIRMED')\n"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def image_id() -> str:
    return subprocess.check_output(
        ["docker", "image", "inspect", TAG, "--format", "{{.Id}}"], encoding="utf-8"
    ).strip()


def validate_source(frozen: Path, manifest: dict[str, object], expected_head: str) -> None:
    source = frozen / "source"
    assert not source.is_symlink() and source.resolve().parent == frozen
    for name in ("manifest.json", "frozen.zip"):
        item = frozen / name
        assert stat.S_ISREG(item.lstat().st_mode) and not item.is_symlink()
    assert manifest["head"] == expected_head and re.fullmatch(r"[0-9a-f]{40}", expected_head)
    assert manifest["all_git_blobs_match"] is True
    files = manifest["files"]
    assert type(files) is dict and len(files) == manifest["file_count"]
    actual = set()
    for entry in source.rglob("*"):
        assert not entry.is_symlink() and not entry.is_junction()
        details = entry.lstat()
        assert stat.S_ISDIR(details.st_mode) or stat.S_ISREG(details.st_mode)
        if stat.S_ISREG(details.st_mode):
            actual.add(entry.relative_to(source).as_posix())
    assert actual == set(files), (sorted(actual - set(files)), sorted(set(files) - actual))
    for name, pin in files.items():
        assert type(name) is str and not name.startswith("/") and "\\" not in name
        assert all(part not in {"", ".", ".."} for part in name.split("/"))
        path = source / name
        assert source.resolve() in path.resolve().parents
        for parent in path.parents:
            if parent == source:
                break
            assert stat.S_ISDIR(parent.lstat().st_mode) and not parent.is_symlink()
        assert stat.S_ISREG(path.lstat().st_mode) and not path.is_symlink()
        assert sha(path) == pin, name
    assert sha(frozen / "frozen.zip") == manifest["archive_sha256"]
    for name, pin in PINS.items():
        assert files.get(name) == pin and sha(source / name) == pin, name
    test = ast.parse((source / "tests/unit/deploy/test_brain_helper_barrier.py").read_text(encoding="utf-8"))
    names = {n.name for n in test.body if isinstance(n, ast.FunctionDef)}
    assert {"_native_root_state_control", "_root_state_case", "_root_state_child", "_root_state_specs", "_native_helper_ready_control", "_native_startup_case", "_native_startup_child"} <= names


def run_owned_slot(spec, log: Path, timeout_s: int, gate, label: str):
    """Same six semaphore names; create/start/cleanup ONLY our returned full ID."""
    assert gate.SLOT_COUNT == 6 and gate.SLOT_PREFIX == "trader-linux-slot-"
    assert gate.SLOT_WAIT_S == 7200 and gate.SLOT_POLL_S == 10
    expected_owner = label
    inspect_format = ('{"id":{{json .Id}},"name":{{json .Name}},"image":{{json .Image}},'
                      '"state":{{json .State.Status}},"running":{{json .State.Running}},'
                      '"exit_code":{{json .State.ExitCode}},"oom":{{json .State.OOMKilled}},'
                      '"user":{{json .Config.User}},"owner":{{json (index .Config.Labels "trader.root-audit.owner")}},'
                      '"label":{{json (index .Config.Labels "trader.linux-gate.label")}},'
                      '"step":{{json (index .Config.Labels "trader.linux-gate.step")}},'
                      '"network":{{json .HostConfig.NetworkMode}},"memory":{{json .HostConfig.Memory}},'
                      '"privileged":{{json .HostConfig.Privileged}},"cap_add":{{json .HostConfig.CapAdd}},'
                      '"security_opt":{{json .HostConfig.SecurityOpt}},"auto_remove":{{json .HostConfig.AutoRemove}}}')
    ownership = {"owner":expected_owner,"owned_id":None,"slot":None,"created":False,
                 "started_immediately":False,"removed":False,"cleanup_completed":False,
                 "foreign_touches":0,"same_official_slots":6,"native_timeout_s":timeout_s,
                 "slot_wait_bound_s":gate.SLOT_WAIT_S,"auto_remove":False}
    report = log.parent / "owned-container.json"
    started = time.monotonic()
    deadline = started + gate.SLOT_WAIT_S
    owned_id = None
    slot = None
    process = None
    exit_code = None
    timed_out = False
    stdout_handle = None

    def docker(argv, timeout=30):
        return subprocess.run(argv,capture_output=True,text=True,encoding="utf-8",
                              errors="replace",check=False,timeout=timeout)

    def inspect_owned():
        assert owned_id is not None and re.fullmatch(r"[0-9a-f]{64}",owned_id)
        done = docker(["docker","inspect","--format",inspect_format,owned_id])
        if done.returncode != 0:
            raise RuntimeError("OWNED_CONTAINER_INSPECT_UNAVAILABLE")
        row = json.loads(done.stdout)
        assert row["id"] == owned_id and row["name"] == "/" + slot
        assert row["owner"] == expected_owner and row["label"] == label
        assert row["step"] == "native-root6-control"
        assert row["image"] == IMAGE and row["user"] == "0:0"
        assert row["network"] == "none" and row["memory"] == 4*1024**3
        assert row["privileged"] is False and row["auto_remove"] is False
        assert row["cap_add"] in (None,[]) and row["security_opt"] in (None,[])
        return row

    try:
        # Docker create is the atomic semaphore; busy foreign names are never
        # inspected, stopped, removed, or passed to a stale-lock sweeper here.
        stdout_handle = log.open("wb")
        while owned_id is None:
            for index in range(6):
                if time.monotonic() >= deadline:
                    raise RuntimeError("ROOT_AUDIT_ALL_SLOTS_BUSY_WINDOW_EXHAUSTED")
                candidate = "trader-linux-slot-" + str(index)
                argv = gate.create_args(spec,candidate)
                assert argv.count("--rm") == 1
                argv.remove("--rm")  # retain for immediate exited-ID inspect+rm
                created = docker(argv)
                if created.returncode == 0:
                    value = created.stdout.strip()
                    if re.fullmatch(r"[0-9a-f]{64}",value) is None:
                        raise RuntimeError("ROOT_AUDIT_CREATE_ID_UNAVAILABLE")
                    owned_id,slot = value,candidate
                    # Start immediately, before receipt writes or other probes.
                    process = subprocess.Popen(["docker","start","--attach",owned_id],
                                               stdout=stdout_handle,stderr=subprocess.STDOUT)
                    ownership.update(owned_id=owned_id,slot=slot,created=True,
                                     started_immediately=True,create_argv=argv)
                    report.write_text(json.dumps(ownership,indent=2)+"\n",encoding="utf-8",newline="\n")
                    break
                if "already in use" not in created.stderr:
                    raise RuntimeError("ROOT_AUDIT_CREATE_REFUSED")
            if owned_id is None:
                elapsed = int((time.monotonic()-started)*1000)
                (log.parent/"slot-progress.json").write_text(json.dumps({"status":"WAITING_SAME_SIX_OFFICIAL_SLOTS","elapsed_ms":elapsed,"wait_bound_s":7200,"foreign_touches":0})+"\n",encoding="utf-8",newline="\n")
                time.sleep(min(10,max(0,deadline-time.monotonic())))
        try:
            exit_code = process.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            row = inspect_owned()
            ownership["timeout_observation"] = row
            if row["running"]:
                docker(["docker","kill",owned_id])
            try:exit_code = process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                process.terminate()
                try:process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill();process.wait(timeout=5)
                raise RuntimeError("OWNED_ATTACH_DID_NOT_FINISH") from None
    finally:
        # Capture/inspect/remove our full ID immediately, BEFORE caller's slow
        # all-source/ZIP hashes. A foreign stale sweeper race is not success.
        if owned_id is not None:
            try:
                observed = inspect_owned()
                ownership["immediate_inspect"] = observed
                if observed["running"]:
                    docker(["docker","kill",owned_id])
                    if process is not None:
                        try:process.wait(timeout=30)
                        except subprocess.TimeoutExpired:
                            process.terminate()
                            try:process.wait(timeout=5)
                            except subprocess.TimeoutExpired:
                                process.kill();process.wait(timeout=5)
                    observed = inspect_owned()
                    ownership["after_owned_kill_inspect"] = observed
                assert observed["state"] in {"created","exited","dead"} and not observed["running"]
                removed = docker(["docker","rm","--volumes",owned_id])
                ownership["remove_exit"] = removed.returncode
                assert removed.returncode == 0
                absent = docker(["docker","inspect",owned_id])
                ownership["removed"] = (
                    absent.returncode == 1
                    and absent.stdout.strip() == "[]"
                    and absent.stderr.strip().endswith(owned_id)
                    and absent.stderr.strip().casefold()
                    == ("error: no such object: " + owned_id).casefold()
                )
                ownership["cleanup_completed"] = ownership["removed"]
            except BaseException as cleanup_error:
                ownership["cleanup_error_type"] = type(cleanup_error).__name__
                ownership["cleanup_completed"] = False
        if stdout_handle is not None:
            stdout_handle.close()
        ownership["attach_exit"] = exit_code
        ownership["timed_out"] = timed_out
        ownership["slot_wait_elapsed_ms"] = int((time.monotonic()-started)*1000)
        report.write_text(json.dumps(ownership,indent=2)+"\n",encoding="utf-8",newline="\n")
    if not ownership["cleanup_completed"]:
        raise RuntimeError("OWNED_ROOT_AUDIT_CLEANUP_UNCONFIRMED")
    text = log.read_text(encoding="utf-8",errors="replace")
    try:result = gate.find_result(text)
    except ValueError:result = None
    return gate.ContainerOutcome(slot,exit_code,log,result,timed_out),ownership


def load_frozen_proof():
    path = HERE / "frozen-proof.json"
    if not path.is_file():
        raise RuntimeError("ROOT6_FINAL_FROZEN_METADATA_REQUIRED")
    value = json.loads(path.read_text(encoding="utf-8"))
    assert type(value) is dict and set(value) == {"format","frozen","head","archive_sha256","manifest_sha256","file_count","runner_sha256","inner_sha256","critical_pins","root4_ast_proof_sha256"}
    assert value["format"] == "p6.root6-finalized-frozen.v1"
    assert all(type(value[k]) is str and re.fullmatch(r"[0-9a-f]{64}",value[k]) for k in ("archive_sha256","manifest_sha256","runner_sha256","inner_sha256","root4_ast_proof_sha256"))
    assert type(value["head"]) is str and re.fullmatch(r"[0-9a-f]{40}",value["head"])
    assert type(value["file_count"]) is int and value["file_count"] > 0
    assert type(value["frozen"]) is str and value["critical_pins"] == PINS
    assert sha(Path(__file__)) == value["runner_sha256"]
    assert hashlib.sha256(CONTAINER_DRIVER.encode("utf-8")).hexdigest() == value["inner_sha256"]
    assert sha(HERE / "root4-six-functions-AST.json") == value["root4_ast_proof_sha256"]
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frozen", type=Path, required=True)
    parser.add_argument("--expected-head", required=True)
    parser.add_argument("--label", required=True)
    args = parser.parse_args()
    metadata = load_frozen_proof()  # BEFORE Docker/image/slot operations; no guessed freeze.
    frozen = args.frozen.resolve(strict=True)
    assert CACHE.resolve() in frozen.parents and (frozen / "source").is_dir()
    assert str(frozen) == metadata["frozen"] and args.expected_head == metadata["head"]
    assert re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", args.label)
    manifest_raw = (frozen / "manifest.json").read_bytes()
    manifest = json.loads(manifest_raw.decode("utf-8"))
    validate_source(frozen, manifest, args.expected_head)
    assert manifest["file_count"] == metadata["file_count"]
    assert manifest["archive_sha256"] == metadata["archive_sha256"]
    assert hashlib.sha256(manifest_raw).hexdigest() == metadata["manifest_sha256"]
    manifest_sha = hashlib.sha256(manifest_raw).hexdigest()
    image_before = image_id()
    assert image_before == IMAGE
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("p6_clock_probe_frozen_gate", frozen / "source/scripts/linux_gate.py")
    assert spec is not None and spec.loader is not None
    gate = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = gate
    spec.loader.exec_module(gate)
    gate.validate_label(args.label)
    out = HERE / args.label
    out.mkdir()  # Exclusive evidence: never overwrite another attempt or its failure.
    container = gate.ContainerSpec(
        image=TAG,
        command=gate.inner_command("run", rest=(gate.VENV_PYTHON, "-I", "-B", "-c", CONTAINER_DRIVER,
                                              manifest_sha, args.expected_head, manifest["archive_sha256"], str(manifest["file_count"]))),
        user="0:0", network=False,
        mounts=(gate.source_mount(frozen / "source"), gate.Mount(target=gate.SCRATCH),
                gate.Mount(target=MANIFEST_TARGET, source=str(frozen / "manifest.json"), kind="bind", readonly=True)),
        labels=((gate.LABEL_KEY,"1"),(gate.LABEL_KEY+".label",args.label),(gate.LABEL_KEY+".step","native-root6-control"),("trader.root-audit.owner",args.label)),
    )
    argv = gate.create_args(container, "trader-linux-slot-0")
    assert argv.count("--rm") == 1
    argv.remove("--rm")
    assert container.platform == "linux/amd64" and container.user == "0:0" and not container.network
    assert "--privileged" not in argv and "--cap-add" not in argv and "--security-opt" not in argv
    assert argv[argv.index("--network") + 1] == "none"
    receipt = {
        "state":"RUNNING", "qualified":False, "head":args.expected_head,
        "archive_sha256":manifest["archive_sha256"], "file_count":manifest["file_count"],
        "manifest_sha256":manifest_sha, "image_before":image_before, "runner_sha256":sha(Path(__file__)),
        "label":args.label, "cases":list(CASES), "docker_create_argv_template":argv, "extra_capabilities":[],
        "scope":"Actual postrepair Root6 bounded controls only. Synthetic releases/paths/startup refusal cut; no paid/version/clock/login/provider/service/P0/phase acceptance.",
    }
    result_path = out / "result.json"
    result_path.write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8",newline="\n")
    completed = None
    ownership = None
    try:
        completed,ownership = run_owned_slot(container,out / "raw.log",300,gate,args.label)
    finally:
        owned_path = out / "owned-container.json"
        if owned_path.exists():
            receipt["owned_container"] = json.loads(owned_path.read_text(encoding="utf-8"))
            receipt["docker_create_argv"] = receipt["owned_container"].get("create_argv")
        try:
            validate_source(frozen, manifest, args.expected_head)
            assert (frozen / "manifest.json").read_bytes() == manifest_raw
            receipt["source_zip_manifest_before_after_held"] = True
        except BaseException:
            receipt["source_zip_manifest_before_after_held"] = False
        try:
            receipt["image_after"] = image_id()
        except BaseException:
            receipt["image_after"] = None
        if completed is None:
            receipt["state"] = "INTERRUPTED_OR_INFRA_PRESERVED"
        result_path.write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8",newline="\n")
    raw = (out / "raw.log").read_text(encoding="utf-8",errors="replace")
    objects=[]
    for line in raw.splitlines():
        if line.startswith("{"):
            try:objects.append(json.loads(line))
            except ValueError:pass
    state_proofs=[]
    startup_proofs=[]
    state_marker_count=sum(line.startswith("BRAIN_ROOT_STATE_PROOF ") for line in raw.splitlines())
    startup_marker_count=sum(line.startswith("BRAIN_HELPER_STARTUP_PROOF ") for line in raw.splitlines())
    for line in raw.splitlines():
        for marker,rows_out in (("BRAIN_ROOT_STATE_PROOF ",state_proofs),("BRAIN_HELPER_STARTUP_PROOF ",startup_proofs)):
            if line.startswith(marker):
                try:rows_out.append(json.loads(line[len(marker):]))
                except ValueError:pass
    finals=[v for v in objects if v.get("status")=="ROOT6_DRIVER_FINAL"]
    preconditions=[v for v in objects if v.get("status")=="ROOT_STATE_PRECONDITIONS"]
    native=completed.result or {}
    snapshot=native.get("steps",{}).get("snapshot",{})
    resources_held=bool(
        not completed.timed_out and ownership is not None and ownership["cleanup_completed"] and ownership["removed"]
        and ownership["created"] and ownership["started_immediately"] and ownership["foreign_touches"]==0
        and ownership["immediate_inspect"]["exit_code"]==completed.exit_code and not ownership["immediate_inspect"]["oom"]
        and ownership["immediate_inspect"]["state"]=="exited" and "after_owned_kill_inspect" not in ownership and "timeout_observation" not in ownership
        and receipt["source_zip_manifest_before_after_held"] and receipt["image_after"]==image_before
        and native.get("python")=="3.14.8" and native.get("machine")=="x86_64"
        and snapshot.get("files")==metadata["file_count"] and snapshot.get("skipped")==0
        and len(preconditions)==1 and preconditions[0]["root"]["uid"]==preconditions[0]["root"]["gid"]==[0,0,0]
        and preconditions[0]["root"]["cap_eff"]==preconditions[0]["root"]["cap_bnd"]=="00000000a80425fb"
        and preconditions[0]["source_readonly"] and not preconditions[0]["fixture_preexisting"]
        and len(finals)==1 and finals[0]["controls_requested"]==6 and finals[0]["native_cleanup_complete"]
        and finals[0]["authored_returned"] and finals[0]["state_returned"] and finals[0]["startup_returned"]
        and not finals[0]["original_failure_reraised"]
        and finals[0]["root_before"]==finals[0]["root_after"]==preconditions[0]["root"]
        and finals[0]["children_before"]==finals[0]["children_after"]==[]
        and finals[0]["actual_child_wait_complete"] and finals[0]["fd_identity_held"]
        and finals[0]["source_identity_held"] and finals[0]["protected_source_identity_held"] and finals[0]["fixture_removed"]
        and not finals[0]["target_or_P0_acceptance"])
    kinds=("brain","brain-ssh","vps","core")
    rows=state_proofs[0].get("rows",{}) if len(state_proofs)==1 else {}
    root4=bool(resources_held and state_marker_count==1 and startup_marker_count==1 and len(state_proofs)==1 and state_proofs[0].get("status")=="ROOT_STATE_PASS"
        and state_proofs[0].get("controls")==4 and not state_proofs[0].get("fixed_production_paths_or_deployment_proof",True)
        and type(rows) is dict and set(rows)==set(kinds)
        and all(type(rows[k]) is dict and rows[k].get("actual_uid")==0 and type(rows[k].get("pid")) is int and rows[k]["pid"]>0 for k in kinds)
        and len({rows[k]["pid"] for k in kinds})==4
        and all(rows[k]["pid"]!=preconditions[0]["root"]["pid"] and rows[k].get("state_uid")==0 and rows[k].get("control_is_real_socket") is True and rows[k].get("no_service_children") is True for k in kinds)
        and rows["core"].get("heartbeat_uid")==1001 and all(rows[k].get("heartbeat_uid") is None for k in ("brain","brain-ssh","vps"))
        and all(rows[k].get("outcome")=="ADMITTED" and rows[k].get("tick_after_ownership")==["NATIVE_CUSTODY_ADMITTED"] for k in ("brain","brain-ssh"))
        and all(rows[k].get("outcome")=="HELD" and rows[k].get("tick_after_ownership")==[] for k in ("vps","core")))
    startup_rows=startup_proofs[0].get("rows",[]) if len(startup_proofs)==1 else []
    ready=startup_rows[0] if len(startup_rows)==2 and type(startup_rows[0]) is dict else {}
    refused=startup_rows[1] if len(startup_rows)==2 and type(startup_rows[1]) is dict else {}
    ready_helper=ready.get("actual_helper",{})
    refused_helper=refused.get("actual_helper",{})
    socket_identity=ready.get("socket_identity",[])
    startup2=bool(root4 and len(startup_proofs)==1 and startup_proofs[0].get("status")=="NATIVE_HELPER_STARTUP_PASS"
        and startup_proofs[0].get("controls")==2 and not startup_proofs[0].get("fixed_production_path_signed_release_or_P0_acceptance",True)
        and ready.get("case")=="ready" and refused.get("case")=="refused"
        and type(ready.get("child_pid")) is int and type(refused.get("child_pid")) is int
        and ready["child_pid"]>0 and refused["child_pid"]>0 and ready["child_pid"]!=refused["child_pid"]
        and all(r["child_pid"]!=preconditions[0]["root"]["pid"] and r["child_pid"] not in {rows[k]["pid"] for k in kinds} for r in (ready,refused))
        and ready.get("admitted_while_actual_child_live") is True and refused.get("admitted_while_actual_child_live") is False
        and ready.get("raw_wait_status")==refused.get("raw_wait_status")==0
        and type(socket_identity) is list and len(socket_identity)==9
        and socket_identity[2:4]==[0,1120] and stat.S_ISSOCK(socket_identity[4]) and stat.S_IMODE(socket_identity[4])==0o660 and socket_identity[5]==1
        and "socket_identity" not in refused
        and ready_helper.get("actual_uid")==refused_helper.get("actual_uid")==0
        and ready_helper.get("outcome")=="STARTUP_STOPPED_AFTER_ACK" and refused_helper.get("outcome")=="STARTUP_REFUSED"
        and ready_helper.get("phases")==["actual-startup-began","actual-startup-sweep-complete","worker-boundary-after-pipe-closed"]
        and refused_helper.get("phases")==["actual-startup-began","actual-startup-sweep-complete"])
    bounded_pass=bool(root4 and startup2 and completed.exit_code==0 and native.get("steps",{}).get("run",{}).get("exit")==0)
    try:
        left = subprocess.check_output(["docker","ps","--all","--quiet","--filter",f"label={gate.LABEL_KEY}.label={args.label}"],encoding="utf-8").strip()
        container_check=True
    except (OSError, subprocess.CalledProcessError) as error:
        left=""
        container_check=False
        receipt["container_postcheck_error_type"]=type(error).__name__
    bounded_pass=bool(bounded_pass and container_check and not left)
    receipt.update(state="BOUNDED_X86_ROOT6_PASS_ONLY" if bounded_pass else "ROOT6_RED_OR_UNQUALIFIED",
                   qualified=bounded_pass, bounded_only=True, root4_pass=root4, startup2_pass=startup2, exit=completed.exit_code, timed_out=completed.timed_out,
                   native=native, root_state_proofs=state_proofs, startup_proofs=startup_proofs, driver_final_reports=finals, preconditions=preconditions, resources_held=resources_held,
                   container_auto_remove_requested=False, owned_container_removed_immediately_before_host_hashes=ownership["cleanup_completed"], matching_container_ids_after=left.splitlines(),
                   container_postcheck_completed=container_check,
                   log_sha256=sha(out / "raw.log"),phase_ready=False)
    result_path.write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(json.dumps({k:receipt[k] for k in ("state","qualified","exit","log_sha256")}),flush=True)
    return 0 if bounded_pass else 1  # Six bounded controls only, never phase/P0 acceptance.


if __name__ == "__main__":
    raise SystemExit(main())
