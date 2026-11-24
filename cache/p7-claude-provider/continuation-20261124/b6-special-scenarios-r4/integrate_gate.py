"""Static CACHE-only v3 receipt grammar for the same finite original case."""
import ast
import json
from pathlib import Path
ROOT=Path("C:/Users/NSDAA/CRYPTO")
HERE=ROOT/".cache/p7-claude-provider/continuation-20261124/b6-special-scenarios-r4"
R3=HERE.parent/"b6-call-scenarios-r3"
s=(R3/"source/scripts/linux_gate.py").read_text(encoding="utf-8")
def once(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
def function(label,body):
    global s
    n=next(n for n in ast.parse(s).body if isinstance(n,ast.FunctionDef) and n.name==label)
    lines=s.splitlines(keepends=True);lines[n.lineno-1:n.end_lineno]=[body.rstrip()+"\n"];s="".join(lines)
rows={}
for p in sorted((ROOT/"tests/fixtures/brain/claude_cli").glob("s*.json")):
    d=json.loads(p.read_text(encoding="utf-8"))
    rows[d["scenario"]]=(d["expect"]["reason"],d["expect"]["detail_code"],d["input"]["exit_code"],d["input"]["signal"])
for scenario in ("S11","S16","S18","S19","S20","S21","S22","S25"):
    p=next((ROOT/"tests/fixtures/brain/claude_cli").glob(scenario.lower()+"-*.json"))
    once('        "tests/unit/deploy/brain_call_scenarios.py",', '        '+repr(p.relative_to(ROOT).as_posix())+',\n        "tests/unit/deploy/brain_call_scenarios.py",')
once('        "tests/unit/deploy/brain_call_scenarios.py",','''        "tests/unit/deploy/brain_call_scenarios.py",
        "tests/unit/deploy/brain_special_process.py",
        "tests/unit/deploy/brain_special_status.py",
        "src/trader_harness/supervisor/account_control.py",
        "src/trader_harness/supervisor/invocation.py",
        "src/trader_harness/supervisor/link.py",
        "src/trader_safebox/attestd/status_execution.py",
        "src/trader_safebox/attestd/status_protocol.py",''')
n=next(n for n in ast.parse(s).body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='_BRAIN_COMPOSED_EXPECTATIONS')
lines=s.splitlines(keepends=True);lines[n.lineno-1:n.end_lineno]=['_BRAIN_COMPOSED_EXPECTATIONS: Final = '+repr(rows)+'\n'];s=''.join(lines)
once('_BRAIN_COMPOSED_MAX_WAIT_STATUS: Final = 65535','''_BRAIN_COMPOSED_MAX_WAIT_STATUS: Final = 65535
_BRAIN_COMPOSED_RSS_CAP_BYTES: Final = 1536 * 1024 * 1024
_BRAIN_COMPOSED_RSS_ALLOCATION_BYTES: Final = 1537 * 1024 * 1024
_BRAIN_COMPOSED_FUNCTIONAL_WAIT_NS: Final = 30_000_000_000
_BRAIN_COMPOSED_SPECIALS: Final = frozenset({"S11", "S16", "S18", "S19", "S20", "S21", "S22", "S25"})''')
once('def _brain_composed_observation_refused(value: object) -> bool:', 'def _brain_composed_observation_refused(value: object, *, status: bool = False) -> bool:')
once('''    forbidden = {"--bare", "--yolo", "--dangerously-skip-permissions", "setup-token"}
    if forbidden.intersection(argv):''','''    if status:
        return argv != ["auth", "status"] or value["stdin_sha256"] != hashlib.sha256(b"").hexdigest()
    forbidden = {"--bare", "--yolo", "--dangerously-skip-permissions", "setup-token"}
    if forbidden.intersection(argv):''')
once('''            or scenario != "S12"
            or value.get("reason") != "PROV.VERSION_MISMATCH"
            or value.get("detail_code") != "response_version"''','''            or (value.get("reason"), value.get("detail_code")) != {
                "S12": ("PROV.VERSION_MISMATCH", "response_version"),
                "S16": ("PROV.MODEL_REJECTED", "model_scope"),
                "S22": ("PROV.SPAWN_FAILED", "spawn_failed"),
            }.get(scenario)''')
once('''    reason, detail, exit_code, number = _BRAIN_COMPOSED_EXPECTATIONS[scenario]
    if (''','''    reason, detail, exit_code, number = _BRAIN_COMPOSED_EXPECTATIONS[scenario]
    if scenario == "S19":
        detail = "core_cancelled"  # Original InvocationSession cancellation producer.
    if (''')
once('''    if scenario != "S09":
        return (
            value["exit_code"] != exit_code''','''    if scenario == "S19":
        return value["exit_code"] is not None or value["signal"] is not None
    if scenario not in {"S09", "S18", "S20", "S21"}:
        return (
            value["exit_code"] != exit_code''')
once('''        or value["reason"] not in ({"EXITED", "CANCELLED"} if scenario == "S09" else {"EXITED"})''','''        or value["reason"] not in {
            "S09": {"EXITED", "CANCELLED"}, "S18": {"TIMEOUT"},
            "S19": {"CANCELLED"}, "S20": {"RSS_LIMIT"}, "S21": {"CANCELLED"},
        }.get(scenario, {"EXITED"})''')
once('''    if runner["result_type"] == "AdmissionRefusal":
        return scenario != "S12" or ended != 0''','''    if runner["result_type"] == "AdmissionRefusal":
        return scenario != "S12" or ended != 0
    if scenario == "S19":
        return False  # Core's genuine local cancellation result intentionally has no CLI end.
    if scenario == "S20" and value["peak_rss_bytes"] <= _BRAIN_COMPOSED_RSS_CAP_BYTES:
        return True''')
insert='''def _brain_composed_status_refused(value: object, scenario: str) -> bool:
    if type(value) is not dict or set(value) != {"result_type", "report", "clock"}:
        return True
    if value["result_type"] != "AccountStatusReportV1":
        return True
    report, reads = value["report"], value["clock"]
    if (
        type(report) is not dict
        or set(report) != {
            "operation_version", "session_id", "operation_id", "context_sha256", "provider_id",
            "account_id", "installed", "cli_version", "tree_sha256", "version_ok", "signed_in",
            "auth_method", "reason", "observed_utc_ns",
        }
        or type(reads) is not dict or set(reads) != {"before_run_utc_ns", "after_run_utc_ns"}
        or any(type(item) is not int or item <= 0 for item in reads.values())
        or not 0 <= reads["after_run_utc_ns"] - reads["before_run_utc_ns"] <= _BRAIN_COMPOSED_FUNCTIONAL_WAIT_NS
        or type(report["observed_utc_ns"]) is not int
        or not reads["before_run_utc_ns"] <= report["observed_utc_ns"] <= reads["after_run_utc_ns"]
        or type(report["operation_version"]) is not int or report["operation_version"] != 1
        or report["provider_id"] != "claude_cli" or report["cli_version"] != "2.1.292"
        or report["installed"] is not True or report["version_ok"] is not True
        or report["signed_in"] is not (scenario == "S25")
        or report["auth_method"] != ("api_key" if scenario == "S25" else "none")
        or report["reason"] != _BRAIN_COMPOSED_EXPECTATIONS[scenario][0]
        or any(type(report[name]) is not str or re.fullmatch(r"[0-9a-f]{64}", report[name]) is None for name in ("tree_sha256", "operation_id", "context_sha256"))
        or type(report["account_id"]) is not str or re.fullmatch(r"acc_[0-9A-HJKMNP-TV-Z]{26}", report["account_id"]) is None
        or type(report["session_id"]) is not str or re.fullmatch(r"sgn_[0-9A-HJKMNP-TV-Z]{26}", report["session_id"]) is None
    ):
        return True
    return False


def _brain_composed_exec_failure_refused(value: object) -> bool:
    if (
        type(value) is not dict
        or set(value) != {"result_type", "pid", "wait_status", "peak_rss_bytes", "cleanup", "notice_sequence"}
        or value["result_type"] != "SpawnFailedError" or value["cleanup"] != "COMPLETE"
        or value["notice_sequence"] != "READY_THEN_FAILED"
        or type(value["pid"]) is not int or value["pid"] <= 0
        or type(value["peak_rss_bytes"]) is not int or value["peak_rss_bytes"] < 0
        or type(value["wait_status"]) is not int or not 0 <= value["wait_status"] <= _BRAIN_COMPOSED_MAX_WAIT_STATUS
    ):
        return True
    try:
        return os.waitstatus_to_exitcode(value["wait_status"]) == 0
    except ValueError:
        return True


def _brain_composed_memory_refused(value: object) -> bool:
    names = {
        "before_mono_ns", "after_mono_ns", "cgroup_limit_bytes", "cgroup_current_bytes",
        "mem_available_bytes", "declared_test2_budget_bytes", "allocation_bytes",
        "original_rss_cap_bytes", "headroom_bytes", "cgroup_limit_path",
    }
    if type(value) is not dict or set(value) != names:
        return True
    if any(type(value[name]) is not int or value[name] < 0 for name in names - {"cgroup_limit_path"}):
        return True
    return bool(
        value["before_mono_ns"] > value["after_mono_ns"]
        or value["allocation_bytes"] != _BRAIN_COMPOSED_RSS_ALLOCATION_BYTES
        or value["original_rss_cap_bytes"] != _BRAIN_COMPOSED_RSS_CAP_BYTES
        or value["declared_test2_budget_bytes"] != 4 * 1024 * 1024 * 1024
        or value["headroom_bytes"] != 1024 * 1024 * 1024
        or value["cgroup_current_bytes"] + value["allocation_bytes"] + value["headroom_bytes"] >= min(value["cgroup_limit_bytes"], value["declared_test2_budget_bytes"])
        or value["allocation_bytes"] + value["headroom_bytes"] >= value["mem_available_bytes"]
        or value["cgroup_limit_path"] not in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes")
    )


def _brain_composed_cancel_refused(value: object, runner: object, children: list[dict[str, Any]], observation: dict[str, Any]) -> bool:
    if (
        type(value) is not dict or set(value) != {
            "result", "full_result", "runner_peer_pid", "runner_peer_uid", "runner_peer_gid", "cli_ready_pid",
            "hello_echo_sha256", "invoke_sha256", "cancel_sha256", "result_frame_sha256", "synthetic_Core_dispatch_DATA_only",
        }
        or value["result"] != runner
        or value["runner_peer_pid"] != children[-1]["pid"]
        or type(value["runner_peer_pid"]) is not int
        or type(value["runner_peer_uid"]) is not int or value["runner_peer_uid"] != 1131
        or type(value["runner_peer_gid"]) is not int or value["runner_peer_gid"] != 1131
        or value["cli_ready_pid"] != observation["pid"]
        or type(value["cli_ready_pid"]) is not int
        or value["synthetic_Core_dispatch_DATA_only"] is not True
        or any(type(value[name]) is not str or re.fullmatch(r"[0-9a-f]{64}", value[name]) is None for name in ("hello_echo_sha256", "invoke_sha256", "cancel_sha256", "result_frame_sha256"))
    ):
        return True
    full = value["full_result"]
    if type(full) is not dict:
        return True
    return any(full.get(name) != expected for name, expected in {
        "reason": "PROV.CANCELLED", "detail_code": "core_cancelled", "exit_code": None,
        "signal": None, "output_json": None, "output_sha256": None, "outcome": "ABSTAIN",
    }.items())


'''
once('def brain_composed_native_findings(',insert+'def brain_composed_native_findings(')
# Replace only the existing case-loop; outer source/window/receipt binding stays original.
a=s.index('    workers: set[tuple[int, int]] = set()', s.index('def brain_composed_native_findings('))
b=s.index('    window = report.get("data_window")',a)
s=s[:a]+'''    workers: set[tuple[int, int]] = set()
    cli_pids: set[int] = set()
    last_read = 0
    for case, scenario in zip(cases, _BRAIN_COMPOSED_SCENARIOS, strict=True):
        if type(case) is not dict or case.get("scenario") != scenario:
            return failure
        required = {"scenario", "runner", "workers"}
        if scenario == "S16":
            required.add("execution_observation")
        elif scenario == "S22":
            required.add("exec_failure")
        else:
            required |= {"image_exit", "observation"}
        if scenario == "S19":
            required.add("core_cancel")
        if scenario == "S20":
            required.add("resource_preflight")
        if set(case) != required:
            return failure
        if scenario in {"S11", "S25"}:
            if _brain_composed_status_refused(case["runner"], scenario):
                return failure
        elif _brain_composed_runner_refused(case["runner"], scenario):
            return failure
        reads = case["runner"]["clock"]
        if reads["before_run_utc_ns"] < last_read:
            return failure
        last_read = reads["after_run_utc_ns"]
        if scenario == "S16":
            if case["execution_observation"] != dict.fromkeys(("client_execute_started", "helper_listener_received", "attest_listener_received", "cli_observation_present"), False):
                return failure
            roles = (("runner", 1131),)
        elif scenario == "S22":
            if _brain_composed_exec_failure_refused(case["exec_failure"]):
                return failure
            cli_pids.add(case["exec_failure"]["pid"])
            roles = (("attestd", 1120), ("runner", 1131))
        else:
            if _brain_composed_image_exit_refused(case["image_exit"], case["runner"], scenario):
                return failure
            if _brain_composed_observation_refused(case["observation"], status=scenario in {"S11", "S25"}):
                return failure
            cli_pids.add(case["observation"]["pid"])
            roles = (("attestd", 1120), ("core-cancel", 1001), ("runner", 1131)) if scenario == "S19" else (("attestd", 1120), ("runner", 1131))
        children = case["workers"]
        if type(children) is not list or len(children) != len(roles):
            return failure
        for child, (role, uid) in zip(children, roles, strict=True):
            if _brain_composed_worker_refused(child, role, uid):
                return failure
            workers.add((child["pid"], child["start_ticks"]))
        if scenario == "S19" and _brain_composed_cancel_refused(case["core_cancel"], case["runner"], children, case["observation"]):
            return failure
        if scenario == "S20" and _brain_composed_memory_refused(case["resource_preflight"]):
            return failure
    if (
        len(workers) != _BRAIN_COMPOSED_CASE_COUNT * _BRAIN_COMPOSED_WORKER_COUNT
        or len(cli_pids) != _BRAIN_COMPOSED_CASE_COUNT - 1
        or cli_pids & {row[0] for row in workers}
    ):
        return failure
'''+s[b:]
once('"format": "linux-gate.root-control.brain-b6-composed.v2",','"format": "linux-gate.root-control.brain-b6-composed.v3",')
once('"""Eighteen original ordinary calls only; never whole B6 or phase acceptance."""', '"""Twenty-six original scenario paths proposed; execution/whole B6 remain separate."""')
p=HERE/'source/scripts/linux_gate.py';p.parent.mkdir(parents=True,exist_ok=True);p.write_text(s,encoding='utf-8',newline='\n')
print('Same finite Gate grammar wired for ordinary/status/admission/actual stops/exec')
