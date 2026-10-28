"""Shared deterministic controls; no project imports, Docker or pytest execution."""
import ast
import hashlib
import importlib.util
import json
import os
import re
import stat
import sys
from pathlib import Path, PurePosixPath

PAYLOAD_SHA = "91225c58b77518bd855b44486e6b295ed499adba0faa89251d8b1a3328292f11"
TARGETS = {
    "src/trader_safebox/data/allowlist/binance.json": "3cc3059f5d371ba0426775998040852736310d657ad3e7f1a22f395135d0db7b",
    "src/trader_safebox/data/allowlist/bybit.json": "32894c681cc72a21b58c8448fbe4880bb053d1a3fdf8243d32375868db39ab49",
    "src/trader_safebox/data/allowlist/kraken.json": "e5b588ce063db64ee41f7f237e53f7e22cfe799cd5100d3982eb597830eda511",
    "src/trader_safebox/data/allowlist/okx.json": "01e463789ff64bfa26cfd1dc0e80de867cabf8f068ee251e4381e882ab3c517d",
    "src/trader_safebox/venues/common.py": "619f9521da7c83da8b938966be4f5d541ebb6fca6b7506b03a5ebb3ecb923ebd",
    "tests/safebox/frozen/test_allowlist_pins_binance.py": "9353b25fc4a9d5c9c40a4b4b3eee52158200d009ade977c74ba09f74aa442085",
}
BUNDLE = ("controller.py", "inner.py", "strict_plugin.py", "si2_common.py")

def require(condition, message):
    if not condition:
        raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))

def gate_module(source):
    name = "si2_frozen_linux_gate"
    spec = importlib.util.spec_from_file_location(name, source / "scripts/linux_gate.py")
    require(spec is not None and spec.loader is not None, "gate import spec")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module

def inventory(root, pruned):
    result = {}
    for current, directories, names in os.walk(root, followlinks=False):
        directories[:] = sorted(set(directories) - set(pruned))
        for name in directories:
            require(not (Path(current) / name).is_symlink(), "source directory symlink")
        for name in sorted(names):
            path = Path(current) / name
            require(stat.S_ISREG(path.lstat().st_mode) and not path.is_symlink(), "nonregular source")
            result[path.relative_to(root).as_posix()] = sha(path.read_bytes())
    return result

def verify_pins(root, pins):
    for name, digest in pins.items():
        path = root / name
        require(path.is_relative_to(root) and not path.is_symlink() and path.is_file(), "invalid pinned file: " + name)
        require(sha(path.read_bytes()) == digest, "pin mismatch: " + name)

def payload_at(path):
    require(sha(path.read_bytes()) == PAYLOAD_SHA, "original mutation payload changed")
    payload = load(path)
    items = payload["mutations"]
    require(len(items) == 44 and len({x["id"] for x in items}) == 44, "44 unique mutants required")
    require({e["file"] for x in items for e in x["edits"]} == set(TARGETS), "six exact targets required")
    selectors = sorted({s for item in items for s in item["tests"]})
    require(len(selectors) == 57, "57 original literal selectors required")
    return payload, selectors

def node_matches(node, selector):
    return node == selector or node.startswith(selector + "[")

def selector_ast(source, selector):
    path, _, node = selector.partition("::")
    target = source / path
    require(target.is_relative_to(source) and target.is_file(), "unknown selected path: " + path)
    tree = ast.parse(target.read_text(encoding="utf-8"), filename=path)
    for function in ast.walk(tree):
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in function.decorator_list:
            if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "parametrize"):
                continue
            names = dec.args[0] if dec.args else next((k.value for k in dec.keywords if k.arg == "argnames"), None)
            if isinstance(names, ast.Constant) and isinstance(names.value, str):
                values = [s.strip() for s in names.value.split(",")]
            elif isinstance(names, (ast.Tuple, ast.List)):
                values = [x.value for x in names.elts if isinstance(x, ast.Constant)]
            else:
                continue
            require("request" not in values, "pytest reserved parameter request: " + path)
    require(bool(node) and "::" not in node, "function-only SI2 selector expected")
    name = node.split("[", 1)[0]
    require(sum(isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)) and x.name == name for x in tree.body) == 1,
            "unknown literal function: " + selector)

def edit_bytes(original, edit):
    if edit["type"] == "text":
        text = original.decode("utf-8")
        needle = edit["old"]
        occurrence = int(edit.get("occurrence", "0"))
        require(text.count(needle) > occurrence >= 0, "missing text mutation anchor")
        if occurrence == 0:
            require(text.count(needle) == 1, "ambiguous text mutation anchor")
        start = -1
        for _ in range(occurrence + 1):
            start = text.index(needle, start + 1)
        data = (text[:start] + edit["new"] + text[start + len(needle):]).encode("utf-8")
    else:
        require(edit["type"] == "json", "unsupported original mutation type")
        doc = json.loads(original.decode("utf-8"))
        def row(row_id):
            return next(x for x in doc["rows"] if x["id"] == row_id)
        def spec(row_id, name):
            return row(row_id)["params"][name]
        def rule(row_id, why):
            matches = [x for x in row(row_id)["rules"] if x["why"].startswith(why)]
            require(len(matches) == 1, "ambiguous mutation JSON rule")
            return matches[0]
        exec(compile(edit["python"], "<original-pinned-json-mutation>", "exec"), {"doc": doc, "row": row, "spec": spec, "rule": rule})
        data = (json.dumps(doc, indent=1, ensure_ascii=True) + "\n").encode("utf-8")
    require(data != original, "mutation made no byte change")
    if edit["file"].endswith(".py"):
        ast.parse(data.decode("utf-8"), filename=edit["file"])
    return data

def mutated_files(source, item):
    changed = {}
    for edit in item["edits"]:
        name = edit["file"]
        require(name in TARGETS, "nonowned mutation target")
        original = changed.get(name, (source / name).read_bytes())
        changed[name] = edit_bytes(original, edit)
    return changed

def qualify(report, observation, code, expected, *, kill):
    problems = []
    outcomes = report.get("outcomes", {})
    if observation.get("exit_status") != code:
        problems.append("control recorder exit mismatch")
    if code != (1 if kill else 0) or report.get("exit_status") != code:
        problems.append("unexpected pytest exit")
    if any(value for key, value in outcomes.items() if key not in {"passed", "failed"}):
        problems.append("collection/error/skip/xfail outcome")
    if report.get("deselected") != 0 or report.get("skips"):
        problems.append("skip or deselection")
    collected = observation.get("collected", [])
    calls = observation.get("calls", [])
    if len(collected) != len(set(collected)) or set(collected) != set(expected):
        problems.append("collected identity differs")
    if len(calls) != len(expected) or {c.get("id") for c in calls} != set(expected):
        problems.append("call identity differs")
    if any(c.get("outcome") not in {"passed", "failed"} for c in calls):
        problems.append("nonterminal call outcome")
    failed = [c for c in calls if c.get("outcome") == "failed"]
    recorded = report.get("failures", [])
    if outcomes.get("passed", 0) != sum(c.get("outcome") == "passed" for c in calls):
        problems.append("passed outcome recorder mismatch")
    if kill:
        if not failed or outcomes.get("failed", 0) != len(failed):
            problems.append("no named assertion failure")
        if any(not c.get("assertion_failure", False) for c in failed):
            problems.append("unexpected exception is not a causal assertion kill")
        if any(f.get("kind") != "failed" or f.get("id") not in {c.get("id") for c in failed} for f in recorded):
            problems.append("unrelated recorded failure")
        if len(recorded) != len(failed):
            problems.append("failure recorder mismatch")
    elif failed or recorded or outcomes.get("passed", 0) != len(expected):
        problems.append("restored baseline is not completely green")
    return problems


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
