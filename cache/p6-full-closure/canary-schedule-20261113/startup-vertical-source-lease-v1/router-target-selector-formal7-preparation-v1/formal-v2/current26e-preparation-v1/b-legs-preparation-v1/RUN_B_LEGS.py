"""Prepared B-only legs; old A reuse and the final component join belong to ROOT."""
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
import threading

D = Path(__file__).parent
P = D.parent.parent
DISPATCHER_SHA256 = "f4d6ff4d9ee27eb3b9390776d879a6a52f60e54971af977984ff41150876b209"
SEQUENCE_SHA256 = "3e1ff32fb3f972f7ed141da242560920537f0be5fc1281bbcb24a946408ddc5b"
SOURCE = {"head": "41a7dcedfafbb21a93f618e206925989a8153444",
          "tree": "b8a630efb05eee4eac333963ae540b37483fa6bd", "count": 2487}
OLD_SOURCE = {"head": "ba89f2ecc668a007fc9ac7c1502e3b19c045b7e3",
              "tree": "1b1bd8c7d6273422a23c63e1a1e6bb80610c7823", "count": 2487}
JOBS = ("x86B", "armB")


def load_fixed():
    modules, snapshots = [], {}
    for name, pin in (("DISPATCHER.py", DISPATCHER_SHA256), ("RUN_SEQUENTIAL_LEGS.py", SEQUENCE_SHA256)):
        path = P / name
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != pin:
            raise RuntimeError("fixed orchestration pin drift: " + name)
        spec = importlib.util.spec_from_file_location("b_only_fixed_" + name.removesuffix(".py"), path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        modules.append(module)
        snapshots[path] = raw
    return modules[0], modules[1], snapshots


def qualify(d, release, snapshots):
    own_sha = d.sha(Path(__file__).read_bytes())
    d.require(release["driver_sha256"] == DISPATCHER_SHA256, "original dispatcher release pin")
    d.require(release["b_driver_sha256"] == own_sha, "B controller pin")
    cut, scope, tools = d.qualify(release)
    d.require(cut == SOURCE and release["origin_main"] == release["default_merge_base"]
              == "26e25763635393fbf231bfbbd94b194acb3bc5be", "B current source/base")
    review = d.pinned_json(release["b_driver_review"])
    d.require(review["status"] == "CLOSED_C0" and review["b_driver_sha256"] == own_sha
              and review["source"] == SOURCE and review["jobs"] == list(JOBS), "B source review debt")
    reuse = d.pinned_json(release["a_reuse_admission"])
    d.require(reuse["status"] == "QUALIFIED_OLD_A_FOR_CURRENT_CUT" and reuse["source"] == SOURCE
              and reuse["old_source"] == OLD_SOURCE, "ROOT A reuse admission missing")
    queue = d.pinned_json(release["queue_release"])
    d.require(queue["b_jobs"] == list(JOBS) and queue["b_native_targets"] == ["test3"]
              and queue["native_max_parallel"] == queue["x86_max_parallel"] == 1
              and queue["platform_chains_may_overlap"] is True, "B queue not released")
    d.require(d.TARGETS["armB"] == ("test3", "root@172.31.0.5", "trader-test3", "B"), "B target changed")
    run_id = release["b_run_id"]
    d.require(isinstance(run_id, str) and re.fullmatch(r"[a-z0-9-]{1,24}", run_id), "B run id")
    tools.update(snapshots)
    tools[Path(__file__)] = Path(__file__).read_bytes()
    return cut, scope, tools, run_id


def execute(release):
    d, seq, snapshots = load_fixed()
    run_id = release.get("b_run_id")
    d.require(isinstance(run_id, str) and re.fullmatch(r"[a-z0-9-]{1,24}", run_id), "B run id")
    output = D / ("actual-b-" + run_id)
    output.mkdir(exist_ok=False)
    state = {"status": "STARTED_B_ONLY_NOT_QUALIFIED", "jobs": [],
             "job_status": {key: "UNRUN" for key in JOBS},
             "native": {"armB": {"status": "UNRUN", "sample_errors": [], "after_errors": [],
                         "primary_error": None, "post_attempted": False, "post_qualified": False}},
             "primary_error": None, "chain_errors": [], "finalization_errors": [], "source_after_equal": {},
             "allowed_jobs": list(JOBS), "whole_component_acceptance": False, "whole_phase_acceptance": False}
    cut = scope = tools = None
    works, before, workers = {}, {}, []
    stop, lock = threading.Event(), threading.Lock()
    try:
        d.save(output / "RELEASE.json", release)
        cut, scope, tools, run_id = qualify(d, release, snapshots)
        state["source"] = cut
        state["a_reuse_admission"] = release["a_reuse_admission"]
        refs = {name: release[name] for name in ("origin_main", "default_merge_base")}
        for key in JOBS:
            label = "FORMAL206-" + key + "-" + cut["head"][:9]
            d.require(not (d.R / ".cache/integration/receipts" / (label + ".json")).exists(), "B receipt already exists")
            work = d.R / ".claude/worktrees" / ("p6-target206-b-" + run_id + "-" + key.lower() + "-" + cut["head"][:9])
            d.require(not work.exists(), "B worktree already exists")
            d.require(len(d.metadata(d.git(d.R, "ls-tree", "-r", "-z", cut["head"]))) == cut["count"], "unsafe B source metadata")
            works[key] = work
            subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(d.R), "worktree", "add", "--detach", str(work), cut["head"]], check=True)
            before[key] = d.capture(work, cut, output / (key + "-before.zip"))
            d.require(d.lock_key(before[key]) == d.VENV_KEY, "B source venv mismatch")
            d.check_selectors(work, scope, before[key])

        def admit():
            with lock: return not stop.is_set()

        def abort():
            with lock: stop.set()

        def run(key):
            try:
                if not admit(): return
                if key == "armB":
                    seq.native_leg(d, key, works[key], cut, scope, tools, output, refs, state, admit, abort)
                else:
                    state["job_status"][key] = "RUNNING"
                    job = d.run_job(key, works[key], "FORMAL206-" + key + "-" + cut["head"][:9], scope, cut, tools, output / key, refs)
                    state["jobs"].append(job)
                    state["job_status"][key] = "QUALIFIED" if job["qualified"] else "FAILED"
                    d.require(job["qualified"], "x86B original job unqualified")
            except BaseException as error:
                with lock:
                    stop.set()
                    if state["job_status"][key] == "RUNNING": state["job_status"][key] = "FAILED_WITHOUT_RETURNED_RECORD"
                    record = {"key": key, "error": d.error_record(error)}
                    state["chain_errors"].append(record)
                    if state["primary_error"] is None: state["primary_error"] = record["error"]

        for key in JOBS:
            worker = threading.Thread(target=run, args=(key,), name="formal206-current-" + key)
            worker.start()
            workers.append(worker)
        for worker in workers: worker.join()
    except BaseException as error:
        stop.set()
        if state["primary_error"] is None: state["primary_error"] = d.error_record(error)
        else: state["finalization_errors"].append({"controller": d.error_record(error)})
    finally:
        drained = True
        for worker in workers:
            try:
                worker.join()
                d.require(not worker.is_alive(), "B worker not drained")
            except BaseException as error:
                state["finalization_errors"].append({"worker_drain": d.error_record(error)})
                drained = drained and not worker.is_alive()
        state["owned_chains_drained"] = drained
        if not drained: state["finalization_errors"].append({"source_after": "NOT_RUN_ACTIVE_B_WORKER"})
        for key, work in (works.items() if drained else ()):
            try:
                after = d.capture(work, cut, output / (key + "-after.zip"))
                state["source_after_equal"][key] = key in before and before[key] == after
            except BaseException as error:
                state["finalization_errors"].append({"source": key, "error": d.error_record(error)})
        if tools is not None:
            try:
                d.check_tools(tools)
                d.check_refs(cut, {name: release[name] for name in ("origin_main", "default_merge_base")})
            except BaseException as error:
                state["finalization_errors"].append({"tool_or_ref": d.error_record(error)})
        green = (drained and not state["primary_error"] and not state["chain_errors"] and not state["finalization_errors"]
                 and len(state["jobs"]) == 2 and all(job["qualified"] for job in state["jobs"])
                 and all(state["job_status"][key] == "QUALIFIED" for key in JOBS)
                 and len(state["source_after_equal"]) == 2 and all(state["source_after_equal"].values())
                 and state["native"]["armB"]["status"] == "QUALIFIED")
        state["status"] = "QUALIFIED_CURRENT_B_LEGS_GREEN" if green else "INCOMPLETE_OR_UNQUALIFIED_B_LEGS"
        d.save(output / "RESULT.json", state)
    d.require(state["status"] == "QUALIFIED_CURRENT_B_LEGS_GREEN", "current B legs not qualified")
    return state


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--release-json", type=Path)
    parser.add_argument("--release-sha256")
    args = parser.parse_args()
    if not args.execute or args.release_json is None or args.release_sha256 is None:
        raise SystemExit("PREPARED ONLY: current B release, ROOT A admission and source review required")
    dispatcher, _, _ = load_fixed()
    execute(json.loads(dispatcher.pinned_bytes({"path": str(args.release_json), "sha256": args.release_sha256})))
