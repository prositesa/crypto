"""Root-only strict Mypy job over frozen current inputs and explicit short shadow files."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import stat
import subprocess
import sys
import time

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
PROTECTED = "deploy/router/bootstrap.toml"
digest = lambda b: hashlib.sha256(b).hexdigest()
xp = lambda p: Path(str(p) if str(p).startswith("\\\\?\\") else "\\\\?\\" + str(p))
env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
assert len(sys.argv) == 3 and sys.argv[1] == "--root-execute-job"
job_path = Path(sys.argv[2])
job_raw = job_path.read_bytes()
job = json.loads(job_raw)
D = Path(job["output_directory"])
assert str(D).startswith(str(R / ".cache"))
base_dir = R / ".cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/source-imported-helper-home1-integration-20261117-v1"
base_result_raw = (base_dir / "SOURCE_INTEGRATION.json").read_bytes()
assert digest(base_result_raw) == "7f451e69231e573fbb2f6b81bbc97fd5c62b7ecce5b717227dcfcf2076dd2405"
base_result = json.loads(base_result_raw)
base_raw = (base_dir / "STATIC_PHYSICAL2112_AFTER.json").read_bytes()
assert digest(base_raw) == base_result["static2112_map_sha256"] == "006c76dc5b5f21208b2a64667890f4e056d5603406a19893aa65b322544f45c7"
base_map = json.loads(base_raw)
assert base_map["physical_integration_source_only_not_a_whole_type_or_runtime_gate"] is True
assert base_result["source_freeze"] == "38502f0d4a88eb59fdaf32480eb59548358b763a30845ac54e29a18849d9896c"
assert base_result["actual_type1"] == "8681ba138c5e84112270bd9c8a00faf079ae9c1adea45c2702c91b1bc890e431"
assert base_result["independent_review"] == "4b93fe0373b290b9445bd860d9f05aedc0a86a405a4fc710222a623db36f34e1"
base = {"effective2112": base_map["physical2112"]}
tool_path = R / ".cache/p5-factory-r5-type4/TOOL_IDENTITY.json"
tool_raw = tool_path.read_bytes()
assert digest(tool_raw) == "4a7ee55e6ae9d90c17bd4f6cee63a0b2b0a97b57ebad80abed09ec20e7e6ff00"
tools = json.loads(tool_raw)
delegate_base_raw = Path(job["root_delegate_base_path"]).read_bytes()
assert digest(delegate_base_raw) == job["root_delegate_base_sha256"]
delegate_base = json.loads(delegate_base_raw)
assert set(job["targets"]) <= set(job["shadows"])
assert set(job["context_only_shadows"]) == set(job["shadows"]) - set(job["targets"])
assert all(name.endswith(".py") and name != PROTECTED for name in job["targets"])
def save(name, value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    with (D / name).open("xb") as f:
        f.write(raw)
    return digest(raw)
def _delegate_safe_component(name):
    return bool(name) and name not in ('.', '..') and not any(c in name for c in ('/', '\\', ':', '\x00'))

def _delegate_source_name(name):
    return name.endswith(('.py', '.pyi')) or name == 'py.typed'

def _delegate_native_entry(path):
    info = path.lstat()
    assert not stat.S_ISLNK(info.st_mode), 'delegate symlink refused'
    assert not getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT, 'delegate reparse point refused'
    return info

def capture_root_delegate():
    source_root = R / 'src'
    assert stat.S_ISDIR(_delegate_native_entry(R).st_mode)
    assert stat.S_ISDIR(_delegate_native_entry(source_root).st_mode)
    files = {}
    pending = [(source_root, ())]
    while pending:
        directory, parts = pending.pop()
        with os.scandir(directory) as entries:
            names = sorted(entry.name for entry in entries)
        for name in names:
            assert _delegate_safe_component(name), 'unsupported delegate component'
            path = directory / name
            info = _delegate_native_entry(path)
            if stat.S_ISDIR(info.st_mode):
                if name != '__pycache__':
                    pending.append((path, (*parts, name)))
                continue
            if not _delegate_source_name(name):
                continue
            assert stat.S_ISREG(info.st_mode), 'nonregular delegate source refused'
            relative = '/'.join((*parts, name))
            raw = path.read_bytes()
            files[relative] = {'sha256': digest(raw), 'bytes': len(raw)}
    assert files, 'empty canonical src delegate refused'
    site = R / '.venv' / 'Lib' / 'site-packages'
    assert stat.S_ISDIR(_delegate_native_entry(site).st_mode)
    with os.scandir(site) as entries:
        pth_names = sorted(entry.name for entry in entries if entry.name.endswith('.pth'))
    editable_names = [name for name in pth_names if name.startswith('__editable__.')]
    assert editable_names == ['__editable__.trader_desktop-0.0.0.dev0.pth'], 'editable delegation changed'
    pointers = {}
    for name in editable_names:
        assert _delegate_safe_component(name)
        path = site / name
        assert stat.S_ISREG(_delegate_native_entry(path).st_mode)
        raw = path.read_bytes()
        lines = [line.strip() for line in raw.decode('utf-8').splitlines() if line.strip() and not line.lstrip().startswith('#')]
        assert len(lines) == 1, 'multiple/empty editable pointers refused'
        pointer = lines[0]
        assert not pointer.startswith(('import ', 'import\t')), 'executable editable pointer refused'
        assert pointer.replace('\\', '/').casefold() == str(source_root).replace('\\', '/').casefold(), 'foreign editable pointer refused'
        pointers[name] = {'sha256': digest(raw), 'bytes': len(raw), 'pointer': pointer, 'qualified_source_root': str(source_root)}
    return {'root': str(source_root), 'files': dict(sorted(files.items())), 'site_pth_names': pth_names, 'editable_pointers': pointers, 'scope': 'canonical R/src .py/.pyi/py.typed plus project editable .pth; no symlink/reparse following, no other configuration bodies'}


def capture():
    raw_meta = subprocess.check_output(["git", "-c", "core.fsmonitor=false", "ls-files", "-s", "-z"], cwd=W, env=env)
    names = []
    protected_rows = []
    protected_oid_aliases = []
    for record in raw_meta.split(b"\0"):
        if not record:
            continue
        fields, raw_name = record.split(b"\t", 1)
        name = raw_name.decode("utf-8")
        if fields.split()[1] == b"007735c8c2f6a76bc7e5788597dbf8b32228b47f":
            protected_oid_aliases.append(name)
        if name == PROTECTED:
            protected_rows.append(fields.decode("ascii"))
            continue
        if name.endswith(".py") or name.endswith("/py.typed") or name in ("pyproject.toml", "requirements.lock", "requirements-dev.lock"):
            names.append(name)
    assert protected_rows == ["100644 007735c8c2f6a76bc7e5788597dbf8b32228b47f 0"]
    assert protected_oid_aliases == [PROTECTED], "protected OID alias: no content IO"
    assert len(names) == 2112 and set(names) == set(base["effective2112"])
    physical = {}
    for name in sorted(names):
        assert name != PROTECTED and all(part not in ("", ".", "..") for part in name.split("/"))
        raw = (W / name).read_bytes()
        physical[name] = {"sha256": digest(raw), "bytes": len(raw)}
    assert physical == base["effective2112"], "actual current physical static context changed since Source imported-helper home physical integration"
    effective = dict(physical)
    shadows = {}
    for name, row in sorted(job["shadows"].items()):
        assert physical[name]["sha256"] == row["before_sha256"]
        long_raw = xp(Path(row["original_delivery_path"])).read_bytes()
        short_raw = Path(row["short_shadow_path"]).read_bytes()
        assert long_raw == short_raw and digest(long_raw) == row["after_sha256"]
        shadows[name] = {"sha256": digest(short_raw), "bytes": len(short_raw)}
        effective[name] = shadows[name]
    tool_rows = {}
    for path, expected in tools["files"].items():
        raw = Path(path).read_bytes()
        row = {"sha256": digest(raw), "bytes": len(raw)}
        assert row == expected, path
        tool_rows[path] = row
    author_artifacts = {}
    for artifact_path, expected in job["author_artifacts"].items():
        actual = digest(xp(Path(artifact_path)).read_bytes())
        assert actual == expected, "author freeze drift"
        author_artifacts[artifact_path] = actual
    assert digest(Path(job["root_delegate_base_path"]).read_bytes()) == job["root_delegate_base_sha256"]
    canonical_src_delegate = capture_root_delegate()
    assert canonical_src_delegate == delegate_base, "canonical R/src or editable pointer drift"
    return {"canonical_src_delegate": canonical_src_delegate, "author_artifacts": author_artifacts, "root_delegate_base_sha256": job["root_delegate_base_sha256"], "physical2112": physical, "effective2112": effective, "long_short_shadows": shadows, "tools": tool_rows, "git_metadata_sha256": digest(raw_meta), "protected_NAME_OID_ONLY": protected_rows, "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W, text=True).strip(), "job_sha256": digest(job_path.read_bytes()), "tool_manifest_sha256": digest(tool_path.read_bytes()), "runner_sha256": digest(Path(__file__).read_bytes()), "physical_base_integration_sha256": digest(base_result_raw)}
started = time.time()
before = capture()
before_sha = save("INPUTS_BEFORE.json", before)
argv = [tools["python_executable"], "-I", "-B", "-X", "utf8", "-m", "mypy", "--config-file", "pyproject.toml", "--no-incremental", "--cache-dir", str(D / "private-cache")]
assert not (D / "private-cache").exists()
for name in sorted(job["shadows"]):
    argv.extend(("--shadow-file", str(W / name), job["shadows"][name]["short_shadow_path"]))
argv.extend(job["targets"])
save("START.json", {"at": datetime.now(timezone.utc).isoformat(), "status": "RUNNING_FIRST_ACTUAL_FROZEN_CHANGED_SCOPE_STRICT_TYPES", "label": job["label"], "argv": argv, "cwd": str(W), "before_sha256": before_sha, "source_head": before["head"], "runtime": False, "phase5": "OPEN"})
with (D / "MYPY.stdout.txt").open("xb") as out, (D / "MYPY.stderr.txt").open("xb") as err:
    q = subprocess.Popen(argv, cwd=W, env=env, stdout=out, stderr=err)
    save("PROCESS.json", {"pid": q.pid, "argv": argv})
    code = q.wait()
after = capture()
after_sha = save("INPUTS_AFTER.json", after)
identity = before == after
result = {"status": "PASS" if code == 0 and identity else "RED" if identity else "UNQUALIFIED_IDENTITY_FAILURE", "label": job["label"], "process_exit": code, "all_static2112_long_short_tools_metadata_identity": identity, "before_sha256": before_sha, "after_sha256": after_sha, "targets": job["targets"], "shadow_count": len(job["shadows"]), "source_head": before["head"], "stdout_sha256": digest((D / "MYPY.stdout.txt").read_bytes()), "stderr_sha256": digest((D / "MYPY.stderr.txt").read_bytes()), "elapsed_seconds": round(time.time()-started, 3), "frozen_source": job["source_freeze_sha256"], "runtime": False, "authoritative_gate": False, "phase5": "OPEN"}
sha = save("RESULT.json", result)
print(json.dumps({"status": result["status"], "label": job["label"], "process_exit": code, "result_sha256": sha, "stdout": str(D / "MYPY.stdout.txt")}), flush=True)
raise SystemExit(0 if code == 0 and identity else 1)
