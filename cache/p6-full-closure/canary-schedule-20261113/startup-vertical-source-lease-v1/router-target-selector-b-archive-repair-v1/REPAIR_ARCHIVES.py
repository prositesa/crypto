"""Prepared archive-only repair. Never runs a test, gate, SSH or Git command."""
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import os
import re
import stat

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
ROOT = Path(__file__).parent
P = B / "router-target-selector-formal7-preparation-v1/formal-v2"
OLD = P / "current26e-preparation-v1/b-legs-preparation-v1/actual-b-full7-b-v1"
DISPATCHER_SHA = "f4d6ff4d9ee27eb3b9390776d879a6a52f60e54971af977984ff41150876b209"
SOURCE = {"head": "41a7dcedfafbb21a93f618e206925989a8153444",
          "tree": "b8a630efb05eee4eac333963ae540b37483fa6bd", "count": 2487}
BASE = "26e25763635393fbf231bfbbd94b194acb3bc5be"
SCOPE = ["tests/architecture", "tests/safebox/gate/test_si5c_system.py",
         "tests/unit/scaffold/test_linux_gate.py", "tests/unit/scaffold/test_linux_gate_router.py",
         "tests/unit/scaffold/test_linux_gate_serial.py", "tests/unit/scaffold/test_linux_si9_root_control.py",
         "tests/unit/scaffold/test_root_namespace_view.py"]
JOBS = ("x86B", "armB")
MAX_DESTINATION_PATH = 240


def require(value, message):
    if not value: raise RuntimeError(message)


def native(path):
    text = str(path)
    return "\\\\?\\" + text if os.name == "nt" and not text.startswith("\\\\?\\") else text


def component(name):
    require(isinstance(name, str) and name and name.casefold() != "bootstrap.toml", "protected or empty name before stat")
    require(name not in (".", "..") and not name.endswith((".", " ")) and "~" not in name
            and not any(c in name for c in '<>:"/\\|?*') and all(ord(c) >= 32 for c in name), "ambiguous filename")
    reserved = {"CON", "PRN", "AUX", "NUL", "CLOCK$", "CONIN$", "CONOUT$"}
    reserved |= {p + str(i) for p in ("COM", "LPT") for i in range(1, 10)}
    require(name.split(".", 1)[0].upper() not in reserved, "reserved filename")


def metadata(path, boundary):
    require(path.is_absolute() and boundary.is_absolute(), "relative path")
    parts = path.relative_to(boundary).parts
    current = boundary
    info = os.lstat(native(current))
    require(stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode)
            and not getattr(info, "st_file_attributes", 0) & 0x400, "unsafe boundary")
    for index, name in enumerate(parts):
        component(name)
        current /= name
        info = os.lstat(native(current))
        require(not stat.S_ISLNK(info.st_mode) and not getattr(info, "st_file_attributes", 0) & 0x400, "reparse input")
        if index < len(parts) - 1: require(stat.S_ISDIR(info.st_mode), "nondirectory ancestor")
    return info


def signature(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_mode)


def read(path, boundary):
    before = metadata(path, boundary)
    require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1, "nonregular or aliased file")
    with open(native(path), "rb") as stream: data = stream.read()
    require(signature(metadata(path, boundary)) == signature(before), "input changed during read")
    return data


def sha(data): return hashlib.sha256(data).hexdigest()


def save_new(path, value):
    component(path.name)
    metadata(path.parent, ROOT)
    with open(native(path), "xb") as stream:
        stream.write((json.dumps(value, indent=2) + "\n").encode("utf-8"))


def inventory(folder):
    require(stat.S_ISDIR(metadata(folder, R).st_mode), "artifact folder absent/non-directory")
    resolved = Path(str(Path(native(folder)).resolve(strict=True)).removeprefix("\\\\?\\"))
    require(resolved == folder, "artifact root resolved elsewhere")
    found, folded, todo = {}, set(), [folder]
    while todo:
        current = todo.pop()
        with os.scandir(native(current)) as entries:
            for entry in entries:
                component(entry.name)  # Before nofollow stat or payload read.
                path = current / entry.name
                name = path.relative_to(folder).as_posix()
                require(name.casefold() not in folded, "case-ambiguous artifact")
                folded.add(name.casefold())
                info = metadata(path, R)
                require(stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode), "unsupported artifact type")
                if stat.S_ISREG(info.st_mode): require(info.st_nlink == 1, "hard-linked artifact")
                found[name] = {"kind": "directory" if stat.S_ISDIR(info.st_mode) else "file", "metadata": signature(info)}
                if stat.S_ISDIR(info.st_mode): todo.append(path)
    require(found, "empty artifact inventory")
    return found


def target_path(destination, relative):
    parts = relative.split("/")
    for part in parts: component(part)
    path = destination.joinpath(*parts)
    require(path.is_relative_to(destination) and len(str(path)) <= MAX_DESTINATION_PATH, "destination path too long or escaped")
    return path


def file_hash(path, boundary):
    before = metadata(path, boundary)
    require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1, "invalid hash input")
    digest = hashlib.sha256()
    with open(native(path), "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""): digest.update(chunk)
    require(signature(metadata(path, boundary)) == signature(before), "input changed while hashing")
    return digest.hexdigest()


def copy_inventory(source, destination, before, progress):
    require(not os.path.lexists(native(destination)), "destination already exists")
    metadata(destination.parent, ROOT)
    os.mkdir(native(destination))
    for relative, row in sorted(before.items()): target_path(destination, relative)
    for relative, row in sorted(before.items(), key=lambda item: (item[0].count("/"), item[0])):
        if row["kind"] == "directory": os.mkdir(native(target_path(destination, relative)))
    copied = {}
    for relative, row in sorted(before.items()):
        if row["kind"] != "file": continue
        src, dst = source.joinpath(*relative.split("/")), target_path(destination, relative)
        require(signature(metadata(src, R)) == tuple(row["metadata"]), "source changed after inventory")
        metadata(dst.parent, ROOT)
        digest = hashlib.sha256()
        with open(native(src), "rb") as inp, open(native(dst), "xb") as out:
            for chunk in iter(lambda: inp.read(1024 * 1024), b""):
                digest.update(chunk)
                require(out.write(chunk) == len(chunk), "short archive write")
        require(signature(metadata(src, R)) == tuple(row["metadata"]), "source changed during copy")
        copied[relative] = digest.hexdigest()
        require(file_hash(dst, ROOT) == copied[relative], "copied bytes differ")
        progress[relative] = copied[relative]
    require(inventory(source) == before, "source names/metadata changed")
    require(all(file_hash(source.joinpath(*name.split("/")), R) == digest for name, digest in copied.items()), "source hash fence changed")
    require(inventory(source) == before, "source census changed after hash fence")
    final = inventory(destination)
    require({name: row["kind"] for name, row in final.items()} ==
            {name: row["kind"] for name, row in before.items()}, "destination census differs")
    require(all(file_hash(target_path(destination, name), ROOT) == digest for name, digest in copied.items()), "destination hash fence changed")
    require(inventory(destination) == final, "destination census changed after hash fence")
    return copied


def load_dispatcher():
    path = P / "DISPATCHER.py"
    require(sha(read(path, R)) == DISPATCHER_SHA, "original dispatcher drift")
    spec = importlib.util.spec_from_file_location("archive_repair_original_f4", path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


def qualify_copy(d, key, copied, destination, old_record):
    def doc(name):
        require(name in copied, "required artifact missing: " + name)
        data = read(destination.joinpath(*name.split("/")), ROOT)
        require(sha(data) == copied[name], "copied artifact pin drift")
        return json.loads(data)
    label = "FORMAL206-" + key + "-" + SOURCE["head"][:9]
    receipt = doc("receipt.json")
    require(receipt["label"] == label and receipt["exit"] == 0 and receipt["identity"] == "PROVEN_CLEAN_AND_UNCHANGED", "receipt identity/exit")
    require(all(receipt[side][name] == SOURCE[name] for side in ("before", "after") for name in ("head", "tree")), "receipt source")
    require(receipt["before"]["tracked_files"] == receipt["after"]["tracked_files"] == SOURCE["count"]
            and receipt["before"]["tracked_index_sha256"] == receipt["after"]["tracked_index_sha256"], "receipt index")
    mirror = R / ".cache/integration/receipts" / (label + ".json")
    require(sha(read(mirror, R)) == copied["receipt.json"] == old_record["receipt_sha256"], "canonical receipt mismatch")
    summaries = [name for name in copied if name.endswith("/summary.json") or name == "summary.json"]
    require(len(summaries) == 1, "summary count")
    summary = doc(summaries[0])
    if key == "armB":
        inners = [name for name in copied if name.endswith("/router-result.json") or name == "router-result.json"]
        require(len(inners) == 1, "native inner count")
        d.join_native(summary, doc(inners[0]), receipt, target=d.TARGETS["armB"], leg="B", scope=SCOPE, count=SOURCE["count"], label=label)
    else:
        require(receipt["scope"] == {"base": BASE, "delta": False, "required": SCOPE}, "x86 scope")
        require(summary["label"] == label and summary["verdict"] == "GREEN" and not summary["findings"]
                and all(step["exit"] == 0 for step in summary["steps"].values()), "x86 summary")
        d.check_x86_report(summary["steps"]["pytest-B"]["report"])
    return {"receipt_sha256": copied["receipt.json"], "summary_sha256": copied[summaries[0]], "original_data_checks": "PASS"}


def run(review_path, review_sha, run_id):
    require(re.fullmatch(r"[a-z0-9-]{1,8}", run_id), "invalid repair run id")
    metadata(ROOT, R)
    require(ROOT == B / "router-target-selector-b-archive-repair-v1", "unowned repair directory")
    require(Path(str(Path(native(ROOT)).resolve(strict=True)).removeprefix("\\\\?\\")) == ROOT, "repair directory resolved elsewhere")
    destination = ROOT / run_id
    require(len(str(destination)) <= MAX_DESTINATION_PATH and not os.path.lexists(native(destination)), "repair output exists or too long")
    os.mkdir(native(destination))
    state = {"status": "STARTED_UNQUALIFIED_ARCHIVE_REPAIR", "primary_error": None, "after_errors": [],
             "copied": {}, "qualified_copies": {}, "source": SOURCE, "old_results_rewritten": False,
             "component_acceptance": False, "tests_or_gate_executed": False,
             "review": {"path": str(review_path), "sha256": review_sha}, "destination": str(destination)}
    originals, primary = {}, None
    try:
        raw_review = read(review_path, ROOT)
        require(sha(raw_review) == review_sha, "review pin")
        review = json.loads(raw_review)
        require(review["status"] == "CLOSED_C0" and review["helper_sha256"] == sha(read(Path(__file__), ROOT))
                and review["source"] == SOURCE and review["jobs"] == list(JOBS), "archive repair source review")
        d = load_dispatcher()
        release_path = OLD / "RELEASE.json"; originals[release_path] = read(release_path, R)
        release = json.loads(originals[release_path])
        require(release["origin_main"] == release["default_merge_base"] == BASE
                and release["actual_affected_paths"] == SCOPE, "stored source/ref release mismatch")
        controller_path = OLD / "RESULT.json"; originals[controller_path] = read(controller_path, R)
        controller = json.loads(originals[controller_path])
        require(controller["source"] == SOURCE and set(controller["source_after_equal"]) == set(JOBS), "controller source/scope")
        require(controller["owned_chains_drained"] is True and all(controller["source_after_equal"].get(key) for key in JOBS)
                and not controller["finalization_errors"], "B controller not terminal/source-clean")
        expected_failures = {key + " original job unqualified" for key in JOBS}
        require(controller["primary_error"] is not None and controller["primary_error"]["type"] == "RuntimeError"
                and controller["primary_error"]["message"] in expected_failures, "unexpected controller primary error")
        require(all(row["key"] in JOBS and row["error"]["type"] == "RuntimeError"
                    and row["error"]["message"] == row["key"] + " original job unqualified"
                    for row in controller["chain_errors"]), "unexpected controller chain error")
        native_post = controller["native"]["armB"]
        require(native_post["post_qualified"] is True and not native_post["sample_errors"] and not native_post["after_errors"], "native cleanup/sampling debt")
        require(native_post["primary_error"] is None or (native_post["primary_error"]["type"] == "RuntimeError"
                and native_post["primary_error"]["message"] == "armB original job unqualified"), "unexpected native primary error")
        jobs, sources, inventories = {}, {}, {}
        archive_failures = 0
        for key in JOBS:
            for name in ("PROCESS_TERMINAL.json", "RESULT.json"):
                path = OLD / key / name; originals[path] = read(path, R)
            terminal = json.loads(originals[OLD / key / "PROCESS_TERMINAL.json"])
            job = json.loads(originals[OLD / key / "RESULT.json"])
            label = "FORMAL206-" + key + "-" + SOURCE["head"][:9]
            require(terminal["key"] == job["key"] == key and terminal["label"] == job["label"] == label, "original job label/scope")
            require(terminal["exit"] == job["exit"] == 0 and job["primary_error"] is None
                    and terminal["primary_error"] is None and not terminal["finalization_errors"], "nonzero/nonterminal original job")
            require(all(set(error) == {"archive"} and error["archive"]["type"] in ("FileNotFoundError", "OSError")
                        and "[WinError 206]" in error["archive"]["message"]
                        for error in job["finalization_errors"]), "original failure not archive-WinError206-only")
            require(job["qualified"] is (not job["finalization_errors"]), "original qualification contradiction")
            source_records = {}
            for side in ("before", "after"):
                for kind in ("metadata", "hashes"):
                    path = OLD / (key + "-" + side + "." + kind + ".json")
                    originals[path] = read(path, R)
                    source_records[side + "_" + kind] = json.loads(originals[path])
            require(source_records["before_hashes"] == source_records["after_hashes"]
                    and len(source_records["before_hashes"]) == SOURCE["count"], "original RAW source drift")
            require(source_records["before_metadata"] == source_records["after_metadata"]
                    and source_records["before_metadata"]["source"] == SOURCE, "original metadata/index drift")
            require(all(source_records["before_hashes"].get(name) == digest for name, digest in d.SOURCE3.items()), "original source3 drift")
            archive_failures += len(job["finalization_errors"])
            jobs[key] = job
            work = R / ".claude/worktrees" / ("p6-target206-b-full7-b-v1-" + key.lower() + "-" + SOURCE["head"][:9])
            sources[key] = work / ".cache/linux-gate" / ("FORMAL206-" + key + "-" + SOURCE["head"][:9])
            inventories[key] = inventory(sources[key])
            for relative in inventories[key]: target_path(destination / ("x" if key == "x86B" else "n"), relative)
        require(archive_failures > 0, "no archive failure to repair")
        save_new(destination / "SOURCE_INVENTORIES.json", inventories)
        state["source_inventory_sha256"] = sha(read(destination / "SOURCE_INVENTORIES.json", ROOT))
        for key in JOBS:
            copied = {}; state["copied"][key] = copied
            leaf = destination / ("x" if key == "x86B" else "n")
            copy_inventory(sources[key], leaf, inventories[key], copied)
            state["qualified_copies"][key] = qualify_copy(d, key, copied, leaf, jobs[key])
        state["status"] = "ARCHIVE_COPIES_AND_ORIGINAL_B_RECEIPTS_QUALIFIED"
    except BaseException as error:
        primary = error
        state["status"] = "UNQUALIFIED_ARCHIVE_REPAIR"
        state["primary_error"] = {"type": type(error).__name__, "message": str(error)}
    finally:
        state["original_record_pins"] = {str(path): sha(data) for path, data in originals.items()}
        for path, data in originals.items():
            try: require(read(path, R) == data, "original record changed")
            except BaseException as error: state["after_errors"].append({"path": str(path), "type": type(error).__name__, "message": str(error)})
        if state["after_errors"]: state["status"] = "UNQUALIFIED_ARCHIVE_REPAIR"
        try:
            save_new(destination / "RESULT.json", state)
        except BaseException as error:
            if primary is not None:
                primary.add_note("Repair result write failed: " + type(error).__name__ + ": " + str(error))
            else:
                primary = error
            print(json.dumps({"result_write_error": str(error), "primary_error": state["primary_error"],
                              "partial_file_count": sum(len(rows) for rows in state["copied"].values())}))
    if primary is not None:
        raise primary
    require(state["status"] == "ARCHIVE_COPIES_AND_ORIGINAL_B_RECEIPTS_QUALIFIED" and not state["primary_error"], "archive repair unqualified")
    print(json.dumps({"status": state["status"], "result": str(destination / "RESULT.json"),
                      "files": {key: len(rows) for key, rows in state["copied"].items()}}))
    return state


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--review-json", type=Path)
    parser.add_argument("--review-sha256")
    parser.add_argument("--run-id")
    args = parser.parse_args()
    if not args.execute or any(value is None for value in (args.review_json, args.review_sha256, args.run_id)):
        raise SystemExit("PREPARED ONLY: Root review and both terminal B jobs required")
    run(args.review_json, args.review_sha256, args.run_id)
