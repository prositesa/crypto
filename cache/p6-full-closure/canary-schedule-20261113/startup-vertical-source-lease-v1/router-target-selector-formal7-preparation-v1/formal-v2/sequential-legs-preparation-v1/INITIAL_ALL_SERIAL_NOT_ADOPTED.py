"""Prepared only: x86 A/B then native test2 A/test3 B, one leg at a time.

The original f4 dispatcher remains the qualification/receipt implementation.
This controller requires its own independently reviewed release pin as well.
"""
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
import threading

P = Path(__file__).parent
DISPATCHER_SHA256 = "f4d6ff4d9ee27eb3b9390776d879a6a52f60e54971af977984ff41150876b209"
SOURCE = {"head": "ba89f2ecc668a007fc9ac7c1502e3b19c045b7e3",
          "tree": "1b1bd8c7d6273422a23c63e1a1e6bb80610c7823", "count": 2487}
ORDER = ("x86A", "x86B", "armA", "armB")


def load_dispatcher():
    path = P / "DISPATCHER.py"
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != DISPATCHER_SHA256:
        raise RuntimeError("original dispatcher pin drift")
    spec = importlib.util.spec_from_file_location("formal206_original_f4_dispatcher", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def qualify_sequence(d, release):
    own_sha = d.sha(Path(__file__).read_bytes())
    d.require(release["driver_sha256"] == DISPATCHER_SHA256, "original driver release pin changed")
    d.require(release["sequence_driver_sha256"] == own_sha, "sequence controller pin drift")
    cut, scope, tools = d.qualify(release)
    d.require(cut == SOURCE, "sequence source differs from reviewed ba89 cut")
    review = d.pinned_json(release["sequence_driver_review"])
    d.require(review["status"] == "CLOSED_C0" and review["sequence_driver_sha256"] == own_sha
              and review["original_driver_sha256"] == DISPATCHER_SHA256
              and review["source"] == cut and review["execution_order"] == list(ORDER), "sequence review debt")
    queue = d.pinned_json(release["queue_release"])
    d.require(queue["native_max_parallel"] == 1 and queue["x86_max_parallel"] == 1
              and queue["execution_order"] == list(ORDER), "serial queue not released")
    d.require(queue["native_targets"] == ["test2", "test3"], "unexpected native target")
    run_id = release["sequence_run_id"]
    d.require(isinstance(run_id, str) and re.fullmatch(r"[a-z0-9-]{1,24}", run_id), "invalid sequence run id")
    tools[Path(__file__)] = Path(__file__).read_bytes()
    return cut, scope, tools, run_id


class OwnedSampler:
    def __init__(self, d, key, target, output, tools):
        self.d, self.key, self.target, self.output, self.tools = d, key, target, output, tools
        self.stop = threading.Event()
        self.errors = []
        self.thread = threading.Thread(target=self._sample, name="formal206-serial-metrics-" + key)
        self.started = False

    def _sample(self):
        ordinal = 0
        while not self.stop.wait(10):
            ordinal += 1
            try:
                data = self.d.remote_metrics(self.target, self.output / f"{ordinal:04}-{self.key}", self.tools)
                self.d.check_metrics(self.target, data, idle=False)
            except BaseException as error:
                self.errors.append({"key": self.key, "sample": ordinal, "error": self.d.error_record(error)})

    def start(self):
        self.thread.start()
        self.started = True

    def drain(self):
        self.stop.set()
        if self.started:
            self.thread.join()
        self.d.require(not self.thread.is_alive(), "owned sampler not drained")


def post_target(d, key, target, output, tools, baseline, record):
    """Called only for this target's observed baseline; sampler is already drained."""
    record["post_attempted"] = True
    try:
        data = d.remote_metrics(target, output / "after" / key, tools)
        d.check_metrics(target, data, idle=True)
        d.require(d.events(data) == d.events(baseline), "cgroup memory events changed")
        for field in ("mount_namespace", "data", "lock", "venv", "venv_marker"):
            d.require(data[field] == baseline[field], "target identity changed: " + field)
        record["post_qualified"] = True
    except BaseException as error:
        record["after_errors"].append({"target": key, "error": d.error_record(error)})


def native_leg(d, key, work, cut, scope, tools, output, expected_refs, state):
    target = d.TARGETS[key]
    record = state["native"][key]
    primary, sampler = None, None
    try:
        baseline = d.remote_metrics(target, output / "baseline" / key, tools)
        # Preserve the observation before validation, so a validation failure
        # still receives its bounded post observation and never starts a job.
        record["baseline"] = baseline
        record["status"] = "BASELINED"
        d.check_metrics(target, baseline, idle=True)
        d.events(baseline)
        sampler = OwnedSampler(d, key, target, output / "samples" / key, tools)
        sampler.start()
        state["job_status"][key] = "RUNNING"
        job = d.run_job(key, work, "FORMAL206-" + key + "-" + cut["head"][:9],
                        scope, cut, tools, output / key, expected_refs)
        state["jobs"].append(job)  # Preserve the original run_job outcome verbatim.
        state["job_status"][key] = "QUALIFIED" if job["qualified"] else "FAILED"
        d.require(job["qualified"], key + " original job unqualified")
    except BaseException as error:
        primary = error
        record["primary_error"] = d.error_record(error)
        if state["job_status"][key] == "RUNNING":
            state["job_status"][key] = "FAILED_WITHOUT_RETURNED_RECORD"
    finally:
        drained = sampler is None
        if sampler is not None:
            try:
                sampler.drain()
                drained = True
            except BaseException as error:
                record["after_errors"].append({"sampler_drain": d.error_record(error)})
            record["sample_errors"] = list(sampler.errors)
        if "baseline" in record:
            if drained:
                post_target(d, key, target, output, tools, record["baseline"], record)
            else:
                record["after_errors"].append({"post_check": "NOT_RUN_SAMPLER_NOT_DRAINED"})
        record["status"] = ("QUALIFIED" if primary is None and not record["sample_errors"]
                            and not record["after_errors"] and record["post_qualified"] else "UNQUALIFIED")
        state["finalization_errors"].extend({"native": key, **error} for error in record["after_errors"])
    if primary is not None:
        raise primary
    d.require(not record["sample_errors"] and not record["after_errors"] and record["post_qualified"],
              key + " sampling/post verification failed")


def execute(release):
    d = load_dispatcher()
    cut = scope = tools = None
    works, before = {}, {}
    state = {"status": "STARTED_NOT_QUALIFIED", "jobs": [], "job_status": {key: "UNRUN" for key in ORDER},
             "native": {key: {"status": "UNRUN", "sample_errors": [], "after_errors": [],
                              "primary_error": None, "post_attempted": False, "post_qualified": False}
                        for key in d.TARGETS},
             "primary_error": None, "finalization_errors": [], "source_after_equal": {},
             "execution_order": list(ORDER), "whole_phase_acceptance": False}
    # The release's safe run-id is checked before it selects an output path.
    run_id = release.get("sequence_run_id")
    d.require(isinstance(run_id, str) and re.fullmatch(r"[a-z0-9-]{1,24}", run_id), "invalid sequence run id")
    output = P / ("actual-sequential-" + run_id)
    output.mkdir(exist_ok=False)
    try:
        d.save(output / "RELEASE.json", release)
        cut, scope, tools, run_id = qualify_sequence(d, release)
        state["source"] = cut
        expected_refs = {name: release[name] for name in ("origin_main", "default_merge_base")}
        for key in ORDER:
            work = d.R / ".claude/worktrees" / ("p6-target206-seq-" + run_id + "-" + key.lower() + "-" + cut["head"][:9])
            d.require(not work.exists(), "fresh worktree already exists")
            d.require(len(d.metadata(d.git(d.R, "ls-tree", "-r", "-z", cut["head"]))) == cut["count"], "unsafe source tree")
            works[key] = work
            subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(d.R), "worktree", "add", "--detach", str(work), cut["head"]], check=True)
            before[key] = d.capture(work, cut, output / (key + "-before.zip"))
            d.require(d.lock_key(before[key]) == d.VENV_KEY, "source lock differs from target venv")
            d.check_selectors(work, scope, before[key])
        for key in ORDER:
            if key in d.TARGETS:
                native_leg(d, key, works[key], cut, scope, tools, output, expected_refs, state)
            else:
                state["job_status"][key] = "RUNNING"
                job = d.run_job(key, works[key], "FORMAL206-" + key + "-" + cut["head"][:9],
                                scope, cut, tools, output / key, expected_refs)
                state["jobs"].append(job)
                state["job_status"][key] = "QUALIFIED" if job["qualified"] else "FAILED"
                d.require(job["qualified"], key + " original job unqualified")
    except BaseException as error:
        state["primary_error"] = d.error_record(error)
    finally:
        for key, work in works.items():
            try:
                after = d.capture(work, cut, output / (key + "-after.zip"))
                state["source_after_equal"][key] = key in before and after == before[key]
            except BaseException as error:
                state["finalization_errors"].append({"source": key, "error": d.error_record(error)})
        if tools is not None:
            try:
                d.check_tools(tools)
                d.check_refs(cut, {name: release[name] for name in ("origin_main", "default_merge_base")})
            except BaseException as error:
                state["finalization_errors"].append({"tool_or_ref": d.error_record(error)})
        state["status"] = ("QUALIFIED_COMPONENT_LEGS_GREEN" if not state["primary_error"]
                           and not state["finalization_errors"] and len(state["jobs"]) == 4
                           and list(state["job_status"].values()) == ["QUALIFIED"] * 4
                           and len(state["source_after_equal"]) == 4 and all(state["source_after_equal"].values())
                           and all(job["qualified"] for job in state["jobs"])
                           and all(record["status"] == "QUALIFIED" for record in state["native"].values())
                           else "INCOMPLETE_OR_UNQUALIFIED")
        d.save(output / "RESULT.json", state)
    d.require(state["status"] == "QUALIFIED_COMPONENT_LEGS_GREEN", "sequential component not qualified")
    return state


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--release-json", type=Path)
    parser.add_argument("--release-sha256")
    args = parser.parse_args()
    if not args.execute or args.release_json is None or args.release_sha256 is None:
        raise SystemExit("PREPARATION ONLY: reviewed sequential release and SHA256 are required")
    original = load_dispatcher()
    execute(json.loads(original.pinned_bytes({"path": str(args.release_json), "sha256": args.release_sha256})))
