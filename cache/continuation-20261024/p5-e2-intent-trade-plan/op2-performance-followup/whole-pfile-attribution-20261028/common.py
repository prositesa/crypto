"""Stdlib-only source and diagnostic proof controls; no project imports."""
import ast
import hashlib
import importlib.util
import json
import os
import re
import stat
import sys
from pathlib import Path

PRUNED = frozenset({".git", ".venv", ".cache", "_wf", ".pytest_cache", ".hypothesis", ".import_linter_cache", "__pycache__", ".mypy_cache", ".ruff_cache"})
FILES = ("run_whole_pfile.py", "inner.py", "child.py", "common.py", "static_checks.py")

def require(value, why):
    if not value:
        raise ValueError(why)

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def save(path, value):
    with Path(path).open("x", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(value, indent=2, ensure_ascii=True) + "\n")

def inventory(root, pruned=PRUNED):
    root = Path(root)
    result = {}
    for current, directories, names in os.walk(root, followlinks=False):
        directories[:] = sorted(set(directories) - set(pruned))
        require(not any((Path(current) / n).is_symlink() for n in directories), "directory symlink")
        for name in sorted(names):
            path = Path(current) / name
            require(stat.S_ISREG(path.lstat().st_mode) and not path.is_symlink(), "nonregular input")
            result[path.relative_to(root).as_posix()] = sha(path)
    return result

def packet(here, expected=None):
    here = Path(here)
    if expected is not None:
        require(sha(here / "bundle.json") == expected, "bundle identity")
    bundle = read(here / "bundle.json")
    require(set(bundle["helpers"]) == set(FILES), "complete five-file helper bundle")
    require(all(sha(here / n) == h for n, h in bundle["helpers"].items()), "helper identity")
    require(sha(here / "payload.json") == bundle["payload_sha256"], "payload identity")
    require(sha(here / "claim.json") == bundle["claim_sha256"], "claim identity")
    return bundle, read(here / "payload.json")

def gate_module(source):
    spec = importlib.util.spec_from_file_location("whole_pfile_frozen_gate", Path(source) / "scripts/linux_gate.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    require(module.PRUNED_DIRECTORIES == PRUNED, "official prune policy")
    return module

def frozen(payload, archive=None):
    archive = Path(archive or payload["archive"])
    require(sha(archive / "manifest.json") == payload["manifest_sha256"], "manifest identity")
    require(sha(archive / "source.zip") == payload["ZIP_sha256"], "archive ZIP identity")
    manifest = read(archive / "manifest.json")
    require(manifest["head"] == payload["source_head"] and manifest["archive_sha256"] == payload["ZIP_sha256"], "archive metadata")
    require(len(manifest["files"]) == payload["source_files"], "complete source count")
    require(inventory(archive / "source") == manifest["files"], "complete source namespace")
    require(sha(archive / "source/scripts/linux_gate.py") == payload["gate_sha256"], "original gate")
    return manifest

def selector_preflight(source, payload):
    path = Path(source) / payload["Pfile"]
    require(sha(path) == payload["Pfile_sha256"], "original Pfile")
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=payload["Pfile"])
    tests = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")]
    require([n.name for n in tests] == payload["property_names"], "all seven original literal functions")
    require(len(tests) == 7 and len(set(payload["selectors"])) == 7, "seven unique selectors")
    require(payload["selectors"] == [payload["Pfile"] + "::" + n.name for n in tests], "selector AST")
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute) or node.func.attr != "parametrize":
            continue
        names = node.args[0] if node.args else next((k.value for k in node.keywords if k.arg == "argnames"), None)
        if isinstance(names, ast.Constant) and isinstance(names.value, str):
            values = [x.strip() for x in names.value.split(",")]
        elif isinstance(names, (ast.Tuple, ast.List)):
            values = [x.value for x in names.elts if isinstance(x, ast.Constant)]
        else:
            raise ValueError("dynamic literal parametrize needs explicit review")
        require("request" not in values, "reserved pytest request parameter")
    return {n.name: sorted({n.lineno, min([d.lineno for d in n.decorator_list] or [n.lineno])}) for n in tests}

def statistics_counts(text):
    phase = None
    rows = []
    for line in text.splitlines():
        match = re.fullmatch(r"  - during (\w+) phase \([^\n]+ seconds\):", line)
        if match:
            phase = match[1]
        match = re.fullmatch(r"    - (\d+) passing, (\d+) failing, and (\d+) invalid test cases", line)
        if match:
            rows.append({"phase": phase, "valid": int(match[1]), "failing": int(match[2]), "invalid": int(match[3])})
    return rows

def valid_statistics(entries, selectors):
    if len(entries) != 7 or {r["nodeid"] for r in entries} != set(selectors):
        return False
    for entry in entries:
        rows = statistics_counts(entry["text"])
        generated = [r for r in rows if r["phase"] == "generate"]
        if len(generated) != 1 or generated[0]["valid"] != 100 or any(r["failing"] for r in rows):
            return False
    return True

def exact_code_rows(profile, code):
    return [entry for entry in profile.getstats() if entry.code is code]
