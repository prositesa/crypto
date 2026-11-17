"""Public scratch only; exercises copy/failure guards with original pure report checks."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import hashlib
import importlib.util
import json
import os
import stat
import tempfile

OWN = Path(__file__).parent
SCRIPT = OWN / "REPAIR_ARCHIVES.py"
raw = SCRIPT.read_bytes()
spec = importlib.util.spec_from_file_location("public_archive_repair", SCRIPT)
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
oldspec = importlib.util.spec_from_file_location("original_pure_archive_checks", m.P / "DISPATCHER.py")
d = importlib.util.module_from_spec(oldspec); oldspec.loader.exec_module(d)
assert hashlib.sha256((m.P / "DISPATCHER.py").read_bytes()).hexdigest() == m.DISPATCHER_SHA
checks = []


def passed(name): checks.append({"control": name, "pass": True})


def write(path, data):
    os.makedirs(m.native(path.parent), exist_ok=True)
    with open(m.native(path), "wb") as stream: stream.write(data)


def put(path, value): write(path, (json.dumps(value) + "\n").encode("utf-8"))


def refuse(name, callback):
    try: callback()
    except (RuntimeError, FileExistsError): passed(name)
    else: raise AssertionError("did not refuse " + name)


scratch = "\\\\?\\" + str(OWN.resolve()) if os.name == "nt" else str(OWN.resolve())
with tempfile.TemporaryDirectory(dir=scratch) as temp:
    r = Path(str(temp).removeprefix("\\\\?\\"))
    assert Path(m.native(r)).parent == Path(scratch)
    root = r / "router-target-selector-b-archive-repair-v1"
    os.mkdir(m.native(root))
    p, old = r / "p", r / "p/o"
    helper = root / "helper.py"; write(helper, raw)
    with patch.object(m, "R", r), patch.object(m, "B", r), patch.object(m, "ROOT", root), \
         patch.object(m, "P", p), patch.object(m, "OLD", old), patch.object(m, "__file__", str(helper)), \
         patch.object(m, "load_dispatcher", return_value=d):
        review = root / "review.json"
        put(review, {"status": "CLOSED_C0", "helper_sha256": hashlib.sha256(raw).hexdigest(), "source": m.SOURCE, "jobs": list(m.JOBS)})
        review_sha = hashlib.sha256(m.read(review, root)).hexdigest()
        put(old / "RELEASE.json", {"origin_main": m.BASE, "default_merge_base": m.BASE, "actual_affected_paths": m.SCOPE})
        controller = {"source": m.SOURCE, "owned_chains_drained": True, "source_after_equal": dict.fromkeys(m.JOBS, True),
                      "finalization_errors": [], "primary_error": {"type": "RuntimeError", "message": "x86B original job unqualified"},
                      "chain_errors": [{"key": "x86B", "error": {"type": "RuntimeError", "message": "x86B original job unqualified"}}],
                      "native": {"armB": {"post_qualified": True, "sample_errors": [], "after_errors": [], "primary_error": None}}}
        put(old / "RESULT.json", controller)
        hashes = {name: pin for name, pin in d.SOURCE3.items()}
        hashes.update({"public" + str(i): "a" * 64 for i in range(2487-len(hashes))})
        sources = {}
        original_job_bytes = {}
        for key in m.JOBS:
            label = "FORMAL206-" + key + "-" + m.SOURCE["head"][:9]
            folder = r / ".claude/worktrees" / ("p6-target206-b-full7-b-v1-" + key.lower() + "-" + m.SOURCE["head"][:9]) / ".cache/linux-gate" / label
            sources[key] = folder
            identity = {"head": m.SOURCE["head"], "tree": m.SOURCE["tree"], "tracked_files": 2487, "tracked_index_sha256": "b" * 64}
            receipt = {"label": label, "exit": 0, "identity": "PROVEN_CLEAN_AND_UNCHANGED", "before": identity, "after": identity,
                       "scope": None if key == "armB" else {"base": m.BASE, "delta": False, "required": m.SCOPE}}
            put(folder / "receipt.json", receipt)
            rb = m.read(folder / "receipt.json", r)
            write(r / ".cache/integration/receipts" / (label + ".json"), rb)
            report = {"exit_status": 0, "outcomes": {"passed": 3}, "deselected": 0, "failures": [], "skips": {}, "skip_ids": {}}
            if key == "armB":
                steps = {"snapshot": {"exit": 0, "files": 2487, "skipped": 0},
                         "venv": {"exit": 0, "key": d.VENV_KEY}, "tree-B": {"exit": 0, "files": 2487, "skipped": 0},
                         "install-B": {"exit": 0}, "pytest-B": {"exit": 0, "report": report}}
                inner = {"complete": True, "machine": "aarch64", "python": "3.14.8", "steps": steps,
                         "router": {"run": label + "-run", "stale_lock": "", "swept": []}}
                summary = {**inner, "label": label, "verdict": "GREEN", "findings": [], "job": {"mode": "pytest", "leg": "B", "args": m.SCOPE},
                           "router": {**inner["router"], "run": "/data/test-runs/" + label + "-run", "host": "root@172.31.0.5", "removed": True},
                           "target": {"name": "test3", "hostname": "trader-test3", "host": "root@172.31.0.5", "lock": "root@172.31.0.5:/data/test-runs/.runner.lock"},
                           "pack": {"files": 2487, "skipped": 0, "refused": {}}}
                put(folder / "run-0001/router-result.json", inner)
            else:
                report = {**report, "outcomes": {"passed": 3, "skipped": 1}, "skips": {d.HOST_SKIP_REASON: 1}, "skip_ids": {d.HOST_SKIP_REASON: [d.HOST_SKIP_ID]}}
                summary = {"label": label, "verdict": "GREEN", "findings": [], "steps": {"snapshot": {"exit": 0}, "pytest-B": {"exit": 0, "report": report}}}
            put(folder / "run-0001/summary.json", summary)
            write(folder / "run-0001/log.txt", b"PUBLIC TEST ARTIFACT\n")
            os.mkdir(m.native(folder / "empty"))
            terminal = {"key": key, "label": label, "exit": 0, "primary_error": None, "finalization_errors": []}
            job = {**terminal, "receipt_sha256": hashlib.sha256(rb).hexdigest(), "qualified": key == "armB",
                   "finalization_errors": [] if key == "armB" else [{"archive": {"type": "FileNotFoundError", "message": "[WinError 206] public long destination"}}]}
            put(old / key / "PROCESS_TERMINAL.json", terminal); put(old / key / "RESULT.json", job)
            original_job_bytes[key] = m.read(old / key / "RESULT.json", r)
            for side in ("before", "after"):
                put(old / (key + "-" + side + ".hashes.json"), hashes)
                put(old / (key + "-" + side + ".metadata.json"), {"source": m.SOURCE, "rows": {}, "index_sha256": "c" * 64})
        terminal_path = old / "armB/PROCESS_TERMINAL.json"
        terminal_raw = m.read(terminal_path, r)
        pending = json.loads(terminal_raw); pending["exit"] = None
        put(terminal_path, pending)
        refuse("both_processes_must_be_terminal_before_copy", lambda: m.run(review, review_sha, "pending"))
        write(terminal_path, terminal_raw)
        result = m.run(review, review_sha, "ok")
        assert result["status"] == "ARCHIVE_COPIES_AND_ORIGINAL_B_RECEIPTS_QUALIFIED"
        assert result["old_results_rewritten"] is False and result["component_acceptance"] is False
        assert all(m.read(old / key / "RESULT.json", r) == original_job_bytes[key] for key in m.JOBS)
        passed("complete_long_source_copy_to_short_destination_with_original_pure_receipt_checks")
        passed("both_original_records_including_qualified_false_preserved")
        assert all("empty" in m.inventory(root / "ok" / leaf) for leaf in ("x", "n"))
        passed("full_census_including_empty_directories_no_skips")
        refuse("no_overwrite_or_reuse_of_output", lambda: m.run(review, review_sha, "ok"))
        refuse("destination_max_path_guard", lambda: m.target_path(root / "ok/x", "x" * 200))
        refuse("protected_name_before_any_stat", lambda: m.metadata(r / "bootstrap.toml", r))
        bad = {**controller, "finalization_errors": [{"tool_or_ref": {"message": "origin drift"}}]}
        put(old / "RESULT.json", bad)
        refuse("ref_failure_not_masked_as_archive_repair", lambda: m.run(review, review_sha, "refbad"))
        put(old / "RESULT.json", controller)
        badjob = json.loads(original_job_bytes["x86B"])
        badjob["finalization_errors"] = [{"archive": {"type": "OSError", "message": "disk full"}}]
        put(old / "x86B/RESULT.json", badjob)
        refuse("other_archive_error_refused", lambda: m.run(review, review_sha, "diskbad"))
        write(old / "x86B/RESULT.json", original_job_bytes["x86B"])
        bad = {**controller, "native": {"armB": {"post_qualified": True, "sample_errors": ["bad"], "after_errors": [], "primary_error": None}}}
        put(old / "RESULT.json", bad)
        refuse("native_sample_or_cleanup_error_refused", lambda: m.run(review, review_sha, "sampbad"))
        put(old / "RESULT.json", controller)
        source = sources["x86B"]
        before = m.inventory(source); progress = {}; actual_hash = m.file_hash
        mutated = False
        victim = source / "run-0001/log.txt"
        initial = m.read(victim, r); oldstat = os.stat(m.native(victim))
        def mutating_hash(path, boundary):
            global mutated
            value = actual_hash(path, boundary)
            if boundary == root and path.name == "summary.json" and path.is_relative_to(root / "mut") and not mutated:
                mutated = True
                write(victim, b"Q" * len(initial))
                os.utime(m.native(victim), ns=(oldstat.st_atime_ns, oldstat.st_mtime_ns))
            return value
        with patch.object(m, "file_hash", side_effect=mutating_hash):
            refuse("source_hash_fence_detects_same_metadata_mutation", lambda: m.copy_inventory(source, root / "mut", before, progress))
        assert progress and os.path.isdir(m.native(root / "mut"))
        passed("failed_copy_partials_and_manifest_facts_remain_preserved")
        write(victim, initial); os.utime(m.native(victim), ns=(oldstat.st_atime_ns, oldstat.st_mtime_ns))
        info = os.lstat(m.native(victim)); old_lstat = m.os.lstat
        def reparsed(path):
            if str(path) == m.native(victim): return SimpleNamespace(st_mode=info.st_mode, st_file_attributes=0x400)
            return old_lstat(path)
        with patch.object(m.os, "lstat", side_effect=reparsed):
            refuse("reparse_artifact_refused_before_payload", lambda: m.metadata(victim, r))
        def linked(path):
            if str(path) == m.native(victim): return SimpleNamespace(st_mode=info.st_mode, st_file_attributes=0, st_nlink=2)
            return old_lstat(path)
        with patch.object(m.os, "lstat", side_effect=linked):
            refuse("hardlinked_artifact_refused_before_payload", lambda: m.inventory(source))
assert SCRIPT.read_bytes() == raw
result = {"status": "PASS_PUBLIC_INERT_ONLY", "helper_sha256": hashlib.sha256(raw).hexdigest(), "checks": checks,
          "count": len(checks), "actual_source_artifact_copy": False, "actual_tests_git_ssh_docker": False}
(OWN / "INERT_RESULT.json").write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"helper_sha256": result["helper_sha256"], "count": len(checks)}))
