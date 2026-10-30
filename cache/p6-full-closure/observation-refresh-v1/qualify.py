"""Test-only diagnostic source qualification; never import/run tests or mutate Git."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9")
OUT = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/observation-refresh-v1")
PRODUCTION = "deploy/router/brain_startup.py"
TEST = "tests/unit/deploy/test_brain_startup.py"
PINS = {
    PRODUCTION: "7944714223bdcc7500ce5428fe1c020d53edc1eef7b08e66d2a6ac256ae177c9",
    TEST: "a8db1915a3da5147709f408019cd3391c82a036913f6f21832992e974aa2dd45",
}
CASES = ["read", "content", "mode", "inode", "symlink", "removed"]
NEW = {
    "test_observation_publisher_refuses_actual_nonroot_ancestry_before_writing",
    "_refresh_stat",
    "_read_observation_as_runner",
    "_interleave_refresh",
    "_check_refresh_interleaving",
    "_check_refreshed_target",
    "_native_observation_refresh",
    "_native_observation_refresh_main",
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    frozen = {name: (ROOT / name).read_bytes() for name in PINS}
    old = {}
    for name, expected in PINS.items():
        data = (OUT / "preimage" / name).read_bytes()
        if sha(data) != expected:
            raise RuntimeError("preimage changed: " + name)
        old[name] = data
        if b"\r" in frozen[name] or not frozen[name].endswith(b"\n"):
            raise RuntimeError("source must remain UTF8+LF")
    if frozen[PRODUCTION] != old[PRODUCTION]:
        raise RuntimeError("production changed before actual causal proof")
    before = ast.parse(old[TEST].decode("utf-8"))
    after = ast.parse(frozen[TEST].decode("utf-8"))
    old_functions = {node.name: node for node in before.body if isinstance(node, ast.FunctionDef)}
    new_functions = {node.name: node for node in after.body if isinstance(node, ast.FunctionDef)}
    if new_functions.keys() - old_functions.keys() != NEW:
        raise RuntimeError("unexpected added function")
    for name, node in old_functions.items():
        if ast.dump(node) != ast.dump(new_functions[name]):
            raise RuntimeError("an existing test/function/assertion changed: " + name)
    constants = {
        node.targets[0].id: ast.literal_eval(node.value)
        for node in after.body
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
    }
    if list(constants["_REFRESH_CASES"]) != CASES or constants["_RUNNER_UID"] != 1131:
        raise RuntimeError("literal native case/UID contract changed")
    for node in ast.walk(after):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize":
            names = ast.literal_eval(node.args[0])
            if isinstance(names, str):
                names = names.split(",")
            if any(name.strip() == "request" for name in names):
                raise RuntimeError("reserved pytest parameter")
    hooks = [
        node for name in NEW for node in ast.walk(new_functions[name])
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "setattr"
    ]
    hook_names = [ast.literal_eval(node.args[1]) for node in hooks]
    if sorted(hook_names) != sorted(["OBSERVATIONS", "OBSERVATIONS", "_write_all"]):
        raise RuntimeError("unexpected metadata/UID/predicate hook")
    selector = TEST + "::test_observation_publisher_refuses_actual_nonroot_ancestry_before_writing"
    version = OUT / ("test-only-" + sha(frozen[TEST])[:16])
    version.mkdir(exist_ok=True)
    for name, data in frozen.items():
        target = version / "source" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.read_bytes() != data:
            raise RuntimeError("source evidence collision")
        target.write_bytes(data)
    input_names = ["deploy/router/brain_spawn_helper.py", "deploy/router/brain_root_policy.py", "pyproject.toml"]
    inputs = {name: (ROOT / name).read_bytes() for name in input_names}
    commands = [
        ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", "format", "--check", "--cache-dir", str(OUT / "ruff-cache"), TEST],
        ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", "check", "--cache-dir", str(OUT / "ruff-cache"), TEST],
        ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-I", "-m", "mypy", "--cache-dir", str(OUT / "mypy-cache"), TEST],
    ]
    checks = []
    for index, command in enumerate(commands):
        result = subprocess.run(command, cwd=ROOT, check=False, capture_output=True)
        raw = result.stdout + result.stderr
        log = version / (str(index) + ".txt")
        log.write_bytes(raw)
        checks.append({"argv": command, "exit": result.returncode, "raw": str(log), "sha256": sha(raw)})
        if result.returncode:
            (version / "failed-static.json").write_text(json.dumps({"pins": {name: sha(data) for name, data in frozen.items()}, "checks": checks}, indent=2), encoding="utf-8")
            print(raw.decode("utf-8"))
            raise SystemExit(result.returncode)
    for name, data in frozen.items():
        if (ROOT / name).read_bytes() != data:
            raise RuntimeError("source changed during static qualification")
    for name, data in inputs.items():
        if (ROOT / name).read_bytes() != data:
            raise RuntimeError("input changed during static qualification")
    receipt = {
        "status": "TEST_ONLY_STATIC_GREEN_NATIVE_NOTRUN_PRODUCTION_FROZEN",
        "claim": "72a7b9d6c",
        "source_pins": {name: sha(data) for name, data in frozen.items()},
        "preimage_pins": PINS,
        "existing_functions_AST_exact": sorted(old_functions),
        "all_existing_cases_payloads_assertions_unchanged": True,
        "production_preimage_byte_exact": True,
        "new_functions": sorted(NEW),
        "ordinary_selectors": [selector],
        "ordinary_case_count": 1,
        "literal_selector_AST_preflight": True,
        "reserved_request_absent": True,
        "native_commands": [["python", "-m", "tests.unit.deploy.test_brain_startup", "--root-native-observation-refresh", case] for case in CASES],
        "native_expected_terminal_schema": {
            "status": "ROOT_OBSERVATION_REFRESH_PASS (successful oracle) or ROOT_OBSERVATION_REFRESH_FAILED (actual failing oracle; process remains nonzero)",
            "case": "one literal case",
            "controls": ["actual_root_observation_refresh_<case>"],
            "evidence": "actual before/interleaved stat integers including atime; synthetic old/new bytes hex; read case actual UID1131 raw waitpid status0; successful read refresh final stat",
            "fixture_removed": True,
            "production_release_accepted": False,
        },
        "native_fixture_prefix": "/run/brain-observation-fixture-",
        "native_control_count": 6,
        "positive_oracle": "real root0444 previous observation with atime0; real child drops groups and real/effective UID/GID1131, reads exact previous bytes; actual atime must advance and all dev/ino/uid/gid/fullmode/nlink/size/mtime_ns/ctime_ns remain exact; publisher must successfully replace with exact canonical successor bytes",
        "negative_oracles": {
            "content": "append valid JSON whitespace then restore0444; real size+1/sameinode/mode; exact OBSERVATION_TARGET_CHANGED before replacing",
            "mode": "chmod0400/sameinode+size; exact refusal",
            "inode": "atomic same-byte regular-file replacement, mode0444 and same mtime_ns; actual inode differs; exact refusal",
            "symlink": "replace target with real symlink to synthetic sentinel; exact refusal and sentinel intact",
            "removed": "unlink target between snapshots; exact refusal and no successor published",
        },
        "scheduling_hook": "Only _write_all interleave after real temporary write. _target, os.stat/lstat/fstat, UID, atime, identity predicates, and clocks are never mocked. Fixture path selection alone is injected.",
        "expected_first_stage": "Read control is a desired-success oracle, not an expected-failure assertion. ROOT must run unchanged production first; any failed atime-change precondition is unqualified, never faked.",
        "checks": checks,
        "input_pins": {name: sha(data) for name, data in inputs.items()},
        "native": "NOTRUN_BY_WORKER",
        "Git_HANDOFF_services_provider_CLI_credentials": "NOT_TOUCHED",
        "remaining": "ROOT freeze/new ordinary1 and ROOT6 causal controls against frozen79447142; production repair only after actual proof or explicit release; same reviewer disposition remains OPEN",
        "phase6_accepted": False,
    }
    ready = version / "ready-static.json"
    ready.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    (OUT / "latest.json").write_text(json.dumps({"path": str(ready)}, indent=2), encoding="utf-8")
    print(json.dumps({"receipt": str(ready), "pins": receipt["source_pins"], "ordinary_selectors": [selector], "native_cases": CASES}))


if __name__ == "__main__":
    main()
