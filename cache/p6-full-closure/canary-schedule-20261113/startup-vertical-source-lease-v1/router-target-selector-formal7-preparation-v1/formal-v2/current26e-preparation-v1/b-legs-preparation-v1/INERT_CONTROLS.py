"""Fake orchestration only, never Git/SSH/Docker/pytest or a real source capture."""
from pathlib import Path
from unittest.mock import patch
import ast
import hashlib
import importlib.util
import json
import os
import tempfile
import threading

D = Path(__file__).parent
P = D.parent.parent
raw = (D / "RUN_B_LEGS.py").read_bytes()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("b_legs_inert", D / "RUN_B_LEGS.py")
seq = load("fixed_sequence_inert", P / "RUN_SEQUENTIAL_LEGS.py")
# Reuse only the three public fake classes, not the previous test module body.
prior = ast.parse((P / "sequential-legs-preparation-v1/INERT_CONTROLS.py").read_bytes())
classes = [node for node in prior.body if isinstance(node, ast.ClassDef) and node.name in ("Fake", "FakeSampler", "InlineThread")]
namespace = {"Path": Path, "hashlib": hashlib, "json": json, "threading": threading, "s": s}
exec(compile(ast.fix_missing_locations(ast.Module(body=classes, type_ignores=[])), "<public fake definitions>", "exec"), namespace)
Fake, FakeSampler, InlineThread = (namespace[name] for name in ("Fake", "FakeSampler", "InlineThread"))
namespace["FakeSampler"] = FakeSampler
checks = []


def passed(name): checks.append({"control": name, "pass": True})


def release():
    return {"driver_sha256": s.DISPATCHER_SHA256, "b_driver_sha256": hashlib.sha256(raw).hexdigest(),
            "b_driver_review": {"value": {"status": "CLOSED_C0", "b_driver_sha256": hashlib.sha256(raw).hexdigest(),
                                           "source": dict(s.SOURCE), "jobs": list(s.JOBS)}},
            "a_reuse_admission": {"value": {"status": "QUALIFIED_OLD_A_FOR_CURRENT_CUT", "source": dict(s.SOURCE), "old_source": dict(s.OLD_SOURCE)}},
            "queue_release": {"value": {"b_jobs": list(s.JOBS), "b_native_targets": ["test3"],
                                         "native_max_parallel": 1, "x86_max_parallel": 1, "platform_chains_may_overlap": True}},
            "b_run_id": "public", "origin_main": "26e25763635393fbf231bfbbd94b194acb3bc5be",
            "default_merge_base": "26e25763635393fbf231bfbbd94b194acb3bc5be"}


def run_case(root, fake, item=None, inline=False):
    FakeSampler.active_targets.clear()
    def materialize(argv, check):
        assert argv[0] == "git" and fake.log[-1] == ("metadata-screen",)
        Path(argv[-2]).mkdir(parents=True)
    with patch.object(s, "D", root), patch.object(s, "load_fixed", return_value=(fake, seq, {})), \
         patch.object(seq, "OwnedSampler", FakeSampler), patch.object(s.subprocess, "run", side_effect=materialize):
        use_thread = patch.object(s.threading, "Thread", InlineThread) if inline else patch.object(s, "JOBS", tuple(s.JOBS))
        with use_thread:
            try: result = s.execute(release() if item is None else item)
            except RuntimeError: result = fake.saved["RESULT.json"]
    return result


scratch = "\\\\?\\" + str(D.resolve()) if os.name == "nt" else str(D.resolve())
with tempfile.TemporaryDirectory(dir=scratch) as temp:
    root = Path(temp); assert root.parent == Path(scratch)
    case = root / "success"; case.mkdir(); fake = Fake(case)
    barrier = threading.Barrier(2)
    fake.hook = lambda key: barrier.wait(timeout=3) is not None
    result = run_case(case, fake)
    assert result["status"] == "QUALIFIED_CURRENT_B_LEGS_GREEN"
    assert set(fake.started) == {"x86B", "armB"} and len(fake.started) == 2
    assert fake.max_active == {"x86": 1, "native": 1, "total": 2}
    assert all(job is fake.returned[job["key"]] for job in result["jobs"])
    assert result["whole_component_acceptance"] is False and result["whole_phase_acceptance"] is False
    passed("only_two_B_jobs_overlap_max_one_per_platform")
    passed("old_A_not_rerun_and_component_join_not_claimed")
    assert len([x for x in fake.log if x[0] == "capture"]) == 4
    passed("two_fresh_copies_metadata_first_and_raw_before_after")
    assert {x[1] for x in fake.log if x[0] == "metrics"} == {"test3"}
    assert all("41a7dcedf" in job["original_marker"][1] for job in result["jobs"])
    passed("only_test3_measured_with_current_frozen_labels")

    case = root / "missing_A"; case.mkdir(); fake = Fake(case); item = release()
    item["a_reuse_admission"]["value"]["status"] = "PENDING"
    result = run_case(case, fake, item, inline=True)
    assert result["primary_error"] and not fake.started and not fake.log
    passed("unqualified_A_reuse_blocks_before_materialization")

    case = root / "bad_target"; case.mkdir(); fake = Fake(case); item = release()
    item["queue_release"]["value"]["b_native_targets"] = ["test2"]
    result = run_case(case, fake, item, inline=True)
    assert result["primary_error"] and not fake.started
    passed("test2_or_other_native_target_release_refused")

    case = root / "no_review"; case.mkdir(); fake = Fake(case); item = release()
    item["b_driver_review"]["value"]["status"] = "PENDING"
    result = run_case(case, fake, item, inline=True)
    assert result["primary_error"] and not fake.started
    passed("new_B_controller_source_C0_required")

    case = root / "earlyfailure"; case.mkdir(); fake = Fake(case)
    fake.hook = lambda key: False
    fake.after_fail = True
    result = run_case(case, fake, inline=True)
    assert fake.started == ["x86B"] and not [x for x in fake.log if x[0] == "metrics"]
    assert result["native"]["armB"]["status"] == "UNRUN"
    assert result["primary_error"] and result["finalization_errors"]
    passed("failure_before_native_start_keeps_test3_unrun_without_ssh")
    passed("primary_failure_and_all_after_source_errors_preserved")

    case = root / "nativefailure"; case.mkdir(); fake = Fake(case)
    post = threading.Event()
    def job(key):
        if key == "x86B": assert post.wait(3); return True
        return False
    fake.hook = job
    original_metrics = fake.remote_metrics
    def metrics(target, output, tools):
        if "after" in output.parts: post.set()
        return original_metrics(target, output, tools)
    fake.remote_metrics = metrics
    result = run_case(case, fake)
    assert set(fake.started) == {"x86B", "armB"} and result["native"]["armB"]["post_qualified"]
    assert result["owned_chains_drained"] and result["primary_error"]
    passed("already_running_other_B_finishes_after_failure_and_sampler_drains_before_post")

    case = root / "receipt"; case.mkdir(); fake = Fake(case)
    receipt = fake.R / ".cache/integration/receipts/FORMAL206-x86B-41a7dcedf.json"
    receipt.parent.mkdir(parents=True); receipt.write_bytes(b"retained")
    result = run_case(case, fake, inline=True)
    assert result["primary_error"] and not fake.started and receipt.read_bytes() == b"retained"
    passed("prior_current_label_receipt_preserved_not_overwritten")

assert (D / "RUN_B_LEGS.py").read_bytes() == raw
result = {"status": "PASS_PUBLIC_INERT_ORCHESTRATION_ONLY", "source_sha256": hashlib.sha256(raw).hexdigest(),
          "checks": checks, "count": len(checks), "actual_git": False, "ssh": False,
          "docker": False, "pytest": False, "actual_capture": False}
(D / "INERT_RESULT.json").write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"source_sha256": result["source_sha256"], "count": len(checks)}))
