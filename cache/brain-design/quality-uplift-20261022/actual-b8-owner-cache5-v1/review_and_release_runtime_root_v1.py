"""Source-only harness review, fresh actual guard and bounded private runtime release."""
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
pins = {
    "runtime-harness-preparation-v1.json": "80d85031f6d971e4eab8619172a292e7c3229955e9244926f9f611a28da4e526",
    "run_b8_owner_host_linux_01a16039_v1.py": "9f1337ca161d748dcc101e4c6de4863ea421ceeb75c7a25e3aab7741507aed8a",
    "run_b8_owner_inner_linux_01a16039_v1.py": "99526d9b003c29fa89dd837f9336e07e3c4ff219ae39d53dee2d62383fa75f27",
    "runtime-plan-v1.json": "cd38534b4886025a570806b0fc4ef25f3a3091822a4cb436458138b56f60d4a2",
    "runtime-input-pins-v1.json": "a17ffcfb23ed319af195a1d9f62c8e3622e552b5d5a977df4c580dce6337cade",
    "source-static-preparation-packet-linux-01a16039-v1.json": "4a7cdd8e08b859bfda4a69b0accb3ee1945fd475de31d4b15beaf1c4f098800f",
    "source-static-completed-root-review-v1.json": "0f7758dd62765c612493bb1ad48b5133abc0a2ed4d829b8f2f2d773ec520bc3f",
    "source-static-independent-peer-r11-v1.json": "f217f87040d2f425def29233f431246c3808eacbcffd81cb9f2cb2837d90da3a",
}
for name, digest in pins.items():
    assert sha(HERE / name) == digest, name
for name in ("run_b8_owner_host_linux_01a16039_v1.py", "run_b8_owner_inner_linux_01a16039_v1.py"):
    ast.parse((HERE / name).read_bytes())
packet = load(HERE / "source-static-preparation-packet-linux-01a16039-v1.json")
source29 = packet["source_pins"]
runtime30 = load(HERE / "runtime-input-pins-v1.json")
assert len(source29) == 29 and len(runtime30) == 30
assert runtime30 == source29 | {"tests/conftest.py": sha(ROOT / "tests/conftest.py")}
for folder, expected in (("source", source29), ("frozen-source-v1", source29), ("runtime-source-v1", runtime30)):
    directory = HERE / folder
    assert {p.relative_to(directory).as_posix(): sha(p) for p in directory.rglob("*") if p.is_file()} == expected
plan = load(HERE / "runtime-plan-v1.json")
assert plan["selectors"] == ["tests/unit/brain/test_prompt_binding.py", "tests/unit/brain/test_output_check_owner.py"]
assert plan["AST_forecast_cases_not_precollected"] == 65
assert sum(plan["expected_family_case_counts_from_AST"].values()) == 65
assert plan["expected_module_case_counts_from_AST"] == {plan["selectors"][0]: 21, plan["selectors"][1]: 44}
assert [(row["architecture"], row["leg"], row["hard_timeout_seconds"]) for row in plan["legs"]] == [
    ("amd64", "A", 300), ("amd64", "B", 300), ("arm64", "A", 300), ("arm64", "B", 300)]
assert plan["images"] == {"amd64": "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba",
                          "arm64": "sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e"}


def write(name, data):
    path = HERE / name
    assert not path.exists(), name
    path.write_bytes((json.dumps(data, indent=2) + "\n").encode())
    return path


review = write("runtime-harness-completed-root-review-v1.json", {
    "status": "ROOT_PRIVATE_B8_HARNESS_SOURCE_REVIEW_CLOSED",
    "pins": pins, "original29_plus_full_conftest1_runtime30_raw_exact": True,
    "reviewed": ["Explicit onlyNEW2 modules; actual source/static pair closed, no precollection or functional credit.",
                 "Fresh immutable locked3.14.8 images, four sequential MAXONE legs/hard300s; networknone/rootRO/UID1000/capsnone/noNewPrivs/privateRO30+control/tmpfs512MiB.",
                 "Original complete conftest/config and gate500/noDB/derandomized; explicit source root and cutdir, no stub or module donor.",
                 "Unique collection/family/module counts, ordered vv/setup-call-teardown hook/XML equality; every selected phase passes, zero skips/errors/deselects.",
                 "Owned timeout kill30s and exact-name absence query30s bounded; all raw/metadata failures retain RED and stop remaining legs; no retries.",
                 "Fresh actual981 filtered+SAME2 guard rechecked each leg; raw private30/source29/frozen29 exact before/after.",
                 "Expected actualCFE-S01 SCOPE-EMPTY2 stays NONCLEAR, no package opening, durable journal/peer/model/Clock/UTC/READY/financial authority."],
    "product_imports_collection_or_runtime_in_review": 0})

git = lambda *args: subprocess.check_output(["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args],
    cwd=ROOT, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}, timeout=30)
head = git("rev-parse", "HEAD").decode().strip()
assert head == git("rev-parse", "origin/main").decode().strip() == "84efdf16ac878e6fa3f432f1a9cece830b5005e2"
assert git("branch", "--show-current").decode().strip() == "main" and not git("status", "--porcelain")
actual = set(git("ls-files", "--cached", "--others", "--exclude-standard", "-z").decode().split("\0")) - {""}
assert len(actual) == 982 and ".claude/settings.json" in actual
actual.remove(".claude/settings.json")
assert len(actual) == 981 and all(".claude" not in Path(name).parts and not Path(name).name.lower().startswith(".env") for name in actual)
memory = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory")
guard = write("actual-guard-root-v1.json", {"schema": "b8-owner.actual-guard.v1", "workspace": str(ROOT),
    "branch": "main", "head": head, "origin_main": head, "git_status_porcelain": "", "actual_filtered_file_count": 981,
    "actual_source_pins": {name: sha(ROOT / name) for name in sorted(actual)},
    "excluded_tracked_Claude_config_git_metadata": git("ls-files", "-s", "--", ".claude/settings.json").decode(),
    "shared_memory_pins": {p.as_posix(): sha(p) for p in (memory / "MEMORY.md", memory / "project_ai-trader-desktop.md")},
    "post_checkpoint_normal_sync": "Own retry37109 EXIT0/mainorigin84ef/stateup0down0conflict0/skipped6541; router unreachable does not block Git sync. Previous6397 LockBusy preserved; background holder not stopped/broken.",
    "router_reads_or_writes_in_guard": False})
release = write("runtime-root-release-v1.json", {"status": "ROOT_RELEASE_B8_OWNER_NEW_MODULES_FOUR_FRESH",
    "host_sha256": pins["run_b8_owner_host_linux_01a16039_v1.py"],
    "inner_sha256": pins["run_b8_owner_inner_linux_01a16039_v1.py"], "plan_sha256": pins["runtime-plan-v1.json"],
    "runtime_input_pins_sha256": pins["runtime-input-pins-v1.json"],
    "source_static_packet_sha256": pins["source-static-preparation-packet-linux-01a16039-v1.json"],
    "root_source_static_review_path": str(HERE / "source-static-completed-root-review-v1.json"),
    "root_source_static_review_sha256": pins["source-static-completed-root-review-v1.json"],
    "independent_source_static_review_path": str(HERE / "source-static-independent-peer-r11-v1.json"),
    "independent_source_static_review_sha256": pins["source-static-independent-peer-r11-v1.json"],
    "actual_guard_path": str(guard), "actual_guard_sha256": sha(guard),
    "harness_root_review_path": str(review), "harness_root_review_sha256": sha(review),
    "scope": "Only new2 modules on private30,65 forecast until actual collection. Four fresh sequential legs MAXONE/300 each; stop RED; no old52/139/87 suites, actual source/package/phase changes, router/accounts/models/network/financial authority.",
    "after": "Root+different execution peer completed-artifact audits before actual/HF/SAME2 edits/manualsync; preserve RED without automatic retry."})
print(json.dumps({"harness_review_sha256": sha(review), "guard_sha256": sha(guard),
                  "release_sha256": sha(release), "runtime_granted": True, "actual_source_modified": False}))
