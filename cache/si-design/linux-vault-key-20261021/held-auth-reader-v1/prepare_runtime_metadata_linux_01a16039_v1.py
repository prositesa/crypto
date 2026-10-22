"""Stdlib-only preparation: immutable source22, AST forecasts and guarded harness pins."""

import ast
import hashlib
import json
import shutil
from pathlib import Path

BASE = Path(__file__).resolve().parent
PLAN = BASE / "runtime-plan-linux-01a16039-v1.json"
assert not PLAN.exists()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(directory):
    return {p.relative_to(directory).as_posix(): sha(p)
            for p in sorted(directory.rglob("*")) if p.is_file()}


def load(path):
    return json.loads(path.read_bytes())


def write_json(path, value):
    path.write_bytes((json.dumps(value, indent=2, ensure_ascii=True) + "\n").encode("utf-8"))


packet = {"path": "source-static-preparation-packet-r11-v1.json",
    "sha256": "5539fd98c128b44a2d3383296d61272e629b55959f2b13c1e2ea9f20712de8aa"}
root_review = {"path": "source-static-completed-root-review-v1.json",
    "sha256": "0936292065906ab3cde4f36447341600edd6115db4fdf5fc3ac902d32411c7bd"}
peer = {"path": "source-static-independent-peer-linux-01a16039-v2.json",
    "sha256": "df1a2837f54d183eb67b70448cfc7d517c7a0ae554b96523ac07106b3b004af7"}
for item in (packet, root_review, peer):
    assert sha(BASE / item["path"]) == item["sha256"]
expected = load(BASE / "source22-pins.json")
assert len(expected) == 22
assert inventory(BASE / "source") == inventory(BASE / "frozen-source22") == expected
snapshot = BASE / "runtime-source22"
assert not snapshot.exists()
shutil.copytree(BASE / "frozen-source22", snapshot)
assert inventory(snapshot) == expected
assert not list(snapshot.rglob("conftest.py"))
assert not any(p.name.startswith(".env") or p.name.startswith("settings") or ".git" in p.parts
               or ".claude" in p.parts for p in snapshot.rglob("*") if p.is_file())
prior_ini = BASE.parent / "authenticated-reader-v1/pytest.ini"
assert prior_ini.read_bytes() == b"[pytest]\naddopts = --strict-markers\n"
shutil.copyfile(prior_ini, BASE / "runtime-pytest.ini")
modules = ["tests/safebox/vault/test_held_index_auth.py", "tests/safebox/vault/test_file_vault_read.py"]
forecasts = {}
for relative in modules:
    tree = ast.parse((snapshot / relative).read_bytes(), filename=relative)
    families = {}
    for function in tree.body:
        if isinstance(function, ast.FunctionDef) and function.name.startswith("test_"):
            count = 1
            for decorator in function.decorator_list:
                if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
                    assert isinstance(decorator.args[1], (ast.Tuple, ast.List))
                    count *= len(decorator.args[1].elts)
            families[function.name] = count
    forecasts[relative] = {"families": families, "case_forecast_not_collection": sum(families.values()),
        "family_forecast_not_collection": len(families), "module_sha256": sha(snapshot / relative)}
assert [f["case_forecast_not_collection"] for f in forecasts.values()] == [28, 70]
assert [f["family_forecast_not_collection"] for f in forecasts.values()] == [13, 26]
host = BASE / "runtime_host_guarded_linux_01a16039_v1.py"
inner = BASE / "runtime_inner_linux_01a16039_v1.py"
for path in (host, inner):
    ast.parse(path.read_bytes(), filename=path.name)
plan = {
    "status": "PREPARED_NOT_EXECUTED_ROOT_HARNESS_REVIEW_AND_NEW_RELEASE_REQUIRED",
    "same_task": "SAME SI3 / 01a16039; cache-only standalone private22, no actual source/HF/SAME2 baseline assertions",
    "source_static_packet": packet,
    "root_source_static_review": root_review,
    "independent_source_static_review": peer,
    "host_path": host.name, "host_sha256": sha(host),
    "inner_path": inner.name, "inner_sha256": sha(inner),
    "source22_pins_path": "source22-pins.json", "source22_pins_sha256": sha(BASE / "source22-pins.json"),
    "runtime_source": "runtime-source22", "runtime_source_count": 22,
    "source_frozen_runtime22_rawexact": True,
    "pytest_ini_path": "runtime-pytest.ini", "pytest_ini_sha256": sha(BASE / "runtime-pytest.ini"),
    "pytest_ini_original_source": prior_ini.relative_to(BASE.parent).as_posix(),
    "conftest": "No stub. Original isolated reader strict INI/confcutdir reused; accepted minimal22 contains no conftest, actual project runtime is never imported.",
    "module_selectors": modules,
    "module_forecasts_from_AST_only": forecasts,
    "case_forecast_not_executed": 98, "family_forecast_not_collected": 39,
    "new_cases_forecast": 28, "affected_original_reader_cases_forecast": 70,
    "why_original_reader70_repeated": "Declared extraction changes _perform control flow; affected original full module is necessary. Original kernel53 source/functions/test bytes remain exact and are not selected/imported.",
    "leg_order": ["amd64-A", "amd64-B", "arm64-A", "arm64-B"],
    "images": {"amd64": "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba",
        "arm64": "sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e"},
    "execution_when_released": "Four fresh containers sequentially, MAXONE cache functional total under root scheduling. Duration ARM continuation owns the slot first. No automatic startup or root approval inferred by preparation.",
    "security": {"network": "none", "root_readonly": True, "uid_gid": "1000:1000",
        "HOME": "image default /home/tester", "cap_drop": "ALL", "no_new_privileges": True,
        "memory": "512m", "tmpfs_tmp": "rw,exec,mode=1777,size=268435456",
        "tmpfs_vault_test": "rw,noexec,mode=0700,uid=1000,gid=1000,size=16777216",
        "bind_mounts": ["private source22 RO -> /prototype", "own control RO -> /control"],
        "actual_repo_account_env_or_Claude_config_mounts": False},
    "test_mechanics": {"flags": ["-I", "-B", "--rootdir=/tmp/source", "--import-mode=importlib",
        "-vv", "--tb=short", "-p no:cacheprovider", "--strict-markers from original INI"],
        "A": {"LC_ALL": "C", "PYTHONUTF8": "0", "utf8_mode": 0},
        "B": {"LC_ALL": "C.UTF-8", "PYTHONUTF8": "1", "utf8_mode": 1, "TZ": "UTC"},
        "hypothesis": "same original reader nominal max_examples500/derandomize/databaseNone/deadlineNone; no property example count claim",
        "proofs": ["all source22 RO/private before+after", "vv successful unique IDs",
            "collection IDs and every setup/call/teardown hook", "raw JUnit bytes+SHA and IDs",
            "per-module observed counts/no skips/errors/deselections", "no kernel53 or trader/trader_domain import"],
        "expected_success_hook_reports_forecast": 294,
        "timeout_seconds_per_container": 300,
        "on_any_RED_drift_or_infrastructure_issue": "Preserve raw/epoch; stop remaining legs; no retry, timeout increase, source edit, selector reduction or baseline donation without root review."},
    "root_release_required": {"path": "runtime-root-release-four-v1.json",
        "status": "ROOT_RELEASE_HELD_AUTH_READER98_RUNTIME_FOUR_LEGS",
        "exact_hash_fields": ["host_runner_sha256", "inner_runner_sha256", "runtime_plan_sha256",
            "runtime_source22_pins_sha256", "source_static_packet_sha256", "root_source_static_review_sha256",
            "independent_source_static_review_sha256", "root_harness_review_sha256"],
        "functional_slot_released": True,
        "harness_review_path": "runtime-harness-completed-root-review-v1.json",
        "command_requires": "--execute --root-release <exact own release file>"},
    "functional_runs_or_collection_during_preparation": 0,
    "candidate_or_actual_source_changes": False,
    "limits": ["Private held/auth facts only, no owner/flock/writer/nonce/duration/antirollback/currentness authority",
        "No causal tests in this release; a separate root decision would be needed",
        "No actual SI3, mail, fullowner, policy or runtime acceptance"]
}
write_json(PLAN, plan)
evidence = {"runtime_plan": {"path": PLAN.name, "sha256": sha(PLAN)},
    "host": {"path": host.name, "sha256": sha(host)}, "inner": {"path": inner.name, "sha256": sha(inner)},
    "ini": {"path": "runtime-pytest.ini", "sha256": sha(BASE / "runtime-pytest.ini")},
    "source22_manifest": {"path": "source22-pins.json", "sha256": sha(BASE / "source22-pins.json")},
    "runtime_source22_pins": expected,
    "preparer": {"path": Path(__file__).name, "sha256": sha(Path(__file__))},
    "syntax_AST_only": True, "runtime_executed": False}
write_json(BASE / "runtime-preparation-pins-linux-01a16039-v1.json", evidence)
print(json.dumps({"status": plan["status"], "plan_sha256": sha(PLAN),
    "host_sha256": sha(host), "inner_sha256": sha(inner), "source22_pins_sha256": sha(BASE / "source22-pins.json"),
    "forecast_only": 98, "families_forecast_only": 39, "snapshot_files": len(expected)}))
