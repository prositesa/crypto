"""Prepared PR206 component legs. Explicit reviewed release is required to execute.

This file never changes the original receipt wrapper or pre-gate.  A separately
qualified DEFAULTFULL receipt supplies the current affected set.  All paths,
tool pins and queue releases must refer to the new dependency-joined source.
"""
from pathlib import Path, PurePosixPath
import argparse
import ast
import concurrent.futures
import hashlib
import json
import os
import re
import shlex
import stat
import subprocess
import threading
import time
import zipfile

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
P = Path(__file__).parent
PYTHON = "C:/Python314/python.exe"
SSH = "C:/Windows/System32/OpenSSH/ssh.exe"
DENIED = "007735c8c2f6a76bc7e5788597dbf8b32228b47f"
SOURCE3 = {
    "scripts/linux_gate.py": "589348cda3576975d39c8f3353e5a8be073bffdc6e3a7c48bfe1951f6a05d8dc",
    "tests/unit/scaffold/test_linux_gate.py": "d9e9284c7423f8cdeccae5221ad92d22ed8072907d147f4ef5176d7b3a382de8",
    "tests/unit/scaffold/test_linux_gate_router.py": "c39c147290550bb32ed3bf1d54a6e128bc5c5ef90f20a81911e166fa145fcfbc",
}
ORIGINAL = {
    "run_with_receipt.py": "845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db",
    "pregate.py": "42f09de2ed39fcfc74b8e9bc51a6e4c424839bcb1abd65dec5f89db8a07d2ae9",
    "self_oracle_guard.py": "d01b18e0ecee4e6acccbe1c4fc9aa1d50455c3a6d84be1bb0b880a33160acc58",
}
TARGETS = {
    "armA": ("test2", "root@172.31.0.4", "trader-test2", "A"),
    "armB": ("test3", "root@172.31.0.5", "trader-test3", "B"),
}
GIB4 = 4 * 1024**3


def require(value, message):
    if not value:
        raise RuntimeError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(value, indent=2, ensure_ascii=True) + "\n").encode("utf-8"))


def error_record(error):
    return {"type": type(error).__name__, "message": str(error)}


def git(tree, *args):
    return subprocess.check_output(
        ["git", "-c", "core.fsmonitor=false", "-C", str(tree), *args],
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
    )


def safe_name(name):
    require(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_./\[\]-]+", name), "unsupported name")
    reserved = {"CON", "PRN", "AUX", "NUL", "CLOCK$", "CONIN$", "CONOUT$"}
    reserved |= {f"{prefix}{i}" for prefix in ("COM", "LPT") for i in range(1, 10)}
    for part in name.split("/"):
        require(part not in ("", ".", "..") and not part.endswith((".", " "))
                and part.split(".", 1)[0].upper() not in reserved, "ambiguous name")
    require(name.rsplit("/", 1)[-1].casefold() != "bootstrap.toml", "protected name")
    return name


def metadata(raw, *, index=False):
    require(raw and raw.endswith(b"\0") and b"\0\0" not in raw, "incomplete metadata")
    rows, folded = {}, set()
    for entry in raw[:-1].split(b"\0"):
        fields, named = entry.split(b"\t", 1)
        a, b, c = fields.decode("ascii").split()
        mode, kind, oid = (a, "blob", b) if index else (a, b, c)
        require(not index or c == "0", "non-stage-zero index")
        name = safe_name(named.decode("utf-8"))
        require(mode in ("100644", "100755") and kind == "blob", "unsupported object")
        require(re.fullmatch(r"[0-9a-f]{40}", oid) and oid != DENIED, "protected object")
        require(name not in rows and name.casefold() not in folded, "ambiguous tree")
        rows[name] = (mode, oid)
        folded.add(name.casefold())
    return rows


def capture(tree, cut, output):
    """Metadata exclusion precedes every tracked physical path/read/status."""
    require(git(tree, "rev-parse", "HEAD").decode().strip() == cut["head"], "HEAD drift")
    require(git(tree, "rev-parse", "HEAD^{tree}").decode().strip() == cut["tree"], "tree drift")
    raw = git(tree, "ls-tree", "-r", "-z", "HEAD")
    rows = metadata(raw)
    index = git(tree, "ls-files", "--stage", "-z")
    require(metadata(index, index=True) == rows and len(rows) == cut["count"], "index/census drift")
    save(output.with_suffix(".metadata.json"), {"source": cut, "rows": rows, "index_sha256": sha(index)})
    hashes = {}
    with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, (_, oid) in rows.items():
            leaf = tree
            for component in name.split("/"):
                leaf = leaf / component
                info = leaf.lstat()
                require(not stat.S_ISLNK(info.st_mode) and not (getattr(info, "st_file_attributes", 0) & 0x400), "reparse source")
            require(stat.S_ISREG(info.st_mode), "nonregular source")
            body = leaf.read_bytes()
            require(hashlib.sha1(b"blob " + str(len(body)).encode() + b"\0" + body).hexdigest() == oid, "physical blob mismatch")
            hashes[name] = sha(body)
            archive.writestr(name, body)
    require(git(tree, "ls-tree", "-r", "-z", "HEAD") == raw
            and git(tree, "ls-files", "--stage", "-z") == index
            and git(tree, "rev-parse", "HEAD").decode().strip() == cut["head"], "capture drift")
    require(not git(tree, "status", "--porcelain").strip(), "dirty source")
    require(all(hashes.get(name) == digest for name, digest in SOURCE3.items()), "source3 changed")
    save(output.with_suffix(".hashes.json"), hashes)
    return hashes


def check_selectors(tree, paths, names):
    require(paths and len(paths) == len(set(paths)), "empty/duplicate affected set")
    for prefix in paths:
        safe_name(prefix)
        require(prefix.startswith("tests/") and "::" not in prefix, "non-file affected selector")
        matches = [name for name in names if name == prefix or name.startswith(prefix + "/")]
        require(matches, "missing affected path: " + prefix)
        for name in matches:
            if not name.endswith(".py"):
                continue
            for node in ast.walk(ast.parse((tree / name).read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize" and node.args:
                    try:
                        values = ast.literal_eval(node.args[0])
                    except (ValueError, TypeError):
                        continue
                    values = values.split(",") if isinstance(values, str) else values
                    require("request" not in [value.strip() for value in values], "reserved pytest parameter")


def pinned_json(record):
    path = Path(record["path"])
    require(path.is_absolute() and path.is_relative_to(B), "unowned evidence path")
    raw = path.read_bytes()
    require(sha(raw) == record["sha256"], "evidence pin drift")
    return json.loads(raw)


def qualify(release):
    require(release["driver_sha256"] == sha(Path(__file__).read_bytes()), "driver pin drift")
    claim = pinned_json(release["source_claim"])
    cut = {name: claim[name] for name in ("head", "tree", "count")}
    require(claim["source3_sha256"] == SOURCE3 and claim["effective_current203_docs_qualified"] is True, "source claim incomplete")
    merge = pinned_json(release["pr203_merge"])
    require(merge["verified"] is True and merge["merge_commit"] == release["dependency_main"], "203 not verified")
    pg = pinned_json(release["default_pg_qualification"])
    require(pg["status"] == "QUALIFIED_DEFAULT_FULL_GREEN" and pg["source"] == cut, "default PG unqualified")
    raw_pg = pinned_json(pg["raw_result"])
    require(raw_pg["exit"] == 0, "raw default PG failed")
    require(pg["included_RAW_and_all_metadata_before_after_exact"] is True, "default PG source debt")
    require(pg["original_default_argv_only"] is True and pg["reader_closure_closed"] is True, "default PG reader/argv debt")
    require(pg["tool_sha256"] in (ORIGINAL["pregate.py"], "e64257c0d6a1b8384973b2d5a08c3a18c8e523e223331210d308a805ffbf12d5"), "unknown PG")
    scope = list(pg["actual_affected_paths"])
    require(scope == release["actual_affected_paths"], "affected set drift")
    readers = pinned_json(release["original845_reader_qualification"])
    require(readers["status"] == "CLOSED_C0" and readers["source"] == cut
            and readers["original_tools"] == ORIGINAL, "original845 reader debt")
    require(readers["origin_main"] == pg["default_origin_main"]
            and readers["default_merge_base"] == pg["default_merge_base"], "reader base mismatch")
    require(git(R, "rev-parse", "origin/main").decode().strip() == pg["default_origin_main"], "origin drift")
    require(git(R, "merge-base", pg["default_origin_main"], cut["head"]).decode().strip() == pg["default_merge_base"], "base drift")
    review = pinned_json(release["driver_review"])
    require(review["status"] == "CLOSED_C0" and review["driver_sha256"] == release["driver_sha256"], "driver review debt")
    queue = pinned_json(release["queue_release"])
    require(queue["released"] is True and queue["source"] == cut
            and queue["native_targets"] == ["test2", "test3"] and queue["x86_max_parallel"] == 1, "queue held")
    tools = {P / name: (P / name).read_bytes() for name in ORIGINAL}
    require(all(sha(raw) == ORIGINAL[path.name] for path, raw in tools.items()), "original sibling pin drift")
    tools[P / "REMOTE_METRICS.py"] = (P / "REMOTE_METRICS.py").read_bytes()
    require(sha(tools[P / "REMOTE_METRICS.py"]) == release["metrics_sha256"], "metrics pin drift")
    tools[Path(__file__)] = Path(__file__).read_bytes()
    return cut, scope, tools


def check_tools(tools):
    for path, raw in tools.items():
        require(path.read_bytes() == raw, "owned tool changed: " + path.name)


def remote_metrics(target, output, tools):
    check_tools(tools)
    command = "/usr/local/bin/python3.14 -I -B -c " + shlex.quote(tools[P / "REMOTE_METRICS.py"].decode("utf-8"))
    run = subprocess.run([SSH, "-p", "22", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "--", target[1], command],
                         capture_output=True, timeout=35)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.with_suffix(".stdout").write_bytes(run.stdout)
    output.with_suffix(".stderr").write_bytes(run.stderr)
    require(run.returncode == 0, "metrics SSH failed")
    data = json.loads(run.stdout.decode("utf-8"))
    save(output.with_suffix(".json"), data)
    check_tools(tools)
    return data


def check_metrics(target, data, *, idle):
    for name, value in (("hostname", target[2]), ("machine", "aarch64"), ("uid", 0), ("cpus", 16), ("python", "3.14.8")):
        require(data.get(name) == value, "target identity: " + name)
    require(data["cgroup_ancestors"]["/sys/fs/cgroup"]["memory.max"].get("value") == str(GIB4), "target cap")
    require(not data["protected_present"] and data["venv_marker"].get("matches_expected") is True, "target data/venv")
    private = data["private"]
    require(private.get("names") in (None, []) and (private.get("status") != "UNKNOWN"
            or private.get("error_type") == "FileNotFoundError"), "private residue")
    require(data["kernel_locks"].get("status") == "OBSERVED", "kernel locks unknown")
    if idle:
        lock = data["lock"]
        require(lock.get("status") == "OBSERVED", "lock unknown")
        token = f"{lock['dev_major']:02x}:{lock['dev_minor']:02x}:{lock['ino']}"
        require(data["runs"].get("names") == [".runner.lock"] and data["lock_record"].get("value") == ""
                and token not in data["kernel_locks"]["value"] and not data["owned_pytest_processes"], "target not idle")


def events(data):
    result = {}
    for path, metrics in data["cgroup_ancestors"].items():
        observed = metrics["memory.events"]
        require(observed.get("status") == "OBSERVED", "OOM events unknown")
        counters = dict((key, int(value)) for key, value in (line.split() for line in observed["value"].splitlines()))
        require("oom" in counters and "oom_kill" in counters, "OOM counters absent")
        result[path] = {key: counters[key] for key in ("oom", "oom_kill", "oom_group_kill") if key in counters}
    return result


def join_native(summary, inner, receipt, *, target, leg, scope, count, label):
    require(summary["verdict"] == "GREEN" and not summary["findings"] and inner["complete"] is True, "native failed")
    expected_target = {"name": target[0], "hostname": target[2], "host": target[1],
                       "lock": target[1] + ":/data/test-runs/.runner.lock"}
    require(summary["label"] == label and summary["target"] == expected_target, "native target/label")
    require(summary["router"]["host"] == target[1] and summary["router"]["removed"] is True, "native host/cleanup")
    require(PurePosixPath(summary["router"]["run"]).name == inner["router"]["run"], "inner/host run mismatch")
    require(summary["steps"] == inner["steps"] and summary["complete"] == inner["complete"], "inner/host result mismatch")
    require(summary["job"]["mode"] == "pytest" and summary["job"]["leg"] == leg
            and summary["job"]["args"] == scope, "native job mismatch")
    require(summary["pack"]["files"] == count and not summary["pack"].get("skipped")
            and not summary["pack"].get("refused"), "native source pack mismatch")
    require(receipt["scope"] is None, "native wrapper scope schema")
    require(not inner["router"].get("stale_lock") and not inner["router"].get("swept"), "unexpected stale run")
    require(all(step.get("exit") == 0 for step in inner["steps"].values()), "native step failed")
    for name in ("snapshot", "tree-" + leg):
        require(inner["steps"][name]["files"] == count and not inner["steps"][name]["skipped"], "native snapshot mismatch")
    report = inner["steps"]["pytest-" + leg]["report"]
    require(report["outcomes"].get("passed", 0) > 0 and not report.get("deselected", 0)
            and all(not value for key, value in report["outcomes"].items() if key != "passed")
            and report["exit_status"] == 0 and not report["failures"] and not report["skips"]
            and not report["skip_ids"], "native strict report")


def archive_artifacts(folder, output):
    manifest = {}
    for path in folder.rglob("*"):
        if path.is_file():
            relative = path.relative_to(folder)
            raw = path.read_bytes()
            destination = output / "original" / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(raw)
            manifest[relative.as_posix()] = sha(raw)
    save(output / "ARTIFACTS.json", manifest)
    return manifest


def run_job(key, work, label, scope, cut, tools, output):
    record = {"key": key, "label": label, "exit": None, "primary_error": None, "finalization_errors": []}
    try:
        check_tools(tools)
        native = key in TARGETS
        leg = TARGETS[key][3] if native else key[-1]
        command = [PYTHON, "-I", str(P / "run_with_receipt.py"), str(work), label,
                   "router-pytest" if native else "pytest", "--leg", leg, "--label", label]
        if native:
            command += ["--target", TARGETS[key][0]]
        command += ["--", *scope]
        save(output / "START.json", {"argv": command, "utc_ns": time.time_ns()})
        with (output / "stdout.log").open("wb") as stdout, (output / "stderr.log").open("wb") as stderr:
            process = subprocess.Popen(command, stdout=stdout, stderr=stderr)
            save(output / "PROCESS.json", {"pid": process.pid})
            record["exit"] = process.wait()
        save(output / "PROCESS_TERMINAL.json", record)
        require(record["exit"] == 0, "original command failed")
    except BaseException as error:
        record["primary_error"] = error_record(error)
    finally:
        folder = work / ".cache/linux-gate" / label
        try:
            record["artifacts"] = archive_artifacts(folder, output)
        except BaseException as error:
            record["finalization_errors"].append({"archive": error_record(error)})
        try:
            check_tools(tools)
            receipt_path = folder / "receipt.json"
            raw = receipt_path.read_bytes()
            receipt = json.loads(raw)
            require((R / ".cache/integration/receipts" / (label + ".json")).read_bytes() == raw, "canonical receipt mismatch")
            require(receipt["identity"] == "PROVEN_CLEAN_AND_UNCHANGED" and receipt["exit"] == 0, "source receipt failed")
            require(receipt["before"]["head"] == cut["head"] and receipt["after"]["head"] == cut["head"], "receipt head")
            require(receipt["before"]["tree"] == cut["tree"] and receipt["after"]["tree"] == cut["tree"], "receipt tree")
            require(receipt["scope"] != "DIAGNOSTIC_NOT_QUALIFYING", "diagnostic receipt")
            record["receipt_sha256"] = sha(raw)
            if key in TARGETS:
                summaries = list(folder.rglob("summary.json"))
                inners = list(folder.rglob("router-result.json"))
                require(len(summaries) == len(inners) == 1, "native result count")
                join_native(json.loads(summaries[0].read_text(encoding="utf-8")),
                            json.loads(inners[0].read_text(encoding="utf-8")), receipt,
                            target=TARGETS[key], leg=TARGETS[key][3], scope=scope, count=cut["count"], label=label)
            else:
                require(receipt["scope"]["required"] == scope and not receipt["scope"]["delta"], "x86 scope receipt")
                summaries = list(folder.rglob("summary.json"))
                require(len(summaries) == 1, "x86 summary count")
                summary = json.loads(summaries[0].read_text(encoding="utf-8"))
                require(summary["verdict"] == "GREEN" and not summary["findings"], "x86 strict verdict")
                require(all(step.get("exit") == 0 for step in summary["steps"].values()), "x86 step failed")
        except BaseException as error:
            record["finalization_errors"].append({"qualification": error_record(error)})
        record["qualified"] = record["exit"] == 0 and not record["primary_error"] and not record["finalization_errors"]
        save(output / "RESULT.json", record)
    return record


def execute(release):
    output = P / "actual"
    output.mkdir(exist_ok=False)
    state = {"status": "STARTED_NOT_QUALIFIED", "jobs": [], "primary_error": None,
             "finalization_errors": [], "source_after_equal": {}, "whole_phase_acceptance": False}
    works, before, baselines, tools = {}, {}, {}, None
    try:
        save(output / "RELEASE.json", release)
        cut, scope, tools = qualify(release)
        state["source"] = cut
        for key in ("armA", "armB", "x86A", "x86B"):
            work = R / ".claude/worktrees" / ("p6-target206-v2-" + key.lower() + "-" + cut["head"][:9])
            require(not work.exists(), "fresh worktree already exists")
            # The source object metadata is screened BEFORE Git materializes it.
            require(len(metadata(git(R, "ls-tree", "-r", "-z", cut["head"]))) == cut["count"], "unsafe source tree")
            works[key] = work  # Preserve creation obligation before the fallible operation.
            subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(R), "worktree", "add", "--detach", str(work), cut["head"]], check=True)
            before[key] = capture(work, cut, output / (key + "-before.zip"))
            check_selectors(work, scope, before[key])
        for key, target in TARGETS.items():
            data = remote_metrics(target, output / "baseline" / key, tools)
            check_metrics(target, data, idle=True)
            baselines[key] = data
        stop = threading.Event()
        sample_errors = []

        def sample():
            ordinal = 0
            while not stop.wait(10):
                ordinal += 1
                for key, target in TARGETS.items():
                    try:
                        data = remote_metrics(target, output / "samples" / f"{ordinal:04}-{key}", tools)
                        check_metrics(target, data, idle=False)
                    except BaseException as error:
                        sample_errors.append({"key": key, "sample": ordinal, "error": error_record(error)})

        monitor = threading.Thread(target=sample, name="formal206-owned-metrics")
        monitor.start()
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(run_job, key, works[key], "FORMAL206-" + key + "-" + cut["head"][:9], scope, cut, tools, output / key)
                           for key in TARGETS]
                for future in futures:
                    state["jobs"].append(future.result())
        finally:
            stop.set()
            monitor.join()
            state["sample_errors"] = sample_errors
        require(not sample_errors and all(job["qualified"] for job in state["jobs"]), "native jobs or samples failed")
        for key in ("x86A", "x86B"):
            job = run_job(key, works[key], "FORMAL206-" + key + "-" + cut["head"][:9], scope, cut, tools, output / key)
            state["jobs"].append(job)
            require(job["qualified"], "x86 job failed")
    except BaseException as error:
        state["primary_error"] = error_record(error)
    finally:
        for key, work in works.items():
            try:
                state["source_after_equal"][key] = capture(work, state["source"], output / (key + "-after.zip")) == before[key]
            except BaseException as error:
                state["finalization_errors"].append({"source": key, "error": error_record(error)})
        if tools is not None:
            for key, target in TARGETS.items():
                try:
                    data = remote_metrics(target, output / "after" / key, tools)
                    check_metrics(target, data, idle=True)
                    require(key in baselines, "target baseline missing")
                    require(events(data) == events(baselines[key]), "cgroup memory events changed")
                    for field in ("mount_namespace", "data", "lock", "venv", "venv_marker"):
                        require(data[field] == baselines[key][field], "target identity changed: " + field)
                except BaseException as error:
                    state["finalization_errors"].append({"target": key, "error": error_record(error)})
        state["status"] = "QUALIFIED_COMPONENT_LEGS_GREEN" if (not state["primary_error"] and not state["finalization_errors"]
            and len(state["jobs"]) == 4 and len(state["source_after_equal"]) == 4
            and all(state["source_after_equal"].values()) and all(job["qualified"] for job in state["jobs"])) else "INCOMPLETE_OR_UNQUALIFIED"
        save(output / "RESULT.json", state)
    require(state["status"] == "QUALIFIED_COMPONENT_LEGS_GREEN", "formal component not qualified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--release-json", type=Path)
    args = parser.parse_args()
    if not args.execute or args.release_json is None:
        raise SystemExit("PREPARATION ONLY: verified adoption, current source, readers, PG, review and queue required")
    execute(json.loads(args.release_json.read_text(encoding="utf-8")))
