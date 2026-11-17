"""Build this one read-only evidence packet and run finite inert arithmetic controls."""

import ast
from copy import deepcopy
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import runpy

E = Path(__file__).resolve().parent
B = E.parent
P = B / "router-target-selector-three-small-probe-plan-v1"
D = P / "actual-v1"
PINS = {}


def read(path, expected=None):
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if expected is not None and digest != expected:
        raise ValueError("pinned input changed: " + str(path))
    PINS[str(path)] = digest
    return raw


def document(path, expected=None):
    return json.loads(read(path, expected))


def write(name, value):
    path = E / name
    if path.exists():
        raise FileExistsError(path)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def utc_ns(text):
    value = datetime.fromisoformat(text)
    if value.utcoffset() is None or value.utcoffset().total_seconds() != 0:
        raise ValueError("native UTC timestamp required")
    delta = value - datetime(1970, 1, 1, tzinfo=UTC)
    return (delta.days * 86400 + delta.seconds) * 1_000_000_000 + delta.microseconds * 1000


calculator = runpy.run_path(str(E / "timing_bound.py"))
evaluate = calculator["evaluate"]
lower_ns = calculator["command_lower_ns"]
keys = calculator["QUALIFICATIONS"]
verified = {key: True for key in keys}
runner_path = P / "public-inputs/scripts/linux_gate.py"
runner = read(runner_path, "589348cda3576975d39c8f3353e5a8be073bffdc6e3a7c48bfe1951f6a05d8dc")
parsed = ast.parse(runner.decode("utf-8"))
classes = {node.name: node for node in parsed.body if isinstance(node, ast.ClassDef)}
methods = {}
for class_name, method_name in (("_Stopwatch", "__init__"), ("_Stopwatch", "seconds_since"),
                                ("_InnerRun", "pytest")):
    node = next(n for n in classes[class_name].body
                if isinstance(n, ast.FunctionDef) and n.name == method_name)
    methods[class_name + "." + method_name] = {
        "first_line": node.lineno, "last_line": node.end_lineno,
        "source": ast.get_source_segment(runner.decode("utf-8"), node),
    }

def row(label, start, finish, duration, error=0):
    return {"label": label, "before_utc_ns": start, "after_utc_ns": finish,
            "command_lower_ns": duration, "before_error_ns": error, "after_error_ns": error}


controls = []
positive = [row("a", 0, 10_000, 9_000), row("b", 1_000, 11_000, 9_000),
            row("c", 2_000, 12_000, 9_000)]
answer = evaluate(positive, verified, evidence_kind="INERT_SYNTHETIC")
assert answer["status"] == "INERT_CONDITIONAL_OVERLAP"
assert answer["common_duration_lower_ns"] == 6_000
controls.append({"id": "synthetic_positive_three_intervals", "result": answer})

for name, mutated in (
    ("zero_touch_not_positive", [row("a", 0, 10, 5), row("b", 0, 10, 5), row("c", 0, 10, 5)]),
    ("disjoint_intervals_unproven", [row("a", 0, 1, 1), row("b", 2, 3, 1), row("c", 4, 5, 1)]),
    ("error_margin_consumes_positive", [dict(item, before_error_ns=4_000, after_error_ns=4_000)
                                          for item in positive]),
):
    result = evaluate(mutated, verified, evidence_kind="INERT_SYNTHETIC")
    assert result["status"] == "UNPROVEN"
    controls.append({"id": name, "result": result})
for key in keys:
    result = evaluate(positive, dict(verified, **{key: False}), evidence_kind="INERT_SYNTHETIC")
    assert result["status"] == "UNPROVEN" and key in result["missing"]
    controls.append({"id": "missing_qualification_" + key, "result": result})
for field in ("before_utc_ns", "after_utc_ns", "before_error_ns", "after_error_ns", "command_lower_ns"):
    changed = deepcopy(positive)
    changed[0][field] = None
    result = evaluate(changed, verified, evidence_kind="INERT_SYNTHETIC")
    assert result["status"] == "UNPROVEN"
    controls.append({"id": "unknown_" + field, "result": result})
for name, changed in (
    ("bool_not_integer", [dict(positive[0], before_utc_ns=True), *positive[1:]]),
    ("negative_error", [dict(positive[0], before_error_ns=-1), *positive[1:]]),
    ("reversed_causal_anchors", [row("a", 20, 10, 1), *positive[1:]]),
    ("duration_exceeds_envelope", [row("a", 0, 10, 11), *positive[1:]]),
    ("duplicate_identity", [positive[0], positive[0], positive[2]]),
):
    try:
        evaluate(changed, verified, evidence_kind="INERT_SYNTHETIC")
    except ValueError:
        controls.append({"id": name, "result": "INPUT_REFUSED"})
    else:
        raise AssertionError(name)
assert lower_ns("6.3", None) is None
assert lower_ns("6.3", 200_000_000) == 6_000_000_000
assert lower_ns("0.09", 0) == 0
assert lower_ns("6.3", 200_000_000, 100_000_000) == 5_900_000_000
controls.append({"id": "unknown_overhead_is_not_zero_and_explicit_rounding_loss", "result": "PASS"})
for value in (True, "NaN", "Infinity", "-1"):
    try:
        lower_ns(value, 0)
    except ValueError:
        controls.append({"id": "invalid_duration_" + str(value), "result": "INPUT_REFUSED"})
    else:
        raise AssertionError(value)

# Counterexample: three actual commands are disjoint, while each surrounding
# timer includes later report processing. Blindly treating the step as command
# duration yields a positive purported common interval. No runtime is involved.
counterexample = {
    "kind": "INERT_SYNTHETIC_COUNTEREXAMPLE_NOT_RUNTIME",
    "actual_commands_ns": [[0, 1_000_000_000], [2_000_000_000, 3_000_000_000],
                           [4_000_000_000, 5_000_000_000]],
    "containing_step_intervals_ns": [[0, 10_000_000_000], [2_000_000_000, 12_000_000_000],
                                    [4_000_000_000, 14_000_000_000]],
    "non_command_overhead_ns": [9_000_000_000] * 3,
}
wrong_lower = lower_ns("10.0", 0)
wrong = [row("a", 0, 10_000_000_000, wrong_lower),
         row("b", 2_000_000_000, 12_000_000_000, wrong_lower),
         row("c", 4_000_000_000, 14_000_000_000, wrong_lower)]
wrong_answer = evaluate(wrong, verified, evidence_kind="INERT_SYNTHETIC")
assert wrong_answer["common_duration_lower_ns"] == 5_800_000_000
correct_lower = lower_ns("10.0", 9_000_000_000)
correct = [row("a", 0, 10_000_000_000, correct_lower),
           row("b", 2_000_000_000, 12_000_000_000, correct_lower),
           row("c", 4_000_000_000, 14_000_000_000, correct_lower)]
correct_answer = evaluate(correct, verified, evidence_kind="INERT_SYNTHETIC")
assert correct_answer["status"] == "UNPROVEN"
counterexample["INVALID_assumption_step_equals_command"] = wrong_answer
counterexample["certified_command_duration_result"] = correct_answer
controls.append({"id": "reject_surrounding_step_as_command_duration", "result": counterexample})

old_final = document(D / "terminal-source-author-audit-v1/FINAL_RESULT_v2.json",
                     "1dbf24c1f207cd144273f597935421f232553518972f9e6ed42b00778cc7f769")
assert old_final["overlap"]["actual_same_owned_run_process_lifetime_overlap"] == "UNPROVEN"
old_rows = []
observations = []
optimistic_rows = []
for target in ("test", "test2", "test3"):
    result = document(D / "batch" / target / "RESULT.json")
    after = document(D / "after" / (target + ".json"))
    before = document(D / "baseline" / (target + ".json"))
    summary = result["summary"]
    start = utc_ns(summary["started_utc"])
    finish = after["observed_utc_ns"]
    seconds = summary["steps"]["pytest-A"]["seconds"]
    assert result["exit"] == 0 and summary["router"]["removed"] is True
    assert summary["steps"]["pytest-A"]["report"]["outcomes"] == {"passed": 3}
    old_rows.append(row(target, start, finish, None, None))
    optimistic_rows.append(row(target, start, finish, lower_ns(seconds, 0)))
    observations.append({
        "target": target, "native_S_utc_ns": start, "native_F_utc_ns": finish,
        "surrounding_pytest_step_seconds": str(seconds),
        "command_duration_lower_ns": None, "non_command_overhead_upper_ns": None,
        "native_baseline_utc_ns": before["observed_utc_ns"],
        "native_baseline_monotonic_ns": before["monotonic_ns"],
        "native_after_monotonic_ns": after["monotonic_ns"],
        "endpoint_utc_delta_minus_monotonic_delta_ns": (
            finish - before["observed_utc_ns"] - after["monotonic_ns"] + before["monotonic_ns"]),
        "endpoint_consistency_is_clock_stability_proof": False,
        "native_before_has_paired_monotonic": False,
        "after_has_empty_owned_processes": after["owned_pytest_processes"] == [],
        "after_has_empty_lock": after["lock_record"] == {"status": "OBSERVED", "value": ""},
    })
actual = evaluate(old_rows, {key: False for key in keys}, evidence_kind="NATIVE_OBSERVATIONS")
assert actual["status"] == "UNPROVEN"
optimistic = evaluate(optimistic_rows, verified, evidence_kind="INERT_SYNTHETIC")
assert optimistic["status"] == "UNPROVEN" and optimistic["common_duration_lower_ns"] < 0

proof = {
    "schema": "conditional-command-overlap-bound-preparation-v1",
    "status": "PREPARATION_ONLY_ROOT_REVIEW_PENDING",
    "original_formula_disposition": "CONDITIONAL_MATH_VALID_BUT_ORIGINAL_STEP_DURATION_IS_NOT_A_CERTIFIED_COMMAND_LOWER_BOUND",
    "model": [
        "For each command, true interval [A_i,B_i] lies after before-event S_i and before after-event F_i.",
        "All true events are expressed on one qualified common timeline. B_i-A_i >= L_i >= 0.",
        "Recorded s_i has error eS_i: S_i >= s_i-eS_i. Recorded f_i has error eF_i: F_i <= f_i+eF_i.",
        "A_i <= B_i-L_i <= F_i-L_i <= f_i+eF_i-L_i (upper bound on start).",
        "B_i >= A_i+L_i >= S_i+L_i >= s_i-eS_i+L_i (lower bound on end).",
        "U=max_i(f_i+eF_i-L_i); V=min_i(s_i-eS_i+L_i). If V-U>0, every command contains [U,V].",
        "V-U<=0 is inconclusive, not proof of no overlap. A point touching at V=U does not prove positive-duration overlap.",
    ],
    "duration_correction": {
        "formula": "L=max(0,floor(step_seconds*1e9)-100000000-Omax-duration_conversion_loss_ns)",
        "Omax": "Certified upper bound on ALL time in the timed step outside the selected command interval, including subprocess setup/wait overhead and post-return report stat/read/parse.",
        "unknown_Omax": "L remains UNKNOWN; never assume Omax=0.",
        "original_runner_finding": "Timer begins before subprocess.run and is read after report.is_file/read_text/json.loads. Thus reported step duration is not a lower bound on subprocess command duration.",
        "source": methods,
        "future_original_step_only": "Using the duration for the enclosing timed STEP could prove only overlap of those STEP intervals, including report processing. It cannot prove command overlap.",
    },
    "clock_qualification": [
        "Native UTC observations only; host launch/archive timestamps never enter this bound.",
        "Qualify each selected clock producer and common timeline identity, timestamp precision/read skew and a bound on UTC mapping error throughout the relevant interval.",
        "If elapsed time is from monotonic, certify its conversion to that common timeline; subtract worst-case conversion loss from L.",
        "Paired UTC/monotonic samples bracketed before and after can reveal an inconsistent clock but matching endpoints cannot rule out intermediate jumps and reversals.",
        "A same-router-kernel statement alone is not such evidence. Unbounded drift/discontinuity, missing pair or unknown timeline leaves result UNPROVEN.",
        "No inference of clock stability is made from these old endpoint samples.",
    ],
    "future_data_contract": {
        "roles": ["formal206 native A on test2", "formal206 native B on test3", "genuinely required P5 job on reserved test"],
        "per_command": ["exact source/tool/run/target/command identity and pinned original summary",
                        "native S causally before command, UTC timestamp plus qualified uncertainty",
                        "native F after original wrapper terminal and cleanup, UTC timestamp plus qualified uncertainty",
                        "certified L on common timeline and its duration producer evidence; unknown overhead is not zero",
                        "native paired monotonic/UTC records and independent common-clock/error qualification"],
        "collection": "Only the next genuinely required jobs under Root release. Immediate per-target F reduces overhead but does not create missing duration/clock proof. No replay or new probe authorized by this preparation.",
        "result_limits": "A positive conditional bound proves selected COMMAND interval overlap only. It does not prove simultaneous test bodies, CPU execution, independent hardware, heavy capacity, or Phase5/6 acceptance.",
        "review": "Calculator arithmetic cannot authenticate evidence. Root must review the producer, chronology, source identity, duration bound and clock qualification before any native conclusion.",
    },
    "synthetic_controls_count": len(controls),
    "old9": {
        "source": "8581406cd165e62e4089b0da31320182c0485a20",
        "preserved_original_9pass": True,
        "observations": observations, "evaluation": actual,
        "optimistic_arithmetic_ONLY_invalid_zero_overhead_and_zero_clock_error_assumptions": optimistic,
        "optimistic_arithmetic_is_evidence": False,
        "conclusion": "UNPROVEN unchanged. Neither duration/clock qualification exists; even invalid optimistic arithmetic has no positive bound. No 2.98-second estimate is reinstated.",
    },
    "scope": "Read-only pinned public source and saved native artifact interpretation; pure inert arithmetic only. No product/test imports, SSH, test/gate/replay, argv/PID reads, source edits, Git/HF edits or old artifact edits.",
}
controls_sha = write("CONTROLS.json", {"kind": "PURE_INERT_ONLY", "pass": len(controls), "fail": 0, "controls": controls})
proof_sha = write("RESULT.json", proof)
for path, digest in PINS.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest, path
for name in ("timing_bound.py", "PREPARE.py"):
    raw = (E / name).read_bytes()
    compile(raw.decode("utf-8"), str(E / name), "exec")
    PINS[str(E / name)] = hashlib.sha256(raw).hexdigest()
checkpoint = {
    "schema": "timing-bound-preparation-checkpoint-v1",
    "status": "FROZEN_PREPARATION_ONLY_ROOT_REVIEW_PENDING",
    "RESULT_sha256": proof_sha, "CONTROLS_sha256": controls_sha,
    "inputs_and_calculator": PINS, "input_before_after_equal": True,
    "pure_control_count": len(controls), "pure_control_fail": 0,
    "old9_command_overlap": "UNPROVEN",
    "runtime_invoked": False,
    "next": "Root reviews conditional proof and original-step-duration limitation before applying to a genuinely required future job. No new run is authorized by this packet.",
}
checkpoint_sha = write("CHECKPOINT.json", checkpoint)
print(json.dumps({"checkpoint_sha256": checkpoint_sha, "result_sha256": proof_sha,
                  "controls_sha256": controls_sha, "controls_pass": len(controls),
                  "old9": "UNPROVEN", "runtime_invoked": False}))
