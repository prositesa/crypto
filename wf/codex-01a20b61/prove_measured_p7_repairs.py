"""Checked-commit preflight over the actual bounded repair and its static evidence."""

import argparse
import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location("owned_repair_plan", Path(__file__).with_name("adopt_measured_p7_repairs.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
parser = argparse.ArgumentParser()
parser.add_argument("--repo", type=Path, required=True)
parser.add_argument("--head", required=True)
args = parser.parse_args()
kind, item = next((name, value) for name, value in module.CASES.items() if value["repo"].resolve() == args.repo.resolve())
if args.head != item["head"] or module.git(args.repo, "rev-parse", "HEAD").decode().strip() != args.head:
    raise RuntimeError("Require exact declared parent")
raw = (args.repo / item["path"]).read_bytes()
if module.digest(raw) != item["after"]:
    raise RuntimeError("Actual source changed after bounded proof")
static = json.loads((item["output"] / "STATIC.json").read_bytes())
if static["status"] != "GREEN" or len(static["rows"]) != 3 or any(r["exit"] for r in static["rows"]):
    raise RuntimeError("Require actual Ruff/format/strictMypy GREEN")
allowed = {item["path"], "docs/HANDOFF.md", "docs/spec/mistakes-ledger.md"}
for arguments in (("diff", "--name-only"), ("diff", "--cached", "--name-only")):
    if not set(module.git(args.repo, *arguments).decode().splitlines()) <= allowed:
        raise RuntimeError("Preserve paths outside the owned source repair")
if kind == "entry":
    original = module.git(args.repo, "show", args.head + ":" + item["path"])
    if module.native_literal(original) != module.native_literal(raw):
        raise RuntimeError("Historical native program changed")
print(json.dumps({"status": "EXACT_OWNED_SOURCE_AND_STATIC_GREEN", "kind": kind, "sha256": module.digest(raw)}))
