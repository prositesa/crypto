"""No Git, project import, Docker or SSH execution; public JSON and fake processes only."""
from pathlib import Path
from copy import deepcopy
import hashlib
import importlib.util
import json
import tempfile
from unittest.mock import patch

P = Path(__file__).parent
raw = (P / "DISPATCHER.py").read_bytes()
spec = importlib.util.spec_from_file_location("formal206_inert_subject", P / "DISPATCHER.py")
assert spec is not None and spec.loader is not None
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
controls = []

def passed(name):
    controls.append({"name": name, "pass": True})

def refuses(name, callback):
    try:
        callback()
    except (RuntimeError, KeyError, ValueError):
        passed(name)
    else:
        raise AssertionError("control did not refuse: " + name)

for record, name in (
    (b"100644 blob 007735c8c2f6a76bc7e5788597dbf8b32228b47f\tpublic/alias.toml\0", "protected_oid"),
    (b"100644 blob " + b"1" * 40 + b"\tdeploy/router/bootstrap.toml\0", "protected_name"),
    (b"100644 blob " + b"1" * 40 + b"\tpublic/CON.py\0", "reserved_name"),
):
    refuses(name, lambda record=record: module.metadata(record))

old = P.parents[1] / "router-target-selector-three-small-probe-plan-v1/actual-v1/batch/test2/original-artifacts/run-0001"
summary = json.loads((old / "summary.json").read_text(encoding="utf-8"))
inner = json.loads((old / "router-result.json").read_text(encoding="utf-8"))
receipt = {"scope": None}
kwargs = {"target": module.TARGETS["armA"], "leg": "A", "scope": summary["job"]["args"],
          "count": 2487, "label": summary["label"]}
module.join_native(summary, inner, receipt, **kwargs)
passed("actual_prior_native_shape_join_only_not_new_runtime_credit")

for name, change in (
    ("wrong_login", lambda s, i: s["target"].update(host="root@172.31.0.2")),
    ("wrong_hostname", lambda s, i: s["target"].update(hostname="trader-vps")),
    ("wrong_lock", lambda s, i: s["target"].update(lock="another-lock")),
    ("cleanup_missing", lambda s, i: s["router"].update(removed=False)),
    ("different_inner_run", lambda s, i: i["router"].update(run="other")),
    ("different_inner_steps", lambda s, i: i["steps"]["snapshot"].update(files=1)),
    ("omitted_pack_file", lambda s, i: s["pack"].update(files=2486)),
    ("skipped_pack_file", lambda s, i: s["pack"].update(skipped=1)),
    ("wrong_native_leg", lambda s, i: s["job"].update(leg="B")),
    ("deselected_case", lambda s, i: (i["steps"]["pytest-A"]["report"].update(deselected=1), s.update(steps=i["steps"]))),
    ("unreported_failure", lambda s, i: (i["steps"]["pytest-A"]["report"].update(failures=[{"id": "public"}]), s.update(steps=i["steps"]))),
):
    s, i = deepcopy(summary), deepcopy(inner)
    change(s, i)
    refuses(name, lambda s=s, i=i: module.join_native(s, i, receipt, **kwargs))

class FakeProcess:
    pid = 424242
    def __init__(self, argv, **kwargs):
        assert "--diagnostic" not in argv and not any(value.startswith("--delta-base") for value in argv)
    def wait(self):
        return 7

control_root = P / "controls"
control_root.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(dir=control_root) as name:
    base = Path(name)
    with (patch.object(module.subprocess, "Popen", FakeProcess), patch.object(module, "check_refs"),
          patch.object(module, "archive_artifacts", side_effect=OSError("inert archive refusal"))):
        result = module.run_job("armA", base / "work", "FORMAL206-armA-public", ["tests/public.py"],
                                {"head": "1" * 40, "tree": "2" * 40, "count": 1}, {}, base / "job", {})
    assert result["exit"] == 7 and result["primary_error"]["message"] == "original command failed"
    assert len(result["finalization_errors"]) == 2 and result["qualified"] is False
    passed("primary_exit_survives_archive_and_receipt_errors")

with tempfile.TemporaryDirectory(dir=control_root) as name:
    base = Path(name)
    with patch.object(module, "P", base), patch.object(module, "qualify", side_effect=RuntimeError("inert source refusal")):
        refuses("prepare_failure_refused", lambda: module.execute({}))
    result = json.loads((base / "actual/RESULT.json").read_text(encoding="utf-8"))
    assert result["primary_error"]["message"] == "inert source refusal" and result["status"] == "INCOMPLETE_OR_UNQUALIFIED"
    passed("prepare_failure_keeps_terminal_result")

with tempfile.TemporaryDirectory(dir=control_root) as name:
    base = Path(name)
    cut = {"head": "1" * 40, "tree": "2" * 40, "count": 1}
    visits = []
    def remote(target, *args):
        visits.append(target[0])
        raise RuntimeError("inert target read refusal")
    with (patch.object(module, "P", base), patch.object(module, "R", base),
          patch.object(module, "qualify", return_value=(cut, ["tests/public.py"], {})),
          patch.object(module, "git", return_value=b"100644 blob " + b"3" * 40 + b"\tpublic.py\0"), patch.object(module, "check_refs"),
          patch.object(module.subprocess, "run"), patch.object(module, "capture", side_effect=RuntimeError("inert initial capture refusal")),
          patch.object(module, "remote_metrics", side_effect=remote)):
        refuses("initial_capture_failure_refused", lambda: module.execute({"origin_main": "4" * 40, "default_merge_base": "4" * 40}))
    result = json.loads((base / "actual/RESULT.json").read_text(encoding="utf-8"))
    assert result["primary_error"]["message"] == "inert initial capture refusal"
    assert visits == ["test2", "test3"] and len(result["finalization_errors"]) == 3
    passed("all_targets_finalized_after_partial_preparation_failure")

with tempfile.TemporaryDirectory(dir=control_root) as name:
    base = Path(name)
    waits = []
    class SaveFailureProcess(FakeProcess):
        def wait(self):
            waits.append(True)
            return 7
    original_save = module.save
    def selective_save(path, value):
        if path.name == "PROCESS.json":
            raise OSError("inert PROCESS save refusal")
        original_save(path, value)
    with (patch.object(module.subprocess, "Popen", SaveFailureProcess), patch.object(module, "check_refs"),
          patch.object(module, "save", side_effect=selective_save)):
        result = module.run_job("armA", base / "work", "FORMAL206-armA-public", ["tests/public.py"],
                                {"head": "1" * 40, "tree": "2" * 40, "count": 1}, {}, base / "job", {})
    assert waits == [True] and result["exit"] == 7
    assert result["primary_error"]["message"] == "inert PROCESS save refusal"
    passed("started_child_drained_when_process_record_write_fails")

with patch.object(module, "git", return_value=b"wrong\n"):
    refuses("origin_ref_drift", lambda: module.check_refs({"head": "1" * 40}, {"origin_main": "2" * 40}))
with patch.object(Path, "read_bytes", side_effect=AssertionError("must not read traversal")):
    refuses("evidence_traversal_before_read", lambda: module.pinned_json({"path": str(module.B / ".." / "unsafe.json"), "sha256": "0" * 64}))

clean_report = {"exit_status": 0, "outcomes": {"passed": 2}, "failures": [], "deselected": 0, "skips": {}, "skip_ids": {}}
module.check_x86_report(clean_report)
passed("x86_zero_skip_pass")
approved = deepcopy(clean_report)
approved["outcomes"]["skipped"] = 1
approved["skips"] = {module.HOST_SKIP_REASON: 1}
approved["skip_ids"] = {module.HOST_SKIP_REASON: [module.HOST_SKIP_ID]}
module.check_x86_report(approved)
passed("x86_exact_approved_skip")
for name, change in (
    ("x86_unapproved_skip_id", lambda value: value["skip_ids"].update({module.HOST_SKIP_REASON: ["tests/other.py::test_other"]})),
    ("x86_skip_without_id", lambda value: value.update(skip_ids={})),
    ("x86_duplicate_skip_id", lambda value: value["skip_ids"].update({module.HOST_SKIP_REASON: [module.HOST_SKIP_ID, module.HOST_SKIP_ID]})),
    ("x86_deselected", lambda value: value.update(deselected=1)),
    ("x86_xfailed", lambda value: value["outcomes"].update(xfailed=1)),
):
    value = deepcopy(approved)
    change(value)
    refuses(name, lambda value=value: module.check_x86_report(value))

refuses("raw_pg_success_from_other_source", lambda: module.validate_pg({"exit": 0, "source": {"head": "other"}}, {}, {"head": "current"}))

assert (P / "DISPATCHER.py").read_bytes() == raw
result = {"status": "PASS_INERT_PUBLIC_HELPER_CONTROLS_ONLY", "driver_sha256": hashlib.sha256(raw).hexdigest(),
          "controls": controls, "no_git_project_import_docker_or_ssh": True}
(P / "INERT_CONTROLS.json").write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"controls": len(controls), "status": result["status"]}))
