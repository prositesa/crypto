"""Create pinned supplementary inputs only; never import product code or run tests."""

import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pinned(name, digest):
    path = Path(name).resolve(strict=True)
    if (
        not path.is_relative_to(ROOT)
        or path.is_symlink()
        or path.is_junction()
        or not path.is_file()
    ):
        raise ValueError("explicit regular project file required")
    raw = path.read_bytes()
    if sha(raw) != digest:
        raise ValueError("pinned bytes differ")
    return path, raw, json.loads(raw)


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--canonical", required=True)
parser.add_argument("--canonical-sha", required=True)
parser.add_argument("--plan", required=True)
parser.add_argument("--plan-sha", required=True)
parser.add_argument("--out", required=True)
args = parser.parse_args()
canonical_path, canonical_raw, canonical = pinned(args.canonical, args.canonical_sha)
plan_path, plan_raw, plan = pinned(args.plan, args.plan_sha)
if type(canonical) is not dict or len(canonical) != 945:
    raise ValueError("complete945 map required")
output = Path(args.out).absolute()
if not output.is_relative_to(HERE.parent) or output.resolve() != output:
    raise ValueError("new cache evidence directory required")
output.mkdir(exist_ok=False)
plugin_sha = sha((HERE / "paper_config_proof.py").read_bytes())
results = {}
for leg in ("windows", "linux"):
    selectors = plan["selectors"][leg]
    inputs = {
        "schema": "r11-paper-config-supplement-inputs-v1",
        "leg": leg,
        "canonical": canonical,
        "canonical_path": str(canonical_path)
        if leg == "windows"
        else "/src/" + canonical_path.relative_to(ROOT).as_posix(),
        "canonical_sha256": sha(canonical_raw),
        "plan_sha256": sha(plan_raw),
        "plugin_sha256": plugin_sha,
        "source_root": str(ROOT) if leg == "windows" else "/src",
        "runtime_root": str(ROOT) if leg == "windows" else "/work",
        "platform": "win32" if leg == "windows" else "linux",
        "selectors": selectors,
        "test_modules": list(dict.fromkeys(node.split("::", 1)[0] for node in selectors)),
        "expected_deselection": plan["deselection"][leg],
        **plan["originMaps"][leg],
    }
    path = output / (leg + "-inputs.json")
    raw = (json.dumps(inputs, indent=2) + "\n").encode()
    path.write_bytes(raw)
    results[leg] = {
        "path": str(path),
        "linux_path": "/src/" + path.relative_to(ROOT).as_posix(),
        "sha256": sha(raw),
    }
print(json.dumps({"inputsOnly": True, "runtimeTestsRun": False, "files": results}))
