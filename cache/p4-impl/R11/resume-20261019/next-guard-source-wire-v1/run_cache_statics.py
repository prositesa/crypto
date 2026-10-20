"""Cache-only Ruff/format/AST proof; never import candidate product code or run tests."""
import ast
from datetime import datetime, timezone
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
input_raw = (HERE / "static-inputs.json").read_bytes()
settings = json.loads(input_raw)
ROOT = Path(settings["root"])
sha = lambda raw: hashlib.sha256(raw).hexdigest()
OUT = HERE / ("statics-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
OUT.mkdir()
actual = {name: (ROOT / name).read_bytes() for name in settings["targets"]}
assert {name: sha(raw) for name, raw in actual.items()} == settings["preimages"]
assert sha((HERE / "actual-preupgrade-receipt.json").read_bytes()) == settings["actualBaselineReceipt_sha256"]
ruff = str(ROOT / ".venv/Scripts/ruff.exe")
steps = []
for index, name in enumerate(settings["targets"]):
    candidate = HERE / "candidate" / name
    before = candidate.read_bytes()
    (OUT / (str(index) + ".first-input.py")).write_bytes(before)
    for stage, args in (("first-check", ["check"]), ("first-format", ["format", "--check"])):
        command = [ruff, *args, "--config", str(ROOT / "pyproject.toml"), "--stdin-filename", name, "-"]
        done = subprocess.run(command, cwd=ROOT, input=before, capture_output=True, timeout=120)
        (OUT / f"{index}-{stage}.stdout").write_bytes(done.stdout)
        (OUT / f"{index}-{stage}.stderr").write_bytes(done.stderr)
        steps.append({"file": name, "stage": stage, "exit": done.returncode, "command": command})
    command = [ruff, "check", "--fix", "--config", str(ROOT / "pyproject.toml"), "--stdin-filename", name, "-"]
    fixed = subprocess.run(command, cwd=ROOT, input=before, capture_output=True, timeout=120)
    (OUT / f"{index}-safe-fix.stderr").write_bytes(fixed.stderr)
    (OUT / f"{index}-safe-fix.stdout").write_bytes(fixed.stdout)
    assert fixed.returncode == 0, fixed.stderr.decode()
    command = [ruff, "format", "--config", str(ROOT / "pyproject.toml"), "--stdin-filename", name, "-"]
    formatted = subprocess.run(command, cwd=ROOT, input=fixed.stdout, capture_output=True, timeout=120)
    assert formatted.returncode == 0, formatted.stderr.decode()
    candidate.write_bytes(formatted.stdout)
    for stage, args in (("final-check", ["check"]), ("final-format", ["format", "--check"])):
        command = [ruff, *args, "--config", str(ROOT / "pyproject.toml"), "--stdin-filename", name, "-"]
        checked = subprocess.run(command, cwd=ROOT, input=candidate.read_bytes(), capture_output=True, timeout=120)
        (OUT / f"{index}-{stage}.stdout").write_bytes(checked.stdout)
        (OUT / f"{index}-{stage}.stderr").write_bytes(checked.stderr)
        steps.append({"file": name, "stage": stage, "exit": checked.returncode, "command": command})
        assert checked.returncode == 0, checked.stdout.decode() + checked.stderr.decode()
def dump(value):
    return ast.dump(value, include_attributes=False)
def definitions(tree):
    return {item.name: item for item in tree.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
candidates = {name: (HERE / "candidate" / name).read_bytes() for name in settings["targets"]}
proof = {}
for name, raw in candidates.items():
    old_text, new_text = actual[name].decode(), raw.decode()
    old_tree, new_tree = ast.parse(old_text), ast.parse(new_text)
    old_defs, new_defs = definitions(old_tree), definitions(new_tree)
    assert set(old_defs) <= set(new_defs)
    exact = []
    for key, old in old_defs.items():
        new = new_defs[key]
        if key == "CeilingView" and name.startswith("src/"):
            old_band = next(item for item in old.body if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name) and item.target.id == "band_tol_bps")
            new_band = next(item for item in new.body if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name) and item.target.id == "band_tol_bps")
            assert dump(new_band.annotation) == dump(ast.parse("Decimal | BandToleranceRule", mode="eval").body)
            new_band.annotation = old_band.annotation
            assert dump(old) == dump(new)
        elif key == "every_sample" and name.endswith("samples.py"):
            old_return, new_return = old.body[-1], new.body[-1]
            assert isinstance(old_return, ast.Return) and isinstance(new_return, ast.Return)
            assert isinstance(old_return.value, ast.Tuple) and isinstance(new_return.value, ast.Tuple)
            assert dump(new_return.value.elts[-1]) == dump(ast.parse("band_tolerance_rule()", mode="eval").body)
            new_return.value.elts.pop()
            assert dump(old) == dump(new)
        else:
            assert dump(old) == dump(new), (name, key)
            assert ast.get_source_segment(old_text, old) == ast.get_source_segment(new_text, new), (name, key, "source")
            exact.append(key)
    assert [dump(n) for node in old_defs.values() for n in ast.walk(node) if isinstance(n, ast.Assert)] == [dump(n) for key in old_defs for n in ast.walk(new_defs[key]) if isinstance(n, ast.Assert)]
    proof[name] = {"allOldNamesPreserved": True, "oldDefinitions": len(old_defs), "exactOldDefinitionSourceAndAST": exact, "newDefinitions": sorted(set(new_defs)-set(old_defs)), "authorizedOldChanges": [key for key in old_defs if key not in exact], "allOldAssertionsExact": True}
    patch = "".join(difflib.unified_diff(old_text.splitlines(keepends=True), new_text.splitlines(keepends=True), fromfile="a/"+name, tofile="b/"+name))
    patch_path = HERE / "patches" / (name + ".patch")
    patch_path.parent.mkdir(parents=True, exist_ok=True)
    patch_path.write_text(patch, encoding="utf-8", newline="\n")
source_trees = [ast.parse(candidates[name].decode()) for name in settings["targets"][:2]]
source_defs = [definitions(tree) for tree in source_trees]
assert dump(source_defs[0]["BandToleranceRule"]) == dump(source_defs[1]["BandToleranceRule"])
for tree in source_trees:
    rule = definitions(tree)["BandToleranceRule"]
    fields = [item for item in rule.body if isinstance(item, ast.AnnAssign)]
    assert [(item.target.id, dump(item.annotation), item.value) for item in fields] == [("min_bps", dump(ast.Name(id="Decimal", ctx=ast.Load())), None), ("min_ticks", dump(ast.Name(id="int", ctx=ast.Load())), None)]
    registry = next(item for item in tree.body if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name) and item.target.id == "RECORD_TYPES")
    assert [node.id for node in registry.value.elts].count("BandToleranceRule") == 1
old_registry = []
new_registry = []
for name in settings["targets"][:2]:
    old_tree, new_tree = ast.parse(actual[name]), ast.parse(candidates[name])
    reg = lambda tree: next(node for node in tree.body if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "RECORD_TYPES").value.elts
    old_names, new_names = [node.id for node in reg(old_tree)], [node.id for node in reg(new_tree)]
    assert [node for node in new_names if node != "BandToleranceRule"] == old_names
    new_registry.append(new_names)
assert new_registry[0] == new_registry[1]
goldens = json.loads((HERE / "legacy-goldens.json").read_bytes())
codec_tree = ast.parse(candidates["tests/safebox/test_wire_codec.py"])
constants = next(node for node in codec_tree.body if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "LEGACY_SAMPLE_SHA256")
assert ast.literal_eval(constants.value) == tuple((row["record"], row["sha256"]) for row in goldens)
assert all((ROOT / name).read_bytes() == raw for name, raw in actual.items())
assert all((HERE / "candidate" / name).read_bytes() == raw for name, raw in candidates.items())
receipt = {"schema": "cache-only-wire-five-static-and-structural-proof-v1", "scope": "Ruff/format/AST only; candidate modules not imported and no tests run", "at": datetime.now(timezone.utc).isoformat(), "directory": str(OUT), "input_sha256": sha(input_raw), "actualFiveBeforeAfterExact": True, "candidateFiveFinalExact": True, "candidatePins": {name: {"path": str(HERE / "candidate" / name), "bytes": len(raw), "sha256": sha(raw)} for name, raw in candidates.items()}, "ruff": steps, "preservation": proof, "genericCodecFunctionsASTAndSourceUnchanged": True, "ruleSymmetricClosedTwoFieldsNoDefaults": True, "oldRelativeRecordOrderPreserved": True, "legacyGoldenConstantsPinnedToActualPreupgrade": True, "oldIDDisposition": "Actual200 old IDs separately captured; all old test decorators/functions exact and unique new sample appended. Actual post-adoption collection/runtime remains required.", "actualPreupgradeReceipt_sha256": settings["actualBaselineReceipt_sha256"], "candidateProductImportsOrTests": False}
receipt_raw = (json.dumps(receipt, indent=2)+"\n").encode()
(OUT / "receipt.json").write_bytes(receipt_raw)
print(json.dumps({"receipt": str(OUT / "receipt.json"), "sha256": sha(receipt_raw), "candidatePins": receipt["candidatePins"], "genericCodecsUnchanged": True, "actualFiveBeforeAfterExact": True}))
