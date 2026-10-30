"""Prepared failed-peer-only Root CLOCK diagnostic. ROOT alone executes it.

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
HERE = CACHE / "account-custody-v1/clock-probe-root-first/failed-peer-diagnostic-owned-slots-v1"
TAG = "trader-linux-test:c4c2f8cdce5c"
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
PINS = {
    "scripts/linux_gate.py": "d51039f5b44fdb679f97dad2514e31e743c3b43f137c94e1c1e529c00b830b67",
    "deploy/router/brain_account_homes.py": "55fcccbc4c4ee6122328d29d0d5586543663525d89654feab32946c8599e9c08",
    "deploy/router/brain_clock_probe.py": "91416e3f40ec71daf9faeb84fa2408c7b8a6026a0452a8e0770a1229373c2428",
    "deploy/router/brain_startup_coordinator.py": "2449c4a20aadbaf06b96606118129074c56cf5d073bd9a912e390a8330b77111",
    "tests/unit/deploy/test_brain_clock_probe.py": "ff3e658aa8cf442977c876ab7d9e052e1b805a9871441ed97d325dae0003de87",
}
CASES = ("peer",)
MANIFEST_TARGET = "/clock-frozen-manifest.json"

CONTAINER_DRIVER = '\nfrom pathlib import Path\nimport errno,hashlib,json,os,runpy,stat,sys\nsys.dont_write_bytecode=True\nsys.path.insert(0,\'/work\')\n\nCLOSED_SOURCES=json.loads(\'{\\n  "/usr/local/lib/trader-vps/brain_startup_coordinator.py": {\\n    "functions": [\\n      "<module>",\\n      "__call__",\\n      "_boot_id",\\n      "_canonical",\\n      "_check_parents",\\n      "_clock_context",\\n      "_clock_data",\\n      "_clock_data_fd",\\n      "_clock_domain",\\n      "_clock_feature_domain",\\n      "_clock_features",\\n      "_clock_identity",\\n      "_clock_link",\\n      "_clock_link_fd",\\n      "_clock_mount_row",\\n      "_clock_mounts",\\n      "_clock_native",\\n      "_clock_ns_value",\\n      "_clock_offsets",\\n      "_clock_open_feature",\\n      "_clock_path",\\n      "_clock_proc_fd",\\n      "_clock_read_fd",\\n      "_clock_status",\\n      "_clock_under",\\n      "_dir_identity",\\n      "_directory",\\n      "_file",\\n      "_file_identity",\\n      "_identity",\\n      "_image",\\n      "_mono",\\n      "_object",\\n      "_observation",\\n      "_pairs",\\n      "_parent",\\n      "_projection_structure",\\n      "_publish",\\n      "_read",\\n      "_read_entry",\\n      "_release_record",\\n      "_remove_temp",\\n      "_rename_new",\\n      "_replace_entry",\\n      "_root",\\n      "_row_structure",\\n      "_time_namespace",\\n      "_write_all",\\n      "coordinate",\\n      "from_paths",\\n      "fs_type",\\n      "installed_providers",\\n      "open_at",\\n      "shared_mount"\\n    ],\\n    "lines": 1057\\n  },\\n  "/work/deploy/router/brain_clock_probe.py": {\\n    "functions": [\\n      "<module>",\\n      "__init__",\\n      "__post_init__",\\n      "_alive",\\n      "_boot_id",\\n      "_clock_data",\\n      "_clock_domain",\\n      "_clock_feature_domain",\\n      "_clock_features",\\n      "_clock_identity",\\n      "_clock_mounts",\\n      "_clock_native",\\n      "_clock_proc_fd",\\n      "_clock_status",\\n      "_credentials",\\n      "_directory_identity",\\n      "_file_identity",\\n      "_guard_bytes",\\n      "_load_guard",\\n      "_mono",\\n      "_require",\\n      "_root",\\n      "_start_ticks",\\n      "close",\\n      "measure",\\n      "observe_peer",\\n      "snapshot"\\n    ],\\n    "lines": 394\\n  },\\n  "/work/deploy/router/brain_startup_coordinator.py": {\\n    "functions": [\\n      "<module>",\\n      "__call__",\\n      "_boot_id",\\n      "_canonical",\\n      "_check_parents",\\n      "_clock_context",\\n      "_clock_data",\\n      "_clock_data_fd",\\n      "_clock_domain",\\n      "_clock_feature_domain",\\n      "_clock_features",\\n      "_clock_identity",\\n      "_clock_link",\\n      "_clock_link_fd",\\n      "_clock_mount_row",\\n      "_clock_mounts",\\n      "_clock_native",\\n      "_clock_ns_value",\\n      "_clock_offsets",\\n      "_clock_open_feature",\\n      "_clock_path",\\n      "_clock_proc_fd",\\n      "_clock_read_fd",\\n      "_clock_status",\\n      "_clock_under",\\n      "_dir_identity",\\n      "_directory",\\n      "_file",\\n      "_file_identity",\\n      "_identity",\\n      "_image",\\n      "_mono",\\n      "_object",\\n      "_observation",\\n      "_pairs",\\n      "_parent",\\n      "_projection_structure",\\n      "_publish",\\n      "_read",\\n      "_read_entry",\\n      "_release_record",\\n      "_remove_temp",\\n      "_rename_new",\\n      "_replace_entry",\\n      "_root",\\n      "_row_structure",\\n      "_time_namespace",\\n      "_write_all",\\n      "coordinate",\\n      "from_paths",\\n      "fs_type",\\n      "installed_providers",\\n      "open_at",\\n      "shared_mount"\\n    ],\\n    "lines": 1057\\n  },\\n  "/work/tests/unit/deploy/test_brain_clock_probe.py": {\\n    "functions": [\\n      "<module>",\\n      "__init__",\\n      "_boot_id",\\n      "_clock_domain",\\n      "_inspect_native_peer",\\n      "_mono",\\n      "_native",\\n      "_native_child",\\n      "_reap_owned",\\n      "absent",\\n      "close",\\n      "data_seams",\\n      "denied",\\n      "snapshot",\\n      "stat_data",\\n      "test_dead_reused_or_malformed_stat_data_refuses",\\n      "test_fixed_guard_digest_is_checked_before_any_module_exec",\\n      "test_foreign_or_non_native_credentials_never_open_peer_view",\\n      "test_foreign_peer_current_domain_is_refused_before_root_monotonic_read",\\n      "test_global_and_distinct_child_domain_reuse_exact_guard_rules",\\n      "test_native_absence_requires_actual_enoent_not_permission_or_unknown_syscall",\\n      "test_observation_returns_exact_peer_directory_anchors_after_domain_equality",\\n      "test_post_stamp_mutation_is_refused_and_owned_view_closed",\\n      "test_proc_stat_data_uses_field22_after_the_whole_comm",\\n      "test_status_data_requires_every_native_credential_and_exact_process"\\n    ],\\n    "lines": 338\\n  }\\n}\\n\')\nCLOSED_CLASSES={\'ClockProbeHeldError\',\'_ClockDomainError\',\'OSError\',\'PermissionError\',\'FileNotFoundError\',\'ProcessLookupError\',\'NotADirectoryError\',\'IsADirectoryError\',\'InterruptedError\',\'BlockingIOError\',\'ValueError\',\'RuntimeError\',\'TypeError\',\'AttributeError\',\'ImportError\',\'OverflowError\',\'AssertionError\',\'KeyboardInterrupt\',\'SystemExit\'}\n_emitted=set()\ndef closed_diagnostic(error,status=\'ROOT_CLOCK_PEER_DIAGNOSTIC\'):\n    records=[]\n    seen=set()\n    current=error\n    frame_budget=24\n    while current is not None and len(records)<8 and id(current) not in seen:\n        seen.add(id(current))\n        kind=type(current).__name__\n        kind=kind if kind in CLOSED_CLASSES else \'UNLISTED_EXCEPTION\'\n        number=current.errno if isinstance(current,OSError) else None\n        number=number if type(number) is int else None\n        frames=[]\n        tb=current.__traceback__\n        examined=0\n        while tb is not None and examined<64:\n            examined+=1\n            code=tb.tb_frame.f_code\n            row=CLOSED_SOURCES.get(code.co_filename)\n            if row is not None and code.co_name in row[\'functions\'] and type(tb.tb_lineno) is int and 1<=tb.tb_lineno<=row[\'lines\']:\n                frames.append({\'source\':code.co_filename,\'function\':code.co_name,\'line\':tb.tb_lineno})\n            tb=tb.tb_next\n        frames=frames[-min(8,frame_budget):] if frame_budget else []\n        frame_budget-=len(frames)\n        records.append({\'context_depth\':len(records),\'exception_class\':kind,\'errno\':number,\'frames\':frames})\n        current=current.__context__\n    payload={\'status\':status,\'case\':\'peer\',\'classification\':\'OBSERVED_EXCEPTION_DATA_ONLY\',\'contexts\':records,\'chain_truncated\':current is not None,\'target_or_P0_acceptance\':False}\n    encoded=json.dumps(payload,sort_keys=True,separators=(\',\',\':\'),ensure_ascii=True)\n    if len(encoded.encode(\'ascii\'))>8192:\n        for record in records:record[\'frames\']=[]\n        payload[\'frames_removed_for_bound\']=True\n        encoded=json.dumps(payload,sort_keys=True,separators=(\',\',\':\'),ensure_ascii=True)\n    assert len(encoded.encode(\'ascii\'))<=8192\n    print(encoded,flush=True)\n    _emitted.add(id(error))\ndef closed_excepthook(_kind,error,_traceback):\n    if id(error) not in _emitted:\n        closed_diagnostic(error,\'ROOT_CLOCK_DRIVER_UNHANDLED_DIAGNOSTIC\')\nsys.excepthook=closed_excepthook\n\nexpected_manifest,expected_head,expected_archive=sys.argv[1:]\nmanifest_path=Path(\'/clock-frozen-manifest.json\')\nmanifest_raw=manifest_path.read_bytes()\nassert hashlib.sha256(manifest_raw).hexdigest()==expected_manifest\nmanifest=json.loads(manifest_raw.decode(\'utf-8\'))\nassert manifest[\'head\']==expected_head and manifest[\'archive_sha256\']==expected_archive\nassert os.getresuid()==(0,0,0) and os.getresgid()==(0,0,0)\nassert sys.version.split()[0]==\'3.14.8\' and os.uname().machine==\'x86_64\'\nwork=Path(\'/work\')\nassert hashlib.sha256((work/\'deploy/router/brain_account_homes.py\').read_bytes()).hexdigest()==\'55fcccbc4c4ee6122328d29d0d5586543663525d89654feab32946c8599e9c08\'\ndef digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()\ndef identity():\n    changed=[name for name,pin in manifest[\'files\'].items() if digest(work/name)!=pin]\n    assert not changed,changed\n    assert hashlib.sha256(manifest_path.read_bytes()).hexdigest()==expected_manifest\ndef children():\n    raw=Path(f\'/proc/self/task/{os.getpid()}/children\').read_text(encoding=\'ascii\')\n    return tuple(int(value) for value in raw.split())\ndef unix_fixture_entries():\n    return tuple(line for line in Path(\'/proc/net/unix\').read_text(encoding=\'ascii\').splitlines()\n                 if \'@brain-clock-probe-fixture-\' in line)\ndef no_owned_waitable_children():\n    try:observed=os.waitpid(-1,os.WNOHANG)\n    except ChildProcessError:return\n    raise AssertionError((\'owned child remained\',observed))\ndef root_identity():\n    fields={line.split(\':\',1)[0]:line.split(\':\',1)[1].strip() for line in Path(\'/proc/self/status\').read_text(encoding=\'ascii\').splitlines() if \':\' in line}\n    assert os.getresuid()==(0,0,0) and os.getresgid()==(0,0,0)\n    assert fields.get(\'CapEff\')==fields.get(\'CapBnd\')==\'00000000a80425fb\'\n    return {\'pid\':os.getpid(),\'uid\':list(os.getresuid()),\'gid\':list(os.getresgid()),\'cap_eff\':fields[\'CapEff\'],\'cap_bnd\':fields[\'CapBnd\']}\ndef descriptor_identity():\n    values={}\n    vanished=[]\n    for name in os.listdir(\'/proc/self/fd\'):\n        assert name.isascii() and name.isdecimal()\n        descriptor=int(name)\n        try:info=os.fstat(descriptor)\n        except OSError as error:\n            # os.listdir closes its own proc directory stream before returning.\n            # A live leaked FD remains fstat-able and cannot disappear here in\n            # this single-threaded fixed driver. Permit only that one transient.\n            assert error.errno==errno.EBADF\n            vanished.append(descriptor)\n        else:values[str(descriptor)]=[info.st_dev,info.st_ino,info.st_mode,info.st_uid,info.st_gid,info.st_nlink,info.st_rdev]\n    assert len(vanished)<=1\n    return values\nroot_before=root_identity()\nidentity()\ntarget=Path(\'/usr/local/lib/trader-vps/brain_startup_coordinator.py\')\nsource=work/\'deploy/router/brain_startup_coordinator.py\'\npin=\'2449c4a20aadbaf06b96606118129074c56cf5d073bd9a912e390a8330b77111\'\nassert digest(source)==pin\nparent_created=[]\nfor path in reversed(target.parent.parents):\n    info=path.lstat()\n    assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==(0,0)\n    assert stat.S_IMODE(info.st_mode) in {0o711,0o755}\nif not os.path.lexists(target.parent):\n    target.parent.mkdir(mode=0o755)\n    os.chown(target.parent,0,0,follow_symlinks=False)\n    target.parent.chmod(0o755,follow_symlinks=False)\n    parent_created.append(str(target.parent))\nparent=target.parent.lstat()\nassert stat.S_ISDIR(parent.st_mode) and (parent.st_uid,parent.st_gid)==(0,0)\nassert stat.S_IMODE(parent.st_mode) in {0o711,0o755}\nexisting=os.path.lexists(target)\nif existing:\n    info=target.lstat()\n    assert stat.S_ISREG(info.st_mode) and (info.st_uid,info.st_gid)==(0,0)\n    assert stat.S_IMODE(info.st_mode)==0o644 and info.st_nlink==1 and digest(target)==pin\nelse:\n    data=source.read_bytes()\n    fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o644)\n    try:\n        os.fchown(fd,0,0)\n        os.fchmod(fd,0o644)\n        remaining=memoryview(data)\n        while remaining:\n            count=os.write(fd,remaining)\n            assert count>0\n            remaining=remaining[count:]\n        os.fsync(fd)\n    finally:os.close(fd)\n    fd=os.open(target.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)\n    try:os.fsync(fd)\n    finally:os.close(fd)\ndef protected_identity():\n    for path in (target.parent,*target.parent.parents):\n        info=path.lstat()\n        assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==(0,0)\n        assert stat.S_IMODE(info.st_mode) in {0o711,0o755}\n    info=target.lstat()\n    assert stat.S_ISREG(info.st_mode) and (info.st_uid,info.st_gid)==(0,0)\n    assert stat.S_IMODE(info.st_mode)==0o644 and info.st_nlink==1 and digest(target)==pin\n    assert target.resolve(strict=True)==target\n    original=source.lstat()\n    assert (info.st_dev,info.st_ino)!=(original.st_dev,original.st_ino)\n    return [info.st_dev,info.st_ino,info.st_uid,info.st_gid,info.st_mode,info.st_nlink,info.st_size,info.st_mtime_ns,info.st_ctime_ns]\nprotected_before=protected_identity()\nstatus={line.split(\':\',1)[0]:line.split(\':\',1)[1].strip()\n        for line in Path(\'/proc/self/status\').read_text(encoding=\'ascii\').splitlines() if \':\' in line}\nprint(json.dumps({\'status\':\'ROOT_CLOCK_PRECONDITIONS\',\'uid\':list(os.getresuid()),\'gid\':list(os.getresgid()),\n \'machine\':os.uname().machine,\'python\':sys.version.split()[0],\'pid\':os.getpid(),\'protected_path\':str(target),\n \'coordinator_sha256\':pin,\'protected_identity\':protected_before,\'preexisting_identical\':existing,\n \'new_parents\':parent_created,\'source_alias\':False,\'cap_eff\':status.get(\'CapEff\'),\n \'cap_bnd\':status.get(\'CapBnd\'),\'source_head\':expected_head}),flush=True)\nassert children()==() and unix_fixture_entries()==()\nno_owned_waitable_children()\n\nmodule=\'tests.unit.deploy.test_brain_clock_probe\'\ncase=\'peer\'\ncase_ok=False\nhad_failure=False\nbefore_children=children()\nbefore_unix=unix_fixture_entries()\nassert before_children==() and before_unix==()\nfd_before=descriptor_identity()\nidentity()\nassert protected_identity()==protected_before\nassert root_identity()==root_before\nsys.argv=[module,\'--root-native-clock\',\'peer\']\ntry:\n    try:\n        # The exact frozen authored peer case performs its own measure/fork/\n        # SO_PEERCRED/observe/finally-reap. No test or syscall is replaced.\n        runpy.run_module(module,run_name=\'__main__\')\n        case_ok=True\n    except BaseException as error:\n        had_failure=True\n        closed_diagnostic(error)\n        raise\nfinally:\n    cleanup_ok=False\n    after_children=None\n    after_unix=None\n    fd_after=None\n    root_after=None\n    identity_held=False\n    protected_held=False\n    try:\n        after_children=children()\n        after_unix=unix_fixture_entries()\n        no_owned_waitable_children()\n        identity()\n        identity_held=True\n        protected_held=protected_identity()==protected_before\n        root_after=root_identity()\n        fd_after=descriptor_identity()\n        cleanup_ok=(after_children==before_children and after_unix==before_unix and protected_held and root_after==root_before and fd_after==fd_before)\n    except BaseException as cleanup_error:\n        closed_diagnostic(cleanup_error,\'ROOT_CLOCK_CLEANUP_DIAGNOSTIC\')\n    print(json.dumps({\'status\':\'ROOT_CLOCK_CASE_DRIVER\',\'case\':\'peer\',\'authored_case_returned\':case_ok,\'children_before\':list(before_children),\'children_after\':None if after_children is None else list(after_children),\'abstract_fixtures_before\':list(before_unix),\'abstract_fixtures_after\':None if after_unix is None else list(after_unix),\'actual_child_wait_complete\':cleanup_ok,\'protected_identity_held\':protected_held,\'source_identity_held\':identity_held,\'root_identity_before\':root_before,\'root_identity_after\':root_after,\'fd_identity_before\':fd_before,\'fd_identity_after\':fd_after,\'fd_identity_held\':fd_after==fd_before}),flush=True)\n    print(json.dumps({\'status\':\'ROOT_CLOCK_DIAGNOSTIC_FINAL\',\'cases_requested\':1,\'case\':\'peer\',\'authored_case_returned\':case_ok,\'original_exception_reraised\':had_failure,\'cleanup_complete\':cleanup_ok,\'source_identity_held\':identity_held,\'protected_identity_held\':protected_held,\'root_identity_held\':root_after==root_before,\'fd_identity_held\':fd_after==fd_before,\'provider_calls\':0,\'target_or_P0_acceptance\':False}),flush=True)\n    if not had_failure and not cleanup_ok:\n        raise RuntimeError(\'ROOT_CLOCK_DIAGNOSTIC_CLEANUP_UNCONFIRMED\')\n# A returned peer is retained as unexpected diagnostic evidence, never qualified.\n'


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
        assert row["step"] == "native-clock-peer-diagnostic"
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
    assert args.expected_head == "93409f4e79a931c18eae80b56bee3b863560b0ea"
    assert manifest["file_count"] == 2017
    assert manifest["archive_sha256"] == "18f1703c66b63e683e8c51c2a2ed12c979ee75c58ad71a3b8b4a32cb25ead989"
    assert hashlib.sha256(manifest_raw).hexdigest() == "31c7843edae6bbb54e472cd117d3631ed583b8f1649e56127100fdb659422565"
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
        labels=((gate.LABEL_KEY,"1"),(gate.LABEL_KEY+".label",args.label),(gate.LABEL_KEY+".step","native-clock-peer-diagnostic"),("trader.root-audit.owner",args.label)),
    )
    argv = gate.create_args(container, "trader-linux-slot-0")
    assert argv.count("--rm") == 1
    argv.remove("--rm")
    assert container.platform == "linux/amd64" and container.user == "0:0" and not container.network
    assert "--privileged" not in argv and "--cap-add" not in argv and "--security-opt" not in argv
    assert argv[argv.index("--network") + 1] == "none"
    receipt = {
        "state":"RUNNING", "qualified":False, "phase_ready":False, "head":args.expected_head,
        "archive_sha256":manifest["archive_sha256"], "file_count":manifest["file_count"],
        "manifest_sha256":manifest_sha, "image_before":image_before, "runner_sha256":sha(Path(__file__)),
        "label":args.label, "cases":list(CASES), "docker_create_argv_template":argv, "extra_capabilities":[],
        "scope":"Failed-peer-only diagnostic DATA; re-raises actual original error. No UID1120/native positive/ARM/router/P0/provider/phase acceptance.",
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
    reports=[v for v in objects if v.get("status")=="ROOT_CLOCK_NATIVE_PASS"]
    drivers=[v for v in objects if v.get("status")=="ROOT_CLOCK_CASE_DRIVER"]
    finals=[v for v in objects if v.get("status")=="ROOT_CLOCK_DIAGNOSTIC_FINAL"]
    diagnostics=[v for v in objects if v.get("status")=="ROOT_CLOCK_PEER_DIAGNOSTIC"]
    preconditions=[v for v in objects if v.get("status")=="ROOT_CLOCK_PRECONDITIONS"]
    native=completed.result or {}
    snapshot=native.get("steps",{}).get("snapshot",{})
    resources_held=bool(
        ownership is not None and ownership["cleanup_completed"] and ownership["removed"]
        and ownership["created"] and ownership["started_immediately"] and ownership["foreign_touches"]==0
        and ownership["immediate_inspect"]["exit_code"]==completed.exit_code and not ownership["immediate_inspect"]["oom"]
        and ownership["immediate_inspect"]["state"]=="exited" and "after_owned_kill_inspect" not in ownership and "timeout_observation" not in ownership
    )
    diagnostic_complete=bool(
        resources_held and completed.exit_code==1 and not completed.timed_out
        and receipt["source_zip_manifest_before_after_held"] and receipt["image_after"]==image_before
        and native.get("python")=="3.14.8" and native.get("machine")=="x86_64"
        and snapshot.get("files")==manifest["file_count"] and snapshot.get("skipped")==0
        and native.get("steps",{}).get("run",{}).get("exit")==1
        and not reports and len(diagnostics)==1 and diagnostics[0].get("contexts")
        and diagnostics[0]["contexts"][0]["exception_class"]=="ClockProbeHeldError"
        and len(drivers)==1 and drivers[0].get("case")=="peer"
        and not drivers[0]["authored_case_returned"] and drivers[0]["actual_child_wait_complete"]
        and drivers[0]["protected_identity_held"] and drivers[0]["source_identity_held"] and drivers[0]["fd_identity_held"]
        and drivers[0]["children_before"]==drivers[0]["children_after"]==[]
        and drivers[0]["abstract_fixtures_before"]==drivers[0]["abstract_fixtures_after"]==[]
        and drivers[0]["root_identity_before"]==drivers[0]["root_identity_after"]
        and drivers[0]["root_identity_before"]["uid"]==drivers[0]["root_identity_before"]["gid"]==[0,0,0]
        and drivers[0]["root_identity_before"]["cap_eff"]==drivers[0]["root_identity_before"]["cap_bnd"]=="00000000a80425fb"
        and len(preconditions)==1 and preconditions[0]["uid"]==preconditions[0]["gid"]==[0,0,0]
        and preconditions[0]["source_alias"] is False
        and len(finals)==1 and finals[0]["cases_requested"]==1 and finals[0]["case"]=="peer"
        and finals[0]["original_exception_reraised"] and finals[0]["cleanup_complete"]
        and finals[0]["source_identity_held"] and finals[0]["protected_identity_held"]
        and finals[0]["root_identity_held"] and finals[0]["fd_identity_held"]
        and not finals[0]["target_or_P0_acceptance"]
    )
    try:
        left = subprocess.check_output(["docker","ps","--all","--quiet","--filter",f"label={gate.LABEL_KEY}.label={args.label}"],encoding="utf-8").strip()
        container_check=True
    except (OSError, subprocess.CalledProcessError) as error:
        left=""
        container_check=False
        receipt["container_postcheck_error_type"]=type(error).__name__
    diagnostic_complete=bool(diagnostic_complete and container_check and not left)
    receipt.update(state="DIAGNOSTIC_CAPTURED_HELD_NOT_ACCEPTANCE" if diagnostic_complete else "DIAGNOSTIC_INCOMPLETE_OR_UNEXPECTED_NOT_ACCEPTANCE",
                   qualified=False, diagnostic_complete=diagnostic_complete, exit=completed.exit_code, timed_out=completed.timed_out,
                   native=native, authored_reports=reports, case_driver_reports=drivers,
                   diagnostic_final_reports=finals, diagnostics=diagnostics, preconditions=preconditions,
                   resources_held=resources_held,
                   container_auto_remove_requested=False, owned_container_removed_immediately_before_host_hashes=ownership["cleanup_completed"], matching_container_ids_after=left.splitlines(),
                   container_postcheck_completed=container_check,
                   log_sha256=sha(out / "raw.log"),phase_ready=False)
    result_path.write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(json.dumps({k:receipt[k] for k in ("state","qualified","exit","log_sha256")}),flush=True)
    return 1  # The original positive remains RED; diagnostic capture is not acceptance.


if __name__ == "__main__":
    raise SystemExit(main())
