"""One fixed read-only recipe for Root; never a gate, cleanup or acceptance pass.

Author does not invoke it. It uses the retained exact original source and APIs,
reads only the named target/run's public metadata, and never clears an uncertainty
marker, creates a census, changes permissions, sends signals or removes files.
"""

import hashlib
import importlib.util
import json
import shlex
import sys
from pathlib import Path

FROZEN = Path(
    "C:/Users/NSDAA/CRYPTO/.cache/integration/frozen/DIAG-P5-H3-GATE-A39083-NATIVE"
)
RUN = "DIAG-P5-H3-GATE-A39083-NATIVE--role-5ecc9859ac6c2ed00caed8ef2b109640"
OUT = Path(__file__).resolve().parent

# No uploaded/modified native file: this literal only imports the original held
# source and invokes read-only original functions. Original refuse remains refuse.
NATIVE_READ = r'''
import hashlib, importlib.util, json, os, select, stat, sys
from pathlib import Path
run = "DIAG-P5-H3-GATE-A39083-NATIVE--role-5ecc9859ac6c2ed00caed8ef2b109640"
source = Path("/scratch/linux-gate-installed-role") / run / "source/work"
path = source / "scripts/linux_gate.py"
spec = importlib.util.spec_from_file_location("_p5_h3_original_gate_readonly", path)
if spec is None or spec.loader is None:
    raise RuntimeError("ORIGINAL_GATE_SOURCE_UNAVAILABLE")
gate = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gate
spec.loader.exec_module(gate)
if os.getresuid() != (0,0,0) or os.getresgid() != (0,0,0):
    raise RuntimeError("ORIGINAL_ROOT_CREDENTIAL_REFUSED")
if gate.this_target_problems(gate.target_hostname("test3")):
    raise RuntimeError("ORIGINAL_TARGET_TEST3_REFUSED")
control = gate._root_role_module()
timer = control._timer(2)
scope = None
report = {"kind":"CURRENT_READONLY_METADATA_NOT_ORIGINAL_TIME_REPLAY",
          "run":run,"parents":[],"native_gate_accepted":False,
          "cleanup_accepted":False}
def active():
    control._role_active(timer)
def metadata(value):
    return {"dev":value.st_dev,"ino":value.st_ino,"mode":value.st_mode,
            "mode_octal":oct(stat.S_IMODE(value.st_mode)),
            "uid":value.st_uid,"gid":value.st_gid}
try:
    for parent in ("/usr/local/lib", "/opt", "/run"):
        active()
        try:
            fd = control._role_parent(Path(parent))
        except control.ControlError as error:
            row={"requested":parent,"status":"ORIGINAL_REFUSAL","error":str(error)}
            tb=error.__traceback__
            while tb is not None:
                if tb.tb_frame.f_code.co_name == "_role_parent":
                    values=tb.tb_frame.f_locals
                    if "meta" in values:
                        row["actual_original_read"]=metadata(values["meta"])
                        row["part"]=values.get("part")
                        row["requested_parts"]=list(values["path"].parts)
                tb=tb.tb_next
            report["parents"].append(row)
        else:
            control._role_close((fd,))
            report["parents"].append({"requested":parent,"status":"ORIGINAL_READ_PASSED"})
    active()
    scope=gate._RootRoleScope(run)
    if scope.directory is None:
        raise RuntimeError("ORIGINAL_OWNED_NAMESPACE_ABSENT")
    native=os.fstat(scope.directory)
    if (native.st_dev,native.st_ino)!=(21,27792726):
        raise RuntimeError("ORIGINAL_CREATION_DEV_INO_CHANGED")
    scope.verify()
    report["namespace"]=metadata(native)
    report["namespaces_now"]=gate._root_role_native_namespaces()
    report["boot_id_now"]=gate._root_role_boot_id(Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii"))
    names=sorted(os.listdir(scope.directory))
    if len(names)>64:
        raise RuntimeError("OWNED_TOPLEVEL_METADATA_BOUND_REFUSED")
    report["top_level"]=names
    records={}
    for name in ("bootstrap-owner.json","owner.json","uncertainty.json"):
        active()
        try:
            raw=control._role_file_bytes(scope.directory,name,gate.ROOT_ROLE_RECORD_LIMIT)
        except FileNotFoundError:
            records[name]={"status":"ABSENT"}
        else:
            body=json.loads(raw)
            records[name]={"status":"ORIGINAL_READ","sha256":hashlib.sha256(raw).hexdigest(),"body":body}
            if name=="bootstrap-owner.json":
                pid=body.get("pid")
                if type(pid) is not int or pid<=1:
                    raise RuntimeError("ORIGINAL_OWNER_PID_DATA_REFUSED")
                try:
                    pidfd=os.pidfd_open(pid)
                except ProcessLookupError:
                    records[name]["pidfd_now"]="ABSENT"
                else:
                    try:
                        records[name]["pidfd_now"]="EXITED" if select.select([pidfd],[],[],0)[0] else "LIVE_OR_REUSED_HOLD"
                    finally:
                        os.close(pidfd)
                records[name]["process_start_now"]=gate.process_start(pid)
    report["records"]=records
    report["uncertainty_now"]=gate._root_role_uncertain({"run":run})
    report["census_exists"]="namespace-census.json" in names
    scope.verify()
    active()
finally:
    try:
        if scope is not None:
            scope.close()
    finally:
        control._role_close((timer,))
print(json.dumps(report,sort_keys=True,separators=(",",":")),flush=True)
'''


def main() -> None:
    """Root-only invocation; author performs source checks without calling main."""
    path = FROZEN / "scripts/linux_gate.py"
    spec = importlib.util.spec_from_file_location("_p5_h3_frozen_host_gate", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("ORIGINAL_HOST_GATE_UNAVAILABLE")
    gate = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = gate
    spec.loader.exec_module(gate)
    # Existing dedicated target probe, existing OpenSSH transport and no new runner.
    link = gate.RouterLink.default("test3")
    gate.check_target(link, OUT)
    command = shlex.join(("exec", gate.ROUTER_PYTHON, "-I", "-S", "-B", "-c", NATIVE_READ))
    code, stdout = link.remote(command, cwd=OUT, log=OUT / "actual-owned-facts.log")
    record = {"exit": code, "stdout": stdout, "native_source_sha256": hashlib.sha256(NATIVE_READ.encode()).hexdigest(), "read_only": True, "cleanup_performed": False}
    (OUT / "actual-owned-facts.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(record, indent=2))
    raise SystemExit(code)


if __name__ == "__main__":
    main()
