"""Prepare finite risk-instrument cache runners only; never execute pytest/Docker/product code."""
from __future__ import annotations
import ast
from datetime import datetime, timezone
import difflib
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
SCOPE_SHA = "e92e88382ac6fd946a0df979cb549d2913b1f43ec4fb6f0aa3ecc313178d3fa4"
PARENTS = {
    "windows": ("check_virtual_account_windows.py", "66e4effe437855a5ae2ba1b92547718f05d8361ce059c2564a314d74306da138"),
    "linux": ("check_virtual_account_linux.py", "0c7e1d0b02986aebcd14c12b4a7ddde7819aaea00ddcf5497a7e7e70903f03d6"),
}
NEW_TEST = "tests/unit/ctl/test_risk_instrument_source.py"
SCOPE = ("Historical native risk-listing custody and finite actual client/parser/market siblings only; "
         "HOST_UTC_UNMAPPED, no current InstrumentSource, guard, complete69, ENTRY, durable recovery or fullR11 acceptance")

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def write(path: Path, raw: bytes) -> None:
    with path.open("xb") as stream:
        stream.write(raw)

def put(tree: ast.Module, name: str, expression: str) -> None:
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(x, ast.Name) and x.id == name for x in node.targets):
            node.value = ast.parse(expression, mode="eval").body
            return
    raise ValueError("missing actual parent assignment: " + name)

class CanonicalAndLabels(ast.NodeTransformer):
    def visit_Constant(self, node: ast.Constant) -> ast.Constant:
        if type(node.value) is int and node.value in (933, 940):
            return ast.copy_location(ast.Constant({933: 940, 940: 941}[node.value]), node)
        if type(node.value) is str:
            value = re.sub(r"(?<!\d)(933|940)(?!\d)", lambda m: {"933": "940", "940": "941"}[m[0]], node.value)
            value = value.replace("virtual-account", "risk-instrument")
            value = value.replace("Flat risk-instrument genesis and finite affected siblings only; no guard, settlement, full69, ENTRY, durable recovery or fullR11 acceptance", SCOPE)
            return ast.copy_location(ast.Constant(value), node)
        return node

def decoded_child(tree: ast.Module) -> str:
    matches = [ast.literal_eval(n.value) for n in ast.walk(tree)
               if isinstance(n, ast.Assign) and any(isinstance(x, ast.Name) and x.id == "child" for x in n.targets)]
    if len(matches) != 1:
        raise ValueError("exact one actual child literal required")
    return matches[0]

def main() -> int:
    scope_path = HERE / "risk-instrument-runner-scope-proposal.json"
    if sha(scope_path.read_bytes()) != SCOPE_SHA:
        raise ValueError("reviewed scope changed")
    scope = json.loads(scope_path.read_bytes())
    production = scope["actual_production_origin_proposal"]
    auxiliary = {name: row["path"] for name, row in scope["auxiliary_post_collection_origin_proposal"].items()}
    genesis = scope["genesis9_mandatory_unchanged_freeze_pins"]
    if len(production) != 32 or len(auxiliary) != 8 or len(genesis) != 9:
        raise ValueError("literal reviewed origin/genesis scope differs")
    for relative, expected in genesis.items():
        if sha((ROOT / relative).read_bytes()) != expected:
            raise ValueError("unchanged genesis pin differs: " + relative)
    directory = HERE / "risk-instrument-runner-preparation"
    outputs = {osname: HERE / ("check_risk_instrument_" + osname + ".py") for osname in PARENTS}
    if directory.exists() or any(path.exists() for path in outputs.values()):
        raise FileExistsError("exclusive new preparation outputs already exist")
    prepared = {}
    for osname, (name, expected) in PARENTS.items():
        original = (HERE / name).read_bytes()
        if sha(original) != expected:
            raise ValueError("actual reviewed parent changed: " + name)
        tree = ast.parse(original.decode("utf-8"))
        tree = CanonicalAndLabels().visit(tree)
        tree.body[0].value = ast.Constant("One isolated " + osname + " run of historical native risk-listing custody and finite affected siblings.")
        selectors = tuple(scope["selectors"][osname])
        modules = tuple(dict.fromkeys(node.split("::", 1)[0] for node in selectors))
        if len(modules) != (6 if osname == "windows" else 8):
            raise ValueError("reviewed selected module count differs")
        files = tuple(dict.fromkeys((*production.values(), *auxiliary.values(), *modules, *genesis)))
        put(tree, "PRODUCTION", repr(production))
        put(tree, "AUXILIARY", repr(auxiliary))
        put(tree, "NEW_FILES", "frozenset(" + repr((NEW_TEST,)) + ")")
        put(tree, "TEST_MODULES", repr(modules))
        put(tree, "TESTS", repr(selectors))
        put(tree, "EXPECTED_DESELECTION", "()")
        put(tree, "FILES" if osname == "windows" else "PINNED_FILES", repr(files))
        if osname == "linux":
            put(tree, "LABEL", repr("r11-risk-instrument-import-recheck"))
        ast.fix_missing_locations(tree)
        raw = (ast.unparse(tree) + "\n").encode("utf-8")
        parsed = ast.parse(raw.decode("utf-8"))
        child = decoded_child(parsed)
        ast.parse(child)
        if "/tmp/risk-instrument-pycache" not in child or "virtual-account" in child:
            raise ValueError("child cache namespace not updated")
        prepared[osname] = {"original": original, "raw": raw, "child": child, "files": files,
                            "selectors": selectors, "modules": modules, "path": outputs[osname]}
    if prepared["windows"]["child"] != prepared["linux"]["child"]:
        raise ValueError("actual semantic child differs between OS")
    directory.mkdir(exist_ok=False)
    receipt = {"schema": "risk-instrument-runner-preparation-v1", "utc": datetime.now(timezone.utc).isoformat(),
               "status": "CACHE_ONLY_AST_PREPARATION_NOT_RUNNERS_EXECUTED", "scope_sha256": SCOPE_SHA,
               "generator_sha256": sha(Path(__file__).read_bytes()), "wrappers": {}, "canonical_base": 940,
               "canonical_total": 941, "new_files": [NEW_TEST], "genesis9_unchanged": genesis,
               "actual_case_counts": "UNKNOWN", "root_only_execution": True,
               "limits": "No product imports/tests/Docker/Git/sync; actual source4/test1 final pins and adoption remain pending."}
    for osname, item in prepared.items():
        write(directory / ("parent-" + osname + ".py"), item["original"])
        write(item["path"], item["raw"])
        write(directory / (osname + "-child.py"), item["child"].encode("utf-8"))
        delta = "".join(difflib.unified_diff(item["original"].decode().splitlines(True), item["raw"].decode().splitlines(True),
                                          fromfile=PARENTS[osname][0], tofile=item["path"].name))
        write(directory / (osname + ".diff"), delta.encode("utf-8"))
        receipt["wrappers"][osname] = {"path": str(item["path"]), "sha256": sha(item["raw"]),
            "parent": PARENTS[osname][0], "parent_sha256": PARENTS[osname][1],
            "production": production, "auxiliary": auxiliary, "pin_only_genesis": list(genesis),
            "selectors": item["selectors"], "test_modules": item["modules"], "files": item["files"],
            "external_path_count": len(item["files"]), "expected_deselection": [],
            "decoded_child_sha256": sha(item["child"].encode())}
    write(directory / "receipt.json", (json.dumps(receipt, indent=2) + "\n").encode("utf-8"))
    print(json.dumps({"receipt": str(directory / "receipt.json"), "sha256": sha((directory / "receipt.json").read_bytes()),
                      "wrappers": {k: {"sha256": v["sha256"], "external_paths": v["external_path_count"]}
                                   for k, v in receipt["wrappers"].items()}}))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
