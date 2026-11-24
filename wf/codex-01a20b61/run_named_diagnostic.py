"""Check current collected function names before invoking the unchanged DIAG runner."""
import argparse
import ast
import json
from pathlib import Path
import subprocess
import sys

C = Path("C:/Users/NSDAA/CRYPTO")
parser = argparse.ArgumentParser()
parser.add_argument("source", type=Path)
parser.add_argument("label")
parser.add_argument("--head", required=True)
parser.add_argument("--check-only", action="store_true")
parser.add_argument("selectors", nargs="+")
args = parser.parse_args()
assert subprocess.check_output(["git", "-C", str(args.source), "rev-parse", "HEAD"]).decode().strip() == args.head
assert not subprocess.check_output(["git", "-C", str(args.source), "status", "--porcelain"])
for selector in args.selectors:
    parts = selector.split("::")
    file = args.source / parts[0]
    if not parts[0].startswith("tests/") or not file.is_file() or file.suffix != ".py":
        raise ValueError("Expected an actual narrow test module: " + selector)
    tree = ast.parse(file.read_text(encoding="utf-8"))
    body = tree.body
    for part in parts[1:]:
        if "[" in part:
            raise ValueError("Use the original proven literal parameter selector preparation, not this function-name helper")
        found = [node for node in body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == part]
        if len(found) != 1:
            raise ValueError("Current source has no unique selected test name: " + selector)
        body = found[0].body
print(json.dumps({"status": "CURRENT_TEST_NAMES_CHECKED", "head": args.head,
                  "label": args.label, "selectors": args.selectors,
                  "qualification": False}), flush=True)
if not args.check_only:
    command = [sys.executable, "-I", str(C / "_wf/claude-85437152/qualify.py"),
               str(args.source), args.label, "--leg", "B", "--diagnostic", "--", *args.selectors]
    raise SystemExit(subprocess.run(command, cwd=C).returncode)
