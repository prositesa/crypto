"""Describe the repaired frozen helper scope without importing tests or running native code."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_4fe4177d-746-2")
OUT = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/helper-runtime/repair-first")
BASE = "7f99a1343ac532945f10077daf75bcc57c9e068f"
SOURCE = "deploy/router/brain_spawn_helper.py"
TEST = "tests/unit/deploy/test_brain_spawn_helper.py"
MATRIX = "tests/unit/brain/data/account_entry_matrix.json"


def saved(name: str) -> bytes:
    return subprocess.run(["git", "show", BASE + ":" + name], cwd=ROOT, capture_output=True, check=True).stdout


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name in (SOURCE, TEST):
        original = saved(name)
        path = OUT / (Path(name).stem + ".before-7f99.py")
        if path.exists():
            if path.read_bytes() != original:
                raise RuntimeError("original failing source snapshot differs")
        else:
            path.write_bytes(original)
    if saved(MATRIX) != (ROOT / MATRIX).read_bytes():
        raise RuntimeError("matrix payload changed")
    before = ast.parse(saved(TEST).decode("utf-8"))
    after = ast.parse((ROOT / TEST).read_text(encoding="utf-8"))
    old = {node.name: node for node in before.body if isinstance(node, ast.FunctionDef)}
    new = {node.name: node for node in after.body if isinstance(node, ast.FunctionDef)}
    changed = []
    for name, node in old.items():
        if ast.dump(node) != ast.dump(new[name]):
            changed.append(name)
        actual = iter(ast.dump(item) for item in ast.walk(new[name]) if isinstance(item, ast.Assert))
        for expected in (ast.dump(item) for item in ast.walk(node) if isinstance(item, ast.Assert)):
            if not any(item == expected for item in actual):
                raise RuntimeError("original 7f99 assertion changed: " + name)
    raw = new["test_v1_exit_preserves_raw_status_and_requires_complete_cleanup"]
    parameter = raw.decorator_list[0].args[1].elts[2]
    assert ast.dump(parameter) == ast.dump(ast.parse("int(signal.SIGKILL)", mode="eval").body)
    added = [TEST + "::" + name for name in new.keys() - old.keys() if name.startswith("test_")]
    native_first = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/helper-runtime/native-first/P6-HELPER-FIRST-7f99-result.json")
    data = {
        "status": "STATIC_ONLY_NATIVE_NOTRUN",
        "failing_source": BASE,
        "original_result": str(native_first),
        "original_result_sha256": hashlib.sha256(native_first.read_bytes()).hexdigest(),
        "original_native": "B100PASS2FAIL0other; original whole gate remains RED",
        "matrix_payload_sha256": hashlib.sha256((ROOT / MATRIX).read_bytes()).hexdigest(),
        "matrix_rows": len(json.loads((ROOT / MATRIX).read_text(encoding="utf-8"))["rows"]),
        "matrix_unknown_mode_note": "Abstract unknown mode is represented by denied bits0 solely for the same refusal branch, never as evidence of an actual unknown stat. Native stat results always have integer modes. Real OSError refusal is tested through owned Path.lstat and never converted to missing.",
        "all_original_7f99_assertions_preserved": True,
        "changed_old_test_functions": changed,
        "previously_failed_selectors": [TEST + "::test_account_entry_matrix_exact", TEST + "::test_v1_exit_preserves_raw_status_and_requires_complete_cleanup[9]"],
        "parameter_9_preflight": "Frozen AST exactly int(signal.SIGKILL), Linux raw9 from retained original B parameter id; strict type-int codec unchanged; the other3 raw-status parameters are retained, not requested again.",
        "new_unit_selectors": sorted(added),
        "affected_retained_sweep_scope": [TEST + "::test_uid_sweep_kills_a_setsid_grandchild_and_reaps_it", TEST + "::test_uid_sweep_does_not_touch_another_uid", TEST + "::test_uid_sweep_revalidates_identity_before_a_signal"],
        "new_supplemental_root_commands": ["python -m tests.unit.deploy.test_brain_spawn_helper --root-native-cleanup", "python -m tests.unit.deploy.test_brain_spawn_helper --root-native-lifecycle"],
        "new_supplemental_root_verdicts": ["ROOT_CLEANUP_FIXTURE_PASS", "ROOT_LIFECYCLE_FIXTURE_PASS"],
        "independent_review": "P6-IR-01 and P6-IR-04 repaired in source; independent final review/native acceptance pending",
        "external_helper_v1_abi": "unchanged",
        "new_allowlisted_modes_uids_limits": False,
        "files": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in (SOURCE, TEST)},
        "static_qualification_pointer": "C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/helper-runtime/latest-qualified.json",
        "phase6_accepted": False,
    }
    target = OUT / ("scope-" + data["files"][SOURCE][:16] + ".json")
    target.write_text(json.dumps(data, indent=2), encoding="utf-8")
    (OUT / "latest.json").write_text(json.dumps({"path": str(target)}, indent=2), encoding="utf-8")
    print(json.dumps({"path": str(target), "new_unit_selectors": sorted(added), "changed_old_test_functions": changed}))


if __name__ == "__main__":
    main()
