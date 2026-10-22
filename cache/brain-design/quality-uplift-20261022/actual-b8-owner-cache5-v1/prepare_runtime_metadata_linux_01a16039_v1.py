"""Prepare only source copy/AST/pins; never import product or pytest/runner."""

import ast
import hashlib
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
read = lambda path: json.loads(path.read_bytes())
write = lambda path, value: path.write_bytes((json.dumps(value, indent=2) + "\n").encode())
source = read(HERE / "source-pins-final-v1.json")
assert len(source) == 29
assert sha(HERE / "source-static-preparation-packet-linux-01a16039-v1.json") == "4a7cdd8e08b859bfda4a69b0accb3ee1945fd475de31d4b15beaf1c4f098800f"
assert sha(HERE / "source-static-completed-root-review-v1.json") == "0f7758dd62765c612493bb1ad48b5133abc0a2ed4d829b8f2f2d773ec520bc3f"
assert sha(HERE / "source-static-independent-peer-r11-v1.json") == "f217f87040d2f425def29233f431246c3808eacbcffd81cb9f2cb2837d90da3a"
runtime = HERE / "runtime-source-v1"
assert not runtime.exists()
for relative, expected in source.items():
    assert sha(HERE / "source" / relative) == sha(HERE / "frozen-source-v1" / relative) == expected
    path = runtime / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((HERE / "frozen-source-v1" / relative).read_bytes())
conftest_raw = (ROOT / "tests/conftest.py").read_bytes()
assert "tests/conftest.py" not in source
(runtime / "tests/conftest.py").write_bytes(conftest_raw)
runtime_pins = {p.relative_to(runtime).as_posix(): sha(p) for p in sorted(runtime.rglob("*")) if p.is_file()}
assert len(runtime_pins) == 30
assert all(not relative.startswith((".git/", ".cache/", ".claude/")) and not Path(relative).name.lower().startswith(".env") for relative in runtime_pins)
write(HERE / "runtime-input-pins-v1.json", runtime_pins)
packet = read(HERE / "source-static-preparation-packet-linux-01a16039-v1.json")
family_counts = {module + "::" + row["function"]: row["AST_forecast_only"]
    for module, rows in packet["test_forecast"].items() for row in rows}
module_counts = {module: sum(row["AST_forecast_only"] for row in rows)
    for module, rows in packet["test_forecast"].items()}
assert sum(module_counts.values()) == sum(family_counts.values()) == 65
plan = {"status": "PREPARED_METADATA_ONLY_NOT_EXECUTED_NO_ACTUAL_GUARD_FROZEN",
    "selectors": list(module_counts), "runtime_input_files": 30,
    "source_static_files_unchanged": 29,
    "runtime_inputs": "frozen29 source/config rawexact + original full tests/conftest.py raw1; no stub/candidate edit",
    "runtime_input_pins_sha256": sha(HERE / "runtime-input-pins-v1.json"),
    "candidate29_pins_sha256": sha(HERE / "source-pins-final-v1.json"),
    "original_full_conftest_sha256": hashlib.sha256(conftest_raw).hexdigest(),
    "original_pyproject_sha256": source["pyproject.toml"],
    "AST_forecast_cases_not_precollected": 65,
    "expected_family_case_counts_from_AST": family_counts,
    "expected_module_case_counts_from_AST": module_counts,
    "strict_collected_identity_check": "In authorized runtime only: unique collection IDs, AST family/count exact, same ordered vv/hook/JUnit IDs, every setup/call/teardown passed, zero collection errors/skips/deselects. No collection performed during preparation.",
    "images": {"amd64": "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba",
        "arm64": "sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e"},
    "legs": [{"architecture": architecture, "leg": leg, "hard_timeout_seconds": 300}
        for architecture in ("amd64", "arm64") for leg in ("A", "B")],
    "environment": {"A": {"LC_ALL": "C", "PYTHONUTF8": "0", "HYPOTHESIS_PROFILE": "gate"},
        "B": {"LC_ALL": "C.UTF-8", "LANG": "C.UTF-8", "PYTHONUTF8": "1", "TZ": "UTC", "HYPOTHESIS_PROFILE": "gate"}},
    "security": "fresh each leg; sequential MAXONE private functional; image immutable/pullnever; networknone/rootRO/UID:GID1000/defaultHOME/capsnone/noNewPrivs/private30RO+controlRO/tmpfs512MiB/memory512m",
    "root_and_cutdir": "/tmp/source with original config/full conftest; --rootdir=/tmp/source --confcutdir=/tmp/source, no ancestor conftest or stubs",
    "stop": "Any RED/source drift/infra/metadata/absence failure stops remaining legs; preserve raw and terminal; no automatic retry/fix.",
    "actual_guard": "Root must create fresh b8-owner.actual-guard.v1 after its next checkpoint, pin in separate release. Preparation does not freeze/recheck actual state or SAME2.",
    "limits": ["No old52/139/87 suites or unrelated baseline rerun", "No currentCLK/UTC/account/model/provider/READY/STRONG/financial authority", "CFE-S01 actual package opening stays NONCLEAR, fake sink is not durable B7", "No product imports/pytestcollection/functions/execution during this metadata preparation"]}
write(HERE / "runtime-plan-v1.json", plan)
host, inner = "run_b8_owner_host_linux_01a16039_v1.py", "run_b8_owner_inner_linux_01a16039_v1.py"
for name in (host, inner):
    ast.parse((HERE / name).read_bytes(), filename=name)
template = {"status": "TEMPLATE_NOT_A_RELEASE_NO_EXECUTION",
    "host_sha256": sha(HERE / host), "inner_sha256": sha(HERE / inner),
    "plan_sha256": sha(HERE / "runtime-plan-v1.json"), "runtime_input_pins_sha256": sha(HERE / "runtime-input-pins-v1.json"),
    "source_static_packet_sha256": sha(HERE / "source-static-preparation-packet-linux-01a16039-v1.json"),
    "root_source_static_review_path": str(HERE / "source-static-completed-root-review-v1.json"),
    "root_source_static_review_sha256": sha(HERE / "source-static-completed-root-review-v1.json"),
    "independent_source_static_review_path": str(HERE / "source-static-independent-peer-r11-v1.json"),
    "independent_source_static_review_sha256": sha(HERE / "source-static-independent-peer-r11-v1.json"),
    "actual_guard_path": "ROOT_MUST_CREATE_FRESH_AFTER_CHECKPOINT",
    "actual_guard_sha256": "ROOT_MUST_PIN_FRESH_GUARD"}
write(HERE / "runtime-release-field-template-v1.json", template)
preparation = {"status": "B8_NEW_MODULES_HARNESS_METADATA_ONLY_PREPARED_NOT_EXECUTED",
    "source_static_packet_unchanged_sha256": template["source_static_packet_sha256"],
    "host_sha256": sha(HERE / host), "inner_sha256": sha(HERE / inner),
    "plan_sha256": sha(HERE / "runtime-plan-v1.json"), "runtime_input_pins_sha256": template["runtime_input_pins_sha256"],
    "input_files": 30, "candidate29_frozen_unchanged": True, "original_full_conftest_addition": template["runtime_input_pins_sha256"],
    "module_forecasts_not_collected": module_counts, "families_forecast": len(family_counts),
    "source_static_root_review_sha256": template["root_source_static_review_sha256"],
    "source_static_independent_peer_sha256": template["independent_source_static_review_sha256"],
    "actual_guard_not_created_or_frozen_here": True,
    "product_imports_pytestcollection_or_functional": 0,
    "release_required": "Guarded host refuses template; separate exact root release and fresh root guard required before --execute.",
    "host_invocation_later_only": "C:/Python314/python.exe -I run_b8_owner_host_linux_01a16039_v1.py --execute --root-release <root-issued-release>",
    "helper_sha256": sha(Path(__file__))}
write(HERE / "runtime-harness-preparation-v1.json", preparation)
assert hashlib.sha256((ROOT / "tests/conftest.py").read_bytes()).hexdigest() == plan["original_full_conftest_sha256"]
for relative, expected in source.items():
    assert sha(HERE / "source" / relative) == sha(HERE / "frozen-source-v1" / relative) == expected
print(json.dumps({"preparation_sha256": sha(HERE / "runtime-harness-preparation-v1.json"),
    "host_sha256": preparation["host_sha256"], "inner_sha256": preparation["inner_sha256"],
    "plan_sha256": preparation["plan_sha256"], "runtime30_pins_sha256": preparation["runtime_input_pins_sha256"],
    "forecast_only": module_counts, "runtime": 0}))
