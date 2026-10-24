"""Evidence runner for the two explicitly owned architecture/scope test files."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(r"C:/Users/NSDAA/CRYPTO")
WORKTREE = ROOT / ".claude/worktrees/codex-phase4-integration"
EVIDENCE = Path(__file__).resolve().parent
OWNED = ["tests/architecture/test_venue_static.py", "tests/unit/ctl/test_market_scope.py"]
VENUE_NODES = [
    "test_a_violating_snippet_is_flagged_by_its_rule",
    "test_a_clean_snippet_is_not_flagged",
    "test_every_binary_branch_over_the_segments_is_listed_and_guarded",
    "test_every_listed_branch_still_exists_so_that_no_row_can_hide_a_new_one",
    "test_the_typed_margin_model_registry_is_exact_and_has_one_native_branch",
    "test_only_the_validated_margin_model_discriminator_is_clean",
    "test_a_copied_typed_margin_model_branch_is_still_unlisted",
    "test_the_typed_model_registration_does_not_cover_broken_lineage",
    "test_the_typed_model_lineage_must_precede_the_branch",
    "test_a_real_segment_branch_in_the_typed_model_function_is_not_exempt",
    "test_duplicate_typed_model_discriminators_are_not_exempt",
    "test_a_real_segment_comparison_on_the_registered_line_is_not_exempt",
    "test_the_typed_model_identity_cannot_be_shadowed",
]
MARKET_NODES = [
    "test_the_two_stream_hosts_are_written_once_each_and_in_one_file",
    "test_no_other_module_of_src_holds_a_stream_host_or_a_rest_host_of_the_market_group",
    "test_a_copy_of_the_bybit_stream_origin_outside_its_exact_grant_is_refused",
    "test_another_stream_origin_in_bybit_settings_is_not_covered",
    "test_a_copy_of_the_okx_stream_origin_outside_its_exact_grant_is_refused",
    "test_another_stream_origin_in_okx_settings_is_not_covered",
]
SELECTORS = [OWNED[0] + "::" + name for name in VENUE_NODES] + [
    OWNED[1] + "::" + name for name in MARKET_NODES
]


def save(name, value):
    (EVIDENCE / name).write_text(json.dumps(value, indent=2) + "\n", encoding="utf8")


def pins():
    return {name: hashlib.sha256((WORKTREE / name).read_bytes()).hexdigest() for name in OWNED}


if sys.argv[1] == "_pytest":
    run_name = sys.argv[2]
    names = VENUE_NODES[-2:] if run_name == "precision-red" else VENUE_NODES[4:] if run_name.startswith("typed") else VENUE_NODES
    selected = [OWNED[0] + "::" + name for name in names]
    os.chdir(WORKTREE)
    sys.path[:0] = [str(WORKTREE / "src"), str(WORKTREE)]
    import pytest

    class EvidencePlugin:
        def pytest_collection_finish(self, session):
            save(run_name + "-collected-nodeids.json", [item.nodeid for item in session.items])

        def pytest_sessionfinish(self, session, exitstatus):
            origins = {}
            for name, module in sorted(sys.modules.items()):
                if name.startswith(("trader.", "trader_domain", "tests.")):
                    filename = getattr(module, "__file__", None)
                    if filename:
                        path = Path(filename).resolve()
                        origins[name] = {
                            "path": str(path),
                            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                        }
            wrong = [row for row in origins.values() if not Path(row["path"]).is_relative_to(WORKTREE)]
            save(run_name + "-module-origins.json", {"modules": origins, "wrong_origins": wrong, "pytest_exitstatus": int(exitstatus)})
            assert not wrong, wrong

    sys.exit(pytest.main([
        "-q", "--tb=long", "-o", f"cache_dir={EVIDENCE / 'pytest-cache'}",
        f"--basetemp={EVIDENCE / 'pytest-temp'}",
        f"--junitxml={EVIDENCE / (run_name + '.xml')}", *selected,
    ], plugins=[EvidencePlugin()]))

mode = sys.argv[1]
before = pins()
env = os.environ.copy()
env["PYTHONPATH"] = os.pathsep.join([str(WORKTREE / "src"), str(WORKTREE)])
env["PYTHONDONTWRITEBYTECODE"] = "1"
commands = (
    [(mode, [sys.executable, str(Path(__file__).resolve()), "_pytest", mode])]
    if mode in {"venue", "precision-red", "typed", "typed-final"} else [
        ("ruff", [sys.executable, "-m", "ruff", "check", "--cache-dir", str(EVIDENCE / "ruff"), *OWNED]),
        ("format", [sys.executable, "-m", "ruff", "format", "--check", *OWNED]),
        ("mypy", [sys.executable, "-m", "mypy", "--cache-dir", str(EVIDENCE / "mypy"), *OWNED]),
    ]
)
results = []
for name, command in commands:
    started = time.perf_counter()
    with (EVIDENCE / (name + ".log")).open("w", encoding="utf8") as output:
        result = subprocess.run(command, cwd=WORKTREE, env=env, stdout=output, stderr=subprocess.STDOUT)
    results.append({"name": name, "command": command, "exit_code": result.returncode, "elapsed_seconds": time.perf_counter() - started})
after = pins()
save(mode + "-result.json", {"python": sys.executable, "worktree": str(WORKTREE), "before_pins": before, "after_pins": after, "pins_unchanged": before == after, "results": results, "selection": SELECTORS if mode in {"venue", "precision-red", "typed", "typed-final"} else OWNED})
print(json.dumps({"mode": mode, "pins_unchanged": before == after, "results": results}))
sys.exit(0 if before == after and all(row["exit_code"] == 0 for row in results) else 1)
