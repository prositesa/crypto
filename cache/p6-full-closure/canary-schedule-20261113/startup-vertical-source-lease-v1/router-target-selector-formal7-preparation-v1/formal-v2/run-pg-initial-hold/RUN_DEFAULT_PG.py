"""Run original42 DEFAULTFULL only after actual source/reader qualification."""
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import subprocess
import time

P = Path(__file__).parent
D = P / "source-cut-v1"


def pin(path):
    return {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def main(release_path):
    raw_driver = (P / "DISPATCHER.py").read_bytes()
    assert hashlib.sha256(raw_driver).hexdigest() == "f4d6ff4d9ee27eb3b9390776d879a6a52f60e54971af977984ff41150876b209"
    spec = importlib.util.spec_from_file_location("default_pg_source_guard", P / "DISPATCHER.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    release = json.loads(release_path.read_text(encoding="utf-8"))
    assert release["status"] == "CLOSED_C0_FOR_ORIGINAL_DEFAULT_PG"
    frozen = json.loads((D / "FROZEN.json").read_text(encoding="utf-8"))
    cut = frozen["source"]
    assert release["source"] == cut
    work = Path(frozen["worktree"])
    expected = {"origin_main": "c1870cc3b6a8b1e290a5520550bd27fa74c1ea03",
                "default_merge_base": "c1870cc3b6a8b1e290a5520550bd27fa74c1ea03"}
    module.check_refs(cut, expected)
    for reference in release["required_evidence"]:
        module.pinned_json(reference)
    before_metadata = json.loads((D / "BEFORE.metadata.json").read_text(encoding="utf-8"))
    current_index = module.git(work, "ls-files", "--stage", "-z")
    assert hashlib.sha256(current_index).hexdigest() == before_metadata["index_sha256"]
    tools = {P / name: (P / name).read_bytes() for name in module.ORIGINAL}
    assert all(hashlib.sha256(raw).hexdigest() == module.ORIGINAL[path.name] for path, raw in tools.items())
    tool = P / "pregate.py"
    command = [module.PYTHON, "-I", "-B", "-X", "utf8", str(tool), str(work)]
    result_path = D / "DEFAULT_PG_RESULT.json"
    assert not result_path.exists()
    record = {"source": cut, **expected, "worktree": str(work), "command": command,
              "tool_argv": [str(tool), str(work)], "tool_sha256": module.ORIGINAL["pregate.py"],
              "started_utc_ns": time.time_ns(), "exit": None, "primary_error": None, "after_errors": [],
              "before_metadata": pin(D / "BEFORE.metadata.json"), "before_hashes": pin(D / "BEFORE.hashes.json")}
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
            if path.exists():
                record[suffix] = pin(path)
        try:
            after = module.capture(work, cut, D / "AFTER.zip")
            before = json.loads((D / "BEFORE.hashes.json").read_text(encoding="utf-8"))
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
