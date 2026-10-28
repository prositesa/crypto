"""Cache-only stdlib identity and exact recorder qualification; no project imports."""
import hashlib
import json
import os
import re
import stat
from pathlib import Path, PurePosixPath
BUNDLE = ("common.py", "observer.py", "inner.py", "run_qualification.py", "selectors.json")
HEAD = "3b13f7be9db898dde5c4efc4bc596c92f260a693"
MANIFEST_SHA = "125b88c626f7dd2ec8b5da82c4420ecde9c0604f32e2aa1c86397b24b0fcbdf9"
ZIP_SHA = "ad1186975a742c9262cff53fbe087cfa63c5e86bfdf31a61a04a245189964cca"
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
def require(ok, message):
    if not ok:
        raise ValueError(message)
def sha(data):
    return hashlib.sha256(data).hexdigest()
def load(path):
    return json.loads(path.read_text(encoding="utf-8"))
def write(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
def verify(root, pins):
    for name, digest in pins.items():
        path = root / name
        require(path.is_relative_to(root) and path.is_file() and not path.is_symlink() and sha(path.read_bytes()) == digest, "pin mismatch: " + name)
def inventory(root, pruned):
    result = {}
    for current, directories, files in os.walk(root, followlinks=False):
        directories[:] = sorted(set(directories) - set(pruned))
        for name in directories:
            require(not (Path(current) / name).is_symlink(), "directory symlink")
        for name in files:
            path = Path(current) / name
            require(stat.S_ISREG(path.lstat().st_mode) and not path.is_symlink(), "special source file")
            result[path.relative_to(root).as_posix()] = sha(path.read_bytes())
    return result
def normalize_recorders(report, observation, expected_inventory):
    """Bind relative pytest IDs to observed native item paths; never suffix-match."""
    root = observation.get("pytest_root")
    config = observation.get("pytest_config", {})
    allowed = {".": "pyproject.toml", "tests/safebox": "tests/safebox/pytest.ini"}
    require(root in allowed and config.get("path") == allowed[root], "unqualified pytest root/config")
    require(config["path"] in expected_inventory and bool(re.fullmatch("[0-9a-f]{64}", config.get("sha256", ""))) and config["sha256"] == expected_inventory[config["path"]], "pytest config source identity differs")
    collected = observation.get("collected", [])
    origins = observation.get("node_origins", {})
    require(isinstance(collected, list) and len(collected) == len(set(collected)) and set(origins) == set(collected), "raw node origin bijection differs")
    mapped = {}
    for raw in collected:
        origin = origins[raw]
        path = origin.get("path")
        require(isinstance(path, str) and "\\" not in path and not PurePosixPath(path).is_absolute() and ".." not in PurePosixPath(path).parts and PurePosixPath(path).as_posix() == path, "unsafe node source path")
        require(path in expected_inventory and path.startswith("tests/") and path.endswith(".py") and bool(re.fullmatch("[0-9a-f]{64}", origin.get("sha256", ""))) and origin["sha256"] == expected_inventory[path], "actual node file is not the exact trial source")
        prefix = "" if root == "." else root + "/"
        require(path.startswith(prefix), "actual test is outside observed pytest root")
        filename, sep, suffix = raw.partition("::")
        require(sep and suffix and filename == path[len(prefix):], "raw node path is not relative to actual observed root")
        mapped[raw] = path + "::" + suffix
    require(len(set(mapped.values())) == len(mapped), "canonical node identity collision")
    normal_observation = json.loads(json.dumps(observation))
    normal_observation["raw_to_canonical"] = mapped
    normal_observation["collected"] = [mapped[n] for n in collected]
    for call in normal_observation.get("calls", []):
        require(call.get("id") in mapped, "call missing exact collected origin")
        call["id"] = mapped[call["id"]]
    normal_report = json.loads(json.dumps(report))
    for failure in normal_report.get("failures", []):
        require(failure.get("id") in mapped, "official failure missing exact collected origin")
        failure["id"] = mapped[failure["id"]]
    return normal_report, normal_observation

def qualify_green(report, observation, selectors):
    require(report.get("exit_status") == observation.get("exit_status") == 0, "pytest/control exit not0")
    require(report.get("deselected") == 0 and not report.get("failures") and not report.get("skips"), "failure/skip/deselection")
    ids = observation.get("collected", [])
    require(ids and len(ids) == len(set(ids)), "empty/duplicate collection")
    matches = lambda node, selector: node == selector or node.startswith(selector + "[")
    require(all(any(matches(node, s) for s in selectors) for node in ids), "unrelated collected node")
    require(all(any(matches(node, s) for node in ids) for s in selectors), "requested selector unexercised")
    calls = observation.get("calls", [])
    require(len(calls) == len(ids) and {c.get("id") for c in calls} == set(ids) and all(c.get("outcome") == "passed" for c in calls), "missing/duplicate/nonpassing CALL")
    require(report.get("outcomes") == {"passed": len(ids)}, "official outcomes do not match exact passing CALLs")
    return {"passed": len(ids), "requested_selectors": len(selectors), "canonical_node_ids": ids}
