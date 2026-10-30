"""Prepared x86 Root CLOCK driver. Only ROOT reviews and explicitly executes it.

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
from pathlib import Path

PROJECT = Path("C:/Users/NSDAA/CRYPTO")
CACHE = PROJECT / ".cache/p6-full-closure"
HERE = CACHE / "account-custody-v1/clock-probe-root-first"
TAG = "trader-linux-test:c4c2f8cdce5c"
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
PINS = {
    "scripts/linux_gate.py": "d51039f5b44fdb679f97dad2514e31e743c3b43f137c94e1c1e529c00b830b67",
    "deploy/router/brain_clock_probe.py": "91416e3f40ec71daf9faeb84fa2408c7b8a6026a0452a8e0770a1229373c2428",
    "deploy/router/brain_startup_coordinator.py": "2449c4a20aadbaf06b96606118129074c56cf5d073bd9a912e390a8330b77111",
    "tests/unit/deploy/test_brain_clock_probe.py": "ff3e658aa8cf442977c876ab7d9e052e1b805a9871441ed97d325dae0003de87",
}
CASES = ("peer", "exit", "wrong-uid")
MANIFEST_TARGET = "/clock-frozen-manifest.json"

CONTAINER_DRIVER = r'''
from pathlib import Path
import hashlib,json,os,runpy,stat,sys,traceback
sys.dont_write_bytecode=True
sys.path.insert(0,'/work')
expected_manifest,expected_head,expected_archive=sys.argv[1:]
manifest_path=Path('/clock-frozen-manifest.json')
manifest_raw=manifest_path.read_bytes()
assert hashlib.sha256(manifest_raw).hexdigest()==expected_manifest
manifest=json.loads(manifest_raw.decode('utf-8'))
assert manifest['head']==expected_head and manifest['archive_sha256']==expected_archive
assert os.getresuid()==(0,0,0) and os.getresgid()==(0,0,0)
assert sys.version.split()[0]=='3.14.8' and os.uname().machine=='x86_64'
work=Path('/work')
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def identity():
    changed=[name for name,pin in manifest['files'].items() if digest(work/name)!=pin]
    assert not changed,changed
    assert hashlib.sha256(manifest_path.read_bytes()).hexdigest()==expected_manifest
def children():
    raw=Path(f'/proc/self/task/{os.getpid()}/children').read_text(encoding='ascii')
    return tuple(int(value) for value in raw.split())
def unix_fixture_entries():
    return tuple(line for line in Path('/proc/net/unix').read_text(encoding='ascii').splitlines()
                 if '@brain-clock-probe-fixture-' in line)
def no_owned_waitable_children():
    try:observed=os.waitpid(-1,os.WNOHANG)
    except ChildProcessError:return
    raise AssertionError(('owned child remained',observed))
identity()
target=Path('/usr/local/lib/trader-vps/brain_startup_coordinator.py')
source=work/'deploy/router/brain_startup_coordinator.py'
pin='2449c4a20aadbaf06b96606118129074c56cf5d073bd9a912e390a8330b77111'
assert digest(source)==pin
parent_created=[]
for path in reversed(target.parent.parents):
    info=path.lstat()
    assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==(0,0)
    assert stat.S_IMODE(info.st_mode) in {0o711,0o755}
if not os.path.lexists(target.parent):
    target.parent.mkdir(mode=0o755)
    os.chown(target.parent,0,0,follow_symlinks=False)
    target.parent.chmod(0o755,follow_symlinks=False)
    parent_created.append(str(target.parent))
parent=target.parent.lstat()
assert stat.S_ISDIR(parent.st_mode) and (parent.st_uid,parent.st_gid)==(0,0)
assert stat.S_IMODE(parent.st_mode) in {0o711,0o755}
existing=os.path.lexists(target)
if existing:
    info=target.lstat()
    assert stat.S_ISREG(info.st_mode) and (info.st_uid,info.st_gid)==(0,0)
    assert stat.S_IMODE(info.st_mode)==0o644 and info.st_nlink==1 and digest(target)==pin
else:
    data=source.read_bytes()
    fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o644)
    try:
        os.fchown(fd,0,0)
        os.fchmod(fd,0o644)
        remaining=memoryview(data)
        while remaining:
            count=os.write(fd,remaining)
            assert count>0
            remaining=remaining[count:]
        os.fsync(fd)
    finally:os.close(fd)
    fd=os.open(target.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:os.fsync(fd)
    finally:os.close(fd)
def protected_identity():
    for path in (target.parent,*target.parent.parents):
        info=path.lstat()
        assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==(0,0)
        assert stat.S_IMODE(info.st_mode) in {0o711,0o755}
    info=target.lstat()
    assert stat.S_ISREG(info.st_mode) and (info.st_uid,info.st_gid)==(0,0)
    assert stat.S_IMODE(info.st_mode)==0o644 and info.st_nlink==1 and digest(target)==pin
    assert target.resolve(strict=True)==target
    original=source.lstat()
    assert (info.st_dev,info.st_ino)!=(original.st_dev,original.st_ino)
    return [info.st_dev,info.st_ino,info.st_uid,info.st_gid,info.st_mode,info.st_nlink,info.st_size,info.st_mtime_ns,info.st_ctime_ns]
protected_before=protected_identity()
status={line.split(':',1)[0]:line.split(':',1)[1].strip()
        for line in Path('/proc/self/status').read_text(encoding='ascii').splitlines() if ':' in line}
print(json.dumps({'status':'ROOT_CLOCK_PRECONDITIONS','uid':list(os.getresuid()),'gid':list(os.getresgid()),
 'machine':os.uname().machine,'python':sys.version.split()[0],'protected_path':str(target),
 'coordinator_sha256':pin,'protected_identity':protected_before,'preexisting_identical':existing,
 'new_parents':parent_created,'source_alias':False,'cap_eff':status.get('CapEff'),
 'cap_bnd':status.get('CapBnd'),'source_head':expected_head}),flush=True)
assert children()==() and unix_fixture_entries()==()
no_owned_waitable_children()
failed=[]
module='tests.unit.deploy.test_brain_clock_probe'
for case in ('peer','exit','wrong-uid'):
    case_ok=False
    before_children=children()
    before_unix=unix_fixture_entries()
    assert before_children==() and before_unix==()
    identity()
    assert protected_identity()==protected_before
    sys.argv=[module,'--root-native-clock',case]
    try:
        runpy.run_module(module,run_name='__main__')
        case_ok=True
    except BaseException:
        failed.append(case)
        traceback.print_exc()
    after_children=children()
    after_unix=unix_fixture_entries()
    cleanup_ok=after_children==before_children and after_unix==before_unix
    try:
        no_owned_waitable_children()
        identity()
        assert protected_identity()==protected_before
    except BaseException:
        cleanup_ok=False
        traceback.print_exc()
    print(json.dumps({'status':'ROOT_CLOCK_CASE_DRIVER','case':case,'authored_case_returned':case_ok,
     'children_before':list(before_children),'children_after':list(after_children),
     'abstract_fixtures_before':list(before_unix),'abstract_fixtures_after':list(after_unix),
     'actual_child_wait_complete':cleanup_ok,'protected_identity_held':protected_identity()==protected_before}),flush=True)
    if not cleanup_ok:
        if case not in failed:failed.append(case)
        break
identity()
assert protected_identity()==protected_before
print(json.dumps({'status':'ROOT_CLOCK_FAMILY_DRIVER','cases_requested':3,'failed':failed,
 'no_owned_children':children()==(),'no_abstract_fixtures':unix_fixture_entries()==(),
 'protected_path':str(target),'coordinator_sha256':digest(target),'source_alias':False,
 'provider_calls':0,'target_or_P0_acceptance':False}),flush=True)
raise SystemExit(1 if failed else 0)
'''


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
    test = ast.parse((source / "tests/unit/deploy/test_brain_clock_probe.py").read_text(encoding="utf-8"))
    names = {n.name for n in test.body if isinstance(n, ast.FunctionDef)}
    assert {"_native", "_native_child", "_inspect_native_peer", "_reap_owned"} <= names


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frozen", type=Path, required=True)
    parser.add_argument("--expected-head", required=True)
    parser.add_argument("--label", required=True)
    args = parser.parse_args()
    frozen = args.frozen.resolve(strict=True)
    assert CACHE.resolve() in frozen.parents and (frozen / "source").is_dir()
    assert re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", args.label)
    manifest_raw = (frozen / "manifest.json").read_bytes()
    manifest = json.loads(manifest_raw.decode("utf-8"))
    validate_source(frozen, manifest, args.expected_head)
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
                                              manifest_sha, args.expected_head, manifest["archive_sha256"])),
        user="0:0", network=False,
        mounts=(gate.source_mount(frozen / "source"), gate.Mount(target=gate.SCRATCH),
                gate.Mount(target=MANIFEST_TARGET, source=str(frozen / "manifest.json"), kind="bind", readonly=True)),
        labels=((gate.LABEL_KEY,"1"),(gate.LABEL_KEY+".label",args.label),(gate.LABEL_KEY+".step","native-clock-probe")),
    )
    argv = gate.create_args(container, "p6-clock-review-only")
    assert container.platform == "linux/amd64" and container.user == "0:0" and not container.network
    assert "--privileged" not in argv and "--cap-add" not in argv and "--security-opt" not in argv
    assert argv[argv.index("--network") + 1] == "none"
    receipt = {
        "state":"RUNNING", "qualified":False, "head":args.expected_head,
        "archive_sha256":manifest["archive_sha256"], "file_count":manifest["file_count"],
        "manifest_sha256":manifest_sha, "image_before":image_before, "runner_sha256":sha(Path(__file__)),
        "label":args.label, "cases":list(CASES), "docker_create_argv":argv, "extra_capabilities":[],
        "scope":"Actual x86 Root CLOCK three authored cases only; denied native crossUID rights remain actualRED/HELD. No router/ARM/P0/provider/phase acceptance.",
    }
    result_path = out / "result.json"
    result_path.write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8",newline="\n")
    completed = None
    try:
        completed = gate.run_container(container, out / "raw.log", 300)
    finally:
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
    reports=[v for v in objects if v.get("status")=="ROOT_CLOCK_NATIVE_PASS"]
    drivers=[v for v in objects if v.get("status")=="ROOT_CLOCK_CASE_DRIVER"]
    families=[v for v in objects if v.get("status")=="ROOT_CLOCK_FAMILY_DRIVER"]
    preconditions=[v for v in objects if v.get("status")=="ROOT_CLOCK_PRECONDITIONS"]
    native=completed.result or {}
    snapshot=native.get("steps",{}).get("snapshot",{})
    qualified=bool(
        completed.exit_code==0 and not completed.timed_out
        and receipt["source_zip_manifest_before_after_held"] and receipt["image_after"]==image_before
        and native.get("python")=="3.14.8" and native.get("machine")=="x86_64"
        and snapshot.get("files")==manifest["file_count"] and snapshot.get("skipped")==0
        and native.get("steps",{}).get("run",{}).get("exit")==0
        and [v.get("case") for v in reports]==list(CASES)
        and [v.get("case") for v in drivers]==list(CASES)
        and all(v["authored_case_returned"] and v["actual_child_wait_complete"] and v["protected_identity_held"]
                and v["children_before"]==v["children_after"]==[]
                and v["abstract_fixtures_before"]==v["abstract_fixtures_after"]==[] for v in drivers)
        and len(preconditions)==1 and preconditions[0]["uid"]==preconditions[0]["gid"]==[0,0,0]
        and preconditions[0]["source_alias"] is False
        and len(families)==1 and families[0]["failed"]==[] and families[0]["no_owned_children"]
        and families[0]["no_abstract_fixtures"] and families[0]["source_alias"] is False
    )
    try:
        left = subprocess.check_output(["docker","ps","--all","--quiet","--filter",f"label={gate.LABEL_KEY}.label={args.label}"],encoding="utf-8").strip()
        container_check=True
    except (OSError, subprocess.CalledProcessError) as error:
        left=""
        container_check=False
        receipt["container_postcheck_error_type"]=type(error).__name__
    qualified=bool(qualified and container_check and not left)
    receipt.update(state="QUALIFIED_X86_ROOT_CLOCK_THREE_ONLY" if qualified else "RED_OR_UNQUALIFIED",
                   qualified=qualified, exit=completed.exit_code, timed_out=completed.timed_out,
                   native=native, authored_reports=reports, case_driver_reports=drivers,
                   family_reports=families, preconditions=preconditions,
                   container_auto_remove_requested=True, matching_container_ids_after=left.splitlines(),
                   container_postcheck_completed=container_check,
                   log_sha256=sha(out / "raw.log"),phase_ready=False)
    result_path.write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(json.dumps({k:receipt[k] for k in ("state","qualified","exit","log_sha256")}),flush=True)
    return 0 if qualified else 1


if __name__ == "__main__":
    raise SystemExit(main())
