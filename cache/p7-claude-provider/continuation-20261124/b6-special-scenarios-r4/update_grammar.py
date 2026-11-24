"""Extend the existing external receipt DATA consumer; never execute it here."""
import ast,json
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO');HERE=ROOT/'.cache/p7-claude-provider/continuation-20261124/b6-special-scenarios-r4';R3=HERE.parent/'b6-call-scenarios-r3'
p=R3/'source/tests/unit/scaffold/test_linux_gate_brain_composed.py';s=p.read_text(encoding='utf-8')
scenarios=tuple(f'S{n:02d}' for n in range(1,27))
rows={}
for p in sorted((ROOT/'tests/fixtures/brain/claude_cli').glob('s*.json')):
 d=json.loads(p.read_text(encoding='utf-8'));rows[d['scenario']]=(d['expect']['reason'],d['expect']['detail_code'],d['input']['exit_code'],d['input']['signal'])
for label,value in [('SCENARIOS',scenarios),('EXPECTED',rows)]:
 n=next(n for n in ast.parse(s).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==label for t in n.targets));lines=s.splitlines(keepends=True);lines[n.lineno-1:n.end_lineno]=[label+' = '+repr(value)+'\n'];s=''.join(lines)
anchor='    before = {"dev": 1, "ino": 2, "uid": 0, "gid": 0, "mode": stat.S_IFDIR | 0o755, "ctime_ns": 3}'
assert s.count(anchor)==1
insert='''    # Explicit DATA grammar for the eight distinct native routes, never runtime proof.
    for index, case in enumerate(cases):
        scenario = case["scenario"]
        runner = case["runner"]
        if scenario in {"S11", "S25"}:
            started = runner["clock"]["before_run_utc_ns"]
            case["runner"] = {
                "result_type": "AccountStatusReportV1",
                "clock": {"before_run_utc_ns": started, "after_run_utc_ns": started + 3_000_000},
                "report": {
                    "operation_version": 1, "session_id": "sgn_" + "1" * 26,
                    "operation_id": "7" * 64, "context_sha256": "8" * 64,
                    "provider_id": "claude_cli", "account_id": "acc_01JABCDEFGHJKMNPQRSTVWXYZ0",
                    "installed": True, "cli_version": "2.1.292", "tree_sha256": "9" * 64,
                    "version_ok": True, "signed_in": scenario == "S25",
                    "auth_method": "api_key" if scenario == "S25" else "none",
                    "reason": EXPECTED[scenario][0], "observed_utc_ns": started + 2_000_000,
                },
            }
            case["observation"]["argv"] = ["auth", "status"]
            case["observation"]["stdin_sha256"] = hashlib.sha256(b"").hexdigest()
        elif scenario in {"S16", "S22"}:
            case["runner"] = {key: runner[key] for key in ("result_type", "reason", "detail_code", "clock")}
            case["runner"]["result_type"] = "AdmissionRefusal"
            case["runner"]["detail_code"] = "model_scope" if scenario == "S16" else "spawn_failed"
            if scenario == "S16":
                case["execution_observation"] = dict.fromkeys(("client_execute_started", "helper_listener_received", "attest_listener_received", "cli_observation_present"), False)
                case["workers"] = [case["workers"][1]]
            else:
                case["exec_failure"] = {
                    "result_type": "SpawnFailedError", "pid": case["observation"]["pid"],
                    "wait_status": 127 * 256, "peak_rss_bytes": 0,
                    "cleanup": "COMPLETE", "notice_sequence": "READY_THEN_EXEC_FAILED",
                }
            del case["observation"]
            del case["image_exit"]
        elif scenario in {"S18", "S19", "S20", "S21"}:
            case["image_exit"]["reason"] = {"S18": "TIMEOUT", "S19": "CANCELLED", "S20": "RSS_LIMIT", "S21": "CANCELLED"}[scenario]
            if scenario == "S20":
                case["image_exit"]["peak_rss_bytes"] = 1537 * 1024 * 1024
                case["resource_preflight"] = {
                    "before_mono_ns": 1, "after_mono_ns": 2,
                    "cgroup_limit_bytes": 4 * 1024**3, "cgroup_current_bytes": 256 * 1024**2,
                    "mem_available_bytes": 4 * 1024**3, "declared_test2_budget_bytes": 4 * 1024**3,
                    "allocation_bytes": 1537 * 1024**2, "original_rss_cap_bytes": 1536 * 1024**2,
                    "headroom_bytes": 1024**3, "cgroup_limit_path": "/sys/fs/cgroup/memory.max",
                }
            if scenario == "S19":
                runner.update(detail_code="core_cancelled", exit_code=None, signal=None)
                pid = case["observation"]["pid"]
                case["workers"].insert(1, _worker("core-cancel", 1001, pid + 3))
                full = {key: runner[key] for key in ("outcome", "reason", "detail_code", "exit_code", "signal", "lockdown_ok", "output_sha256", "quota_until_utc_ns", "started_utc_ns", "received_utc_ns", "latency_ms")}
                full.update(request_id="req_" + "1" * 26, provider_id="claude_cli", account_id="acc_01JABCDEFGHJKMNPQRSTVWXYZ0", model="claude-sonnet-4-5", model_reported=None, cli_version="2.1.292", output_json=None, stderr_sha256=None, usage=dict.fromkeys(("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_tokens", "cost_usd_estimate")))
                case["core_cancel"] = {
                    "result": dict(runner), "full_result": full,
                    "runner_peer_pid": case["workers"][-1]["pid"], "runner_peer_uid": 1131,
                    "runner_peer_gid": 1131, "runner_link_peer": {"pid": pid + 3, "uid": 1001, "gid": 1001},
                    "cli_ready_pid": pid, "hello_echo_sha256": "a" * 64,
                    "invoke_sha256": "b" * 64, "cancel_sha256": "c" * 64,
                    "result_frame_sha256": "d" * 64, "synthetic_Core_dispatch_DATA_only": True,
                }
'''
s=s.replace(anchor,insert+anchor)
s=s.replace('import copy\n','import copy\nimport hashlib\n')
s=s.replace('"linux-gate.root-control.brain-b6-composed.v2"','"linux-gate.root-control.brain-b6-composed.v3"')
s=s.replace('test_receipt_grammar_accepts_only_the_eighteen_ordinary_original_cases','test_receipt_grammar_distinguishes_the_twenty_six_original_paths')
# Model-only fixture has no process end; grammar creates none before specializing it.
s=s.replace('''        if number is None:
            assert exit_code is not None
            wait_status = exit_code * 256''','''        if number is None:
            wait_status = 0 if exit_code is None else exit_code * 256''')
s+='''

@pytest.mark.parametrize(
    ("scenario", "field", "changed"),
    [
        ("S16", "execution_observation", {}),
        ("S22", "exec_failure", {"result_type": "Exit", "wait_status": 0}),
        ("S19", "core_cancel", {"task_cancelled": True}),
        ("S20", "resource_preflight", {"rss_from_fixture_stop": True}),
    ],
)
def test_special_routes_require_actual_distinct_receipt_contracts(scenario: str, field: str, changed: object) -> None:
    result, inputs = _grammar_data()
    result["root_control"]["cases"][SCENARIOS.index(scenario)][field] = changed
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def test_model_refusal_never_accepts_a_fabricated_cli_observation() -> None:
    result, inputs = _grammar_data()
    case = result["root_control"]["cases"][SCENARIOS.index("S16")]
    case["observation"] = result["root_control"]["cases"][0]["observation"]
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def test_core_cancel_binds_the_original_runner_peer_read_to_real_core_worker() -> None:
    result, inputs = _grammar_data()
    case = result["root_control"]["cases"][SCENARIOS.index("S19")]
    case["core_cancel"]["runner_link_peer"]["uid"] = 0
    assert gate.brain_composed_native_findings(result, inputs, RUN)
'''
p=HERE/'source/tests/unit/scaffold/test_linux_gate_brain_composed.py';p.parent.mkdir(parents=True,exist_ok=True);p.write_text(s,encoding='utf-8',newline='\n')
print('Original scaffold grammar consumer updated to v3, with distinct special-route negatives')
