"""Run original42 DEFAULTFULL only after actual source/reader qualification."""
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import subprocess
import time

P = Path(__file__).parent.parent
D = Path(__file__).parent


def pin(path):
    return {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def main(release_path):
    raw_driver = (P / "SOURCE_GUARD.py").read_bytes()
    assert hashlib.sha256(raw_driver).hexdigest() == "5e27783f8f9fab70693873679e456feac85949edff088a0cfd0d1bf27499f946"
    spec = importlib.util.spec_from_file_location("default_pg_source_guard", P / "SOURCE_GUARD.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    release = json.loads(release_path.read_text(encoding="utf-8"))
    assert release["status"] == "CLOSED_C0_FOR_ORIGINAL_DEFAULT_PG"
    frozen = json.loads((D / "FROZEN.json").read_text(encoding="utf-8"))
    cut = frozen["source"]
    assert release["source"] == cut
    work = Path(frozen["worktree"])
    expected = {"origin_main": "26e25763635393fbf231bfbbd94b194acb3bc5be",
                "default_merge_base": "26e25763635393fbf231bfbbd94b194acb3bc5be"}
    module.check_refs(cut, expected)
    roles = release["required_evidence"]
    assert set(roles) == {"metadata", "git_delegation", "frozen", "windows_input", "reader_admission"}
    proofs = {role: module.pinned_json(reference) for role, reference in roles.items()}
    metadata = proofs["metadata"]
    assert metadata["status"] == "METADATA_READER_ELIGIBLE_ONLY_NOT_PG_OR_INPUT_RELEASE"
    assert next(item["count"] for item in metadata["tree_closure"] if item["commit"] == cut["head"]) == cut["count"]
    assert metadata["context_before"] == metadata["context_after"]
    assert all(metadata["context_before"][key] == cut[key] for key in ("head", "tree"))
    assert metadata["context_before"]["origin_main"] == expected["origin_main"]
    assert metadata["context_before"]["merge_base"] == expected["default_merge_base"]
    assert proofs["git_delegation"]["status"] == "BOUNDED_GIT_DELEGATION207_MEASURED_NOT_PG_RELEASE"
    assert proofs["git_delegation"]["worktree"] == str(work)
    assert proofs["frozen"]["source"] == cut and proofs["frozen"]["initial_ignored_tool_caches_absent"] is True
    assert proofs["windows_input"]["status"] == "QUALIFIED_ACTUAL_207_DELEGATION_BEFORE_READER_ADMISSION_PENDING"
    assert proofs["windows_input"]["source"] == cut and proofs["windows_input"]["exit"] == 0
    assert proofs["reader_admission"]["status"] == "CLOSED_C0"
    assert proofs["reader_admission"]["source"] == cut and proofs["reader_admission"]["original_tools"] == module.ORIGINAL
    before_metadata = json.loads((D / "BEFORE.metadata.json").read_text(encoding="utf-8"))
    current_index = module.git(work, "ls-files", "--stage", "-z")
    assert hashlib.sha256(current_index).hexdigest() == before_metadata["index_sha256"]
    tools = {P / name: (P / name).read_bytes() for name in module.ORIGINAL}
    assert all(hashlib.sha256(raw).hexdigest() == module.ORIGINAL[path.name] for path, raw in tools.items())
    tools[P / "SOURCE_GUARD.py"] = raw_driver
    tools[Path(__file__)] = Path(__file__).read_bytes()
    # Bind physical bytes again at the actual dispatch boundary. The earlier
    # archive stays preserved; a changed tree fails before any original42 read.
    before = module.capture(work, cut, D / "DISPATCH_BEFORE.zip")
    assert before == json.loads((D / "BEFORE.hashes.json").read_text(encoding="utf-8"))
    tool = P / "pregate.py"
    command = [module.PYTHON, "-I", "-B", "-X", "utf8", str(tool), str(work)]
    result_path = D / "DEFAULT_PG_RESULT.json"
    assert not result_path.exists()
    record = {"source": cut, **expected, "worktree": str(work), "command": command,
              "tool_argv": [str(tool), str(work)], "tool_sha256": module.ORIGINAL["pregate.py"],
              "started_utc_ns": time.time_ns(), "exit": None, "primary_error": None, "after_errors": [],
              "before_metadata": pin(D / "DISPATCH_BEFORE.metadata.json"), "before_hashes": pin(D / "DISPATCH_BEFORE.hashes.json"),
              "orchestration_pins": {path.name: hashlib.sha256(raw).hexdigest() for path, raw in tools.items()}}
    process = None
    module.save(D / "DEFAULT_PG_START.json", record)
    try:
        with (D / "DEFAULT_PG.stdout").open("wb") as stdout, (D / "DEFAULT_PG.stderr").open("wb") as stderr:
            process = subprocess.Popen(command, stdout=stdout, stderr=stderr)
            module.save(D / "DEFAULT_PG_PROCESS.json", {"pid": process.pid})
            record["exit"] = process.wait()
    except BaseException as error:
        record["primary_error"] = module.error_record(error)
    finally:
        if process is not None and record["exit"] is None:
            try:
                record["exit"] = process.wait()
            except BaseException as error:
                record["after_errors"].append({"wait": module.error_record(error)})
        record["ended_utc_ns"] = time.time_ns()
        for suffix in ("stdout", "stderr"):
            path = D / ("DEFAULT_PG." + suffix)
            try:
                if path.exists():
                    record[suffix] = pin(path)
            except BaseException as error:
                record["after_errors"].append({"artifact": suffix, "error": module.error_record(error)})
        try:
            after = module.capture(work, cut, D / "AFTER.zip")
            assert after == before
            module.check_refs(cut, expected)
            module.check_tools(tools)
            record["after_metadata"] = pin(D / "AFTER.metadata.json")
            record["after_hashes"] = pin(D / "AFTER.hashes.json")
            record["source_before_after_equal"] = True
        except BaseException as error:
            record["after_errors"].append({"source": module.error_record(error)})
        module.save(result_path, record)
    print(json.dumps({"exit": record["exit"], "primary_error": record["primary_error"],
                      "after_errors": record["after_errors"], "result": str(result_path)}))
    return 0 if record["exit"] == 0 and not record["primary_error"] and not record["after_errors"] else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--release-json", type=Path)
    args = parser.parse_args()
    if not args.execute or args.release_json is None:
        raise SystemExit("PREPARATION ONLY: reader qualification release required")
    raise SystemExit(main(args.release_json))
