"""Public fake orchestration only: no project Git, SSH, Docker, pytest or capture."""
from pathlib import Path
from unittest.mock import patch
import hashlib
import importlib.util
import json
import os
import tempfile
import threading

D = Path(__file__).parent
SOURCE = D.parent / "RUN_SEQUENTIAL_LEGS.py"
raw = SOURCE.read_bytes()
spec = importlib.util.spec_from_file_location("inert_sequence", SOURCE)
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)
results = []


def passed(name):
    results.append({"control": name, "pass": True})


class Fake:
    TARGETS = {"armA": ("test2", "root@172.31.0.4", "trader-test2", "A"),
               "armB": ("test3", "root@172.31.0.5", "trader-test3", "B")}
    VENV_KEY = "fake-venv"

    def __init__(self, root):
        self.R = root / "repo"
        self.R.mkdir()
        self.log, self.saved, self.returned, self.started = [], {}, {}, []
        self.hook = None
        self.after_fail = False
        self.post_fail = False
        self.lock = threading.Lock()
        self.active = {"x86": 0, "native": 0}
        self.max_active = {"x86": 0, "native": 0, "total": 0}

    @staticmethod
    def require(value, message):
        if not value: raise RuntimeError(message)

    @staticmethod
    def sha(data): return hashlib.sha256(data).hexdigest()

    @staticmethod
    def error_record(error): return {"type": type(error).__name__, "message": str(error)}

    def save(self, path, value):
        self.saved[path.name] = value
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, sort_keys=True) + "\n", encoding="utf-8")

    def qualify(self, release):
        self.require(release["driver_sha256"] == s.DISPATCHER_SHA256, "old dispatcher pin lost")
        return dict(s.SOURCE), ["tests/fake"], {}

    def pinned_json(self, item): return item["value"]

    def git(self, tree, *args):
        self.log.append(("git-metadata", args))
        return b"fake-meta"

    def metadata(self, raw):
        self.log.append(("metadata-screen",))
        return dict.fromkeys(range(s.SOURCE["count"]))

    def capture(self, work, cut, output):
        with self.lock:
            self.require(not any(self.active.values()), "source capture while job running")
        self.log.append(("capture", output.name))
        if self.after_fail and "after" in output.name:
            raise RuntimeError("injected final source failure")
        return {"same-source": "digest"}

    def lock_key(self, hashes): return self.VENV_KEY

    def check_selectors(self, work, scope, hashes): self.log.append(("selectors", work.name))

    def check_tools(self, tools): self.log.append(("tools",))

    def check_refs(self, cut, refs): self.log.append(("refs",))

    def run_job(self, key, work, label, scope, cut, tools, output, refs):
        platform = "native" if key in self.TARGETS else "x86"
        with self.lock:
            self.active[platform] += 1
            self.max_active[platform] = max(self.max_active[platform], self.active[platform])
            self.max_active["total"] = max(self.max_active["total"], sum(self.active.values()))
            self.started.append(key)
            self.require(self.active[platform] == 1, "two jobs on one platform")
        try:
            qualified = True if self.hook is None else self.hook(key)
            record = {"key": key, "qualified": qualified, "original_marker": [key, label],
                      "primary_error": None if qualified else {"original_failure": key}, "finalization_errors": []}
            self.returned[key] = record
            return record
        finally:
            with self.lock: self.active[platform] -= 1

    def remote_metrics(self, target, output, tools):
        phase = "baseline" if "baseline" in output.parts else "post" if "after" in output.parts else "sample"
        self.log.append(("metrics", target[0], phase))
        if phase == "post":
            self.require(target[0] not in FakeSampler.active_targets, "post before sampler drain")
            if self.post_fail: raise RuntimeError("injected post failure")
        return {name: name for name in ("mount_namespace", "data", "lock", "venv", "venv_marker")}

    def check_metrics(self, target, data, idle): self.log.append(("metrics-check", target[0], idle))

    def events(self, data): return {"oom": 0, "oom_kill": 0}


class FakeSampler:
    active_targets = set()

    def __init__(self, d, key, target, output, tools, on_failure):
        self.d, self.key, self.target, self.errors = d, key, target, []

    def start(self):
        self.d.log.append(("sampler-start", self.key))
        self.active_targets.add(self.target[0])

    def drain(self):
        self.d.log.append(("sampler-drain", self.key))
        self.active_targets.discard(self.target[0])


class InlineThread:
    def __init__(self, *, target, args=(), name=None): self.target, self.args = target, args
    def start(self): self.target(*self.args)
    def join(self): pass
    def is_alive(self): return False


def release():
    return {"driver_sha256": s.DISPATCHER_SHA256, "sequence_driver_sha256": hashlib.sha256(raw).hexdigest(),
            "sequence_driver_review": {"value": {"status": "CLOSED_C0", "sequence_driver_sha256": hashlib.sha256(raw).hexdigest(),
                "original_driver_sha256": s.DISPATCHER_SHA256, "source": dict(s.SOURCE), "platform_chains": s.CHAINS}},
            "queue_release": {"value": {"native_max_parallel": 1, "x86_max_parallel": 1,
                "platform_chains": s.CHAINS, "platform_chains_may_overlap": True, "native_targets": ["test2", "test3"]}},
            "sequence_run_id": "inert", "origin_main": "fake", "default_merge_base": "fake"}


def run_case(root, fake, item=None, inline=False, thread_type=None, sampler_type=FakeSampler):
    def create(argv, check):
        assert argv[:2] == ["git", "-c"] and argv[-3] == "--detach"
        assert fake.log[-1] == ("metadata-screen",)
        Path(argv[-2]).mkdir(parents=True)
    FakeSampler.active_targets.clear()
    with patch.object(s, "P", root), patch.object(s, "load_dispatcher", return_value=fake), \
         patch.object(s, "OwnedSampler", sampler_type), patch.object(s.subprocess, "run", side_effect=create):
        thread_type = thread_type or (InlineThread if inline else None)
        thread_patch = patch.object(s.threading, "Thread", thread_type) if thread_type else patch.object(s, "SOURCE", dict(s.SOURCE))
        with thread_patch:
            try:
                state = s.execute(release() if item is None else item)
            except RuntimeError:
                state = fake.saved["RESULT.json"]
    return state


scratch = "\\\\?\\" + str(D.resolve()) if os.name == "nt" else str(D.resolve())
with tempfile.TemporaryDirectory(dir=scratch) as temporary:
    root = Path(temporary)
    assert root.parent == Path(scratch)
    case = root / "overlap"; case.mkdir(); fake = Fake(case)
    barrier = threading.Barrier(2)
    fake.hook = lambda key: (barrier.wait(timeout=3) is not None) if key in ("x86A", "armA") else True
    state = run_case(case, fake)
    assert state["status"] == "QUALIFIED_COMPONENT_LEGS_GREEN"
    assert [key for key in fake.started if key.startswith("x86")] == ["x86A", "x86B"]
    assert [key for key in fake.started if key.startswith("arm")] == ["armA", "armB"]
    assert fake.max_active == {"x86": 1, "native": 1, "total": 2}
    assert all(job is fake.returned[job["key"]] for job in state["jobs"])
    passed("platform_chains_overlap_but_each_platform_is_serial")
    passed("original_run_job_records_and_labels_preserved")
    assert len([x for x in fake.log if x[0] == "capture"]) == 8
    passed("four_fresh_copies_screen_metadata_before_materialization_and_capture_both_sides")

    case = root / "earlyfail"; case.mkdir(); fake = Fake(case)
    fake.hook = lambda key: key != "x86A"
    fake.after_fail = True
    state = run_case(case, fake, inline=True)
    assert fake.started == ["x86A"] and not [x for x in fake.log if x[0] == "metrics"]
    assert state["native"]["armA"]["status"] == state["native"]["armB"]["status"] == "UNRUN"
    assert state["primary_error"] and state["finalization_errors"] and state["jobs"][0]["primary_error"] == {"original_failure": "x86A"}
    passed("early_x86_failure_leaves_unused_targets_unrun_without_ssh")
    passed("primary_failure_survives_multiple_source_after_errors")

    case = root / "nativefail"; case.mkdir(); fake = Fake(case)
    native_aborted = threading.Event()
    def jobs(key):
        if key == "x86A":
            assert native_aborted.wait(3)
            return True
        return key != "armA"
    fake.hook = jobs
    original_post = fake.remote_metrics
    def metrics(target, output, tools):
        if "after" in output.parts:
            native_aborted.set()
        return original_post(target, output, tools)
    fake.remote_metrics = metrics
    fake.post_fail = True
    state = run_case(case, fake)
    assert set(fake.started) == {"x86A", "armA"}
    assert state["job_status"]["x86B"] == state["job_status"]["armB"] == "UNRUN"
    assert state["native"]["armA"]["post_attempted"] and state["native"]["armA"]["after_errors"]
    assert state["native"]["armB"]["status"] == "UNRUN"
    passed("known_native_failure_stops_unstarted_next_legs_before_post_cleanup")
    passed("running_other_platform_finishes_and_failed_native_still_drains_and_posts")

    case = root / "badqueue"; case.mkdir(); fake = Fake(case); item = release()
    item["queue_release"]["value"]["native_max_parallel"] = 2
    state = run_case(case, fake, item, inline=True)
    assert state["primary_error"] and not fake.started and not [x for x in fake.log if x[0] in ("git-metadata", "metrics")]
    passed("parallel_native_release_is_rejected_before_git_or_ssh")

    case = root / "badreview"; case.mkdir(); fake = Fake(case); item = release()
    item["sequence_driver_review"]["value"]["status"] = "PREPARED_ONLY"
    state = run_case(case, fake, item, inline=True)
    assert state["primary_error"] and not fake.started
    passed("independent_sequence_review_required_separate_from_old_driver_review")

    case = root / "priorreceipt"; case.mkdir(); fake = Fake(case)
    receipt = fake.R / ".cache/integration/receipts" / ("FORMAL206-x86A-" + s.SOURCE["head"][:9] + ".json")
    receipt.parent.mkdir(parents=True)
    receipt.write_bytes(b"preserved prior receipt")
    state = run_case(case, fake, inline=True)
    assert state["primary_error"] and not fake.started and receipt.read_bytes() == b"preserved prior receipt"
    assert not [x for x in fake.log if x[0] == "git-metadata"]
    passed("prior_formal_receipt_is_preserved_and_blocks_duplicate_label")

    case = root / "raisedjob"; case.mkdir(); fake = Fake(case)
    fake.hook = lambda key: (_ for _ in ()).throw(RuntimeError("unreported original job failure"))
    state = run_case(case, fake, inline=True)
    assert state["job_status"]["x86A"] == "FAILED_WITHOUT_RETURNED_RECORD" and not state["jobs"]
    passed("unexpected_job_exception_does_not_leave_false_running_status")

    class FailedJoin(InlineThread):
        def join(self): raise RuntimeError("injected unresolved owned thread")
        def is_alive(self): return True
    case = root / "joinfailure"; case.mkdir(); fake = Fake(case)
    state = run_case(case, fake, thread_type=FailedJoin)
    assert not state["owned_chains_drained"] and not [x for x in fake.log if x[0] == "capture" and "after" in x[1]]
    passed("unresolved_owned_chain_blocks_source_after_capture")

    class FailedSamplerDrain(FakeSampler):
        def drain(self): raise RuntimeError("injected sampler drain error")
    case = root / "samplerdrain"; case.mkdir(); fake = Fake(case)
    state = run_case(case, fake, inline=True, sampler_type=FailedSamplerDrain)
    assert state["native"]["armA"]["after_errors"] and not state["native"]["armA"]["post_attempted"]
    assert state["native"]["armB"]["status"] == "UNRUN"
    passed("sampler_not_drained_blocks_post_metrics_and_next_native")
    FakeSampler.active_targets.clear()

    case = root / "cancelbaseline"; case.mkdir(); fake = Fake(case)
    state = {"native": {"armA": {"status": "UNRUN", "sample_errors": [], "after_errors": [],
             "primary_error": None, "post_attempted": False, "post_qualified": False}},
             "job_status": {"armA": "UNRUN"}, "jobs": [], "finalization_errors": []}
    with patch.object(s, "OwnedSampler", FakeSampler):
        ran = s.native_leg(fake, "armA", case, dict(s.SOURCE), ["tests/fake"], {}, case, {}, state, lambda: False, lambda: None)
    assert ran is False and not fake.started and state["native"]["armA"]["status"] == "UNRUN_AFTER_BASELINE"
    assert state["native"]["armA"]["post_attempted"]
    passed("stop_after_baseline_prevents_job_but_keeps_bounded_post_observation")

    # Directly exercise the owned loop without any actual thread or wait.
    fake = Fake(root / "sampler") if (root / "sampler").mkdir() is None else None
    sampler = s.OwnedSampler(fake, "armA", fake.TARGETS["armA"], root / "samples", {}, lambda: fake.log.append(("abort",)))
    class Event:
        def __init__(self): self.values = iter([False, True]); self.waits = []
        def wait(self, seconds): self.waits.append(seconds); return next(self.values)
    sampler.stop = Event()
    fake.remote_metrics = lambda *args: (_ for _ in ()).throw(RuntimeError("sample failed"))
    sampler._sample()
    assert sampler.stop.waits == [10, 10] and len(sampler.errors) == 1 and ("abort",) in fake.log
    passed("owned_sampler_uses_ten_seconds_and_signals_stop_on_sample_failure")

assert SOURCE.read_bytes() == raw
result = {"status": "PASS_PUBLIC_INERT_ORCHESTRATION_ONLY", "source_sha256": hashlib.sha256(raw).hexdigest(),
          "controls": results, "count": len(results), "project_git": False, "ssh": False, "docker": False,
          "pytest": False, "actual_capture": False, "original_dispatcher_unmodified": True}
(D / "INERT_RESULT.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"status": result["status"], "count": len(results), "source_sha256": result["source_sha256"]}))
