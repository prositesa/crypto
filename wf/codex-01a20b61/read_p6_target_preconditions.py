"""One original read-only target census; no runner, namespace, or phase verdict."""

import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import zipfile

C = Path("C:/Users/NSDAA/CRYPTO")
S = C / ".claude/worktrees/p6-phase-join-01a20b61"
HEAD = "7dc34f54257865144dfaaefd62b16a4fd898992d"
O = C / ".cache/integration/p6-readonly-target-preconditions-01a20b61/v1"

def git(*args):
    return subprocess.check_output(["git", "-C", str(S), *args])

def dump(name, value):
    with (O / name).open("x", encoding="utf-8") as f:
        json.dump(value, f, indent=2, sort_keys=True)
        f.write("\n")

if git("rev-parse", "HEAD").decode().strip() != HEAD or git("status", "--porcelain"):
    raise RuntimeError("Exact clean source required")
O.mkdir(parents=True, exist_ok=False)
path = S / "scripts/linux_gate.py"
raw_source = path.read_bytes()
spec = importlib.util.spec_from_file_location("p6_readonly_official_gate", path)
gate = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gate
spec.loader.exec_module(gate)
clock = gate.source_clock(S)
target = gate.router_target(C / ".cache/sync-router/manifest.json", name="test")
link = gate.RouterLink(target, gate.openssh_tool("ssh"), gate.openssh_tool("scp"), gate._router_process)
command = gate.target_census_command("role", target="test")
dump("COMMAND.json", {"head": HEAD, "target": gate.target_record(target),
     "linux_gate_sha256": hashlib.sha256(raw_source).hexdigest(),
     "program_sha256": gate.PRECONDITION_CENSUS_SHA256,
     "command_sha256": hashlib.sha256(command.encode()).hexdigest(),
     "read_only_metadata": True, "product_tests_native_acceptance": False})
failure = None
result = None
started = clock.now_utc().isoformat()
try:
    gate.check_target(link, S)
    code, output = link.remote(command, cwd=S)
    (O / "remote.log").write_text(output, encoding="utf-8")
    parsed_raw, result = gate.target_census_answer("role", code, output)
    (O / "census.json").write_bytes(parsed_raw)
except BaseException as error:
    failure = {"type": type(error).__name__, "message": str(error)}
finally:
    ended = clock.now_utc().isoformat()
    held = git("rev-parse", "HEAD").decode().strip() == HEAD and not git("status", "--porcelain")
    dump("RESULT.json", {"status": "READ_ONLY_METADATA_RECORDED" if failure is None else "READ_ONLY_METADATA_REFUSED",
         "source_head": HEAD, "target": "test", "host_bracket_start_utc": started,
         "host_bracket_end_utc": ended, "source_clean_unchanged": held,
         "failure": failure, "census": result, "native_test_or_phase_acceptance": False,
         "namespace_or_filesystem_changes": False, "load_timing_or_peak_claim": False})
files = {p.name: p.read_bytes() for p in O.iterdir() if p.is_file()}
archive = O / "READ_ONLY_METADATA.zip"
with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as z:
    for name, raw in sorted(files.items()):
        z.writestr(name, raw)
with zipfile.ZipFile(archive) as z:
    if z.testzip() is not None or len(set(z.namelist())) != len(files) or any(z.read(n) != r for n, r in files.items()):
        raise RuntimeError("Archive mismatch; preserve evidence")
dump("ARCHIVE.json", {"sha256": hashlib.sha256(archive.read_bytes()).hexdigest(), "CRC_byte_verified": len(files)})
print(json.dumps({"status": "RECORDED" if failure is None else "REFUSED", "failure": failure,
                  "words": None if result is None else result.get("words"),
                  "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
                  "source_held": held, "native_acceptance": False}))
if failure is not None or not held:
    raise SystemExit(3)
