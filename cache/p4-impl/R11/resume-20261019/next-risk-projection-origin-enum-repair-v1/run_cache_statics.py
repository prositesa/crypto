"""Cache-only syntax/AST/Ruff/mypy proof, never product imports or runtime/tests."""
import ast
from datetime import datetime, timezone
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
settings_raw = (HERE / "static-inputs-v1.json").read_bytes()
settings = json.loads(settings_raw)
ROOT = Path(settings["root"])
sha = lambda raw: hashlib.sha256(raw).hexdigest()
OUT = HERE / ("static-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
OUT.mkdir()
canonical_raw = Path(settings["canonical"]).read_bytes()
assert sha(canonical_raw) == settings["canonical_sha256"]
canonical = json.loads(canonical_raw)
assert len(canonical) == 945
actual = {name: (ROOT / name).read_bytes() for name in canonical}
assert {name: sha(raw) for name, raw in actual.items()} == canonical
for name, digest in settings["unchangedFive"].items():
    assert sha(actual[name]) == digest
ruff = str(ROOT / ".venv/Scripts/ruff.exe")
steps = []
for index, (name, candidate) in enumerate(settings["files"].items()):
    candidate = Path(candidate)
    before = candidate.read_bytes()
    (OUT / (str(index) + ".before-format.py")).write_bytes(before)
    for stage, arguments in (("first-check", ["check"]), ("first-format", ["format", "--check"])):
        command = [ruff, *arguments, "--config", str(ROOT / "pyproject.toml"), "--stdin-filename", name, "-"]
        done = subprocess.run(command, cwd=ROOT, input=before, capture_output=True, timeout=120)
        (OUT / f"{index}-{stage}.stdout").write_bytes(done.stdout)
        (OUT / f"{index}-{stage}.stderr").write_bytes(done.stderr)
        steps.append({"stage": stage, "file": name, "exit": done.returncode, "command": command})
    command = [ruff, "format", "--config", str(ROOT / "pyproject.toml"), "--stdin-filename", name, "-"]
    done = subprocess.run(command, cwd=ROOT, input=before, capture_output=True, timeout=120)
    assert done.returncode == 0, done.stderr.decode()
    candidate.write_bytes(done.stdout)
    for stage, arguments in (("final-check", ["check"]), ("final-format", ["format", "--check"])):
        command = [ruff, *arguments, "--config", str(ROOT / "pyproject.toml"), "--stdin-filename", name, "-"]
        checked = subprocess.run(command, cwd=ROOT, input=candidate.read_bytes(), capture_output=True, timeout=120)
        (OUT / f"{index}-{stage}.stdout").write_bytes(checked.stdout)
        (OUT / f"{index}-{stage}.stderr").write_bytes(checked.stderr)
        steps.append({"stage": stage, "file": name, "exit": checked.returncode, "command": command})
        assert checked.returncode == 0, checked.stdout.decode() + checked.stderr.decode()
candidates = {name: Path(path).read_bytes() for name, path in settings["files"].items()}
all_five = {**{name: actual[name] for name in settings["unchangedFive"]}, **candidates}
mirror = OUT / "mirror"
for name, raw in actual.items():
    if name == "pyproject.toml" or (name.startswith(("src/", "tests/")) and name.endswith(".py")):
        target = mirror / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
for name, raw in candidates.items():
    (mirror / name).write_bytes(raw)
def named(tree):
    return {node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
def normalized(node):
    return ast.dump(node, include_attributes=False)
preservation = {}
for name, new_bytes in candidates.items():
    old_text, new_text = actual[name].decode(), new_bytes.decode()
    old_tree, new_tree = ast.parse(old_text), ast.parse(new_text)
    old_defs, new_defs = named(old_tree), named(new_tree)
    assert set(old_defs) <= set(new_defs)
    assert all(normalized(node) == normalized(new_defs[key]) for key, node in old_defs.items())
    assert all(ast.get_source_segment(old_text, node) == ast.get_source_segment(new_text, new_defs[key]) for key, node in old_defs.items())
    old_assertions = sum(isinstance(node, ast.Assert) for item in old_defs.values() for node in ast.walk(item))
    new_assertions = sum(isinstance(node, ast.Assert) for key in old_defs for node in ast.walk(new_defs[key]))
    assert old_assertions == new_assertions
    preservation[name] = {"oldDefinitions": len(old_defs), "allOldDefinitionsASTAndSourceExact": True, "oldAssertions": old_assertions, "newDefinitions": sorted(set(new_defs) - set(old_defs))}
    stem = "native" if name.startswith("src/") else "native-test"
    patch = "".join(difflib.unified_diff(old_text.splitlines(keepends=True), new_text.splitlines(keepends=True), fromfile="a/"+name, tofile="b/"+name))
    (HERE / (stem + ".patch")).write_text(patch, encoding="utf-8", newline="\n")
command = [str(ROOT / ".venv/Scripts/python.exe"), "-I", "-m", "mypy", "--strict", "--follow-imports=silent", "--config-file", str(mirror / "pyproject.toml"), "--cache-dir", str(OUT / "mypy-cache"), *all_five]
done = subprocess.run(command, cwd=mirror, capture_output=True, timeout=600)
(OUT / "mypy.stdout").write_bytes(done.stdout)
(OUT / "mypy.stderr").write_bytes(done.stderr)
assert all(Path(settings["files"][name]).read_bytes() == raw for name, raw in candidates.items())
assert Path(settings["canonical"]).read_bytes() == canonical_raw
assert all((ROOT / name).read_bytes() == raw for name, raw in actual.items())
receipt = {"schema": "cache-only-origin-enum-static-proof-v1", "at": datetime.now(timezone.utc).isoformat(), "scope": "CACHE canonical five Ruff/format/mypy/AST only; no product imports or pytest/runtime", "input_sha256": sha(settings_raw), "canonical_sha256": sha(canonical_raw), "directory": str(OUT), "candidatePins": {name: {"path": settings["files"][name], "sha256": sha(raw), "bytes": len(raw)} for name, raw in candidates.items()}, "actual945BeforeAfterExact": True, "candidate2BeforeAfterMypyExact": True, "preservation": preservation, "ruff": steps, "mypy": {"exit": done.returncode, "command": command, "stdout_sha256": sha(done.stdout), "stderr_sha256": sha(done.stderr)}, "testsOrProductRuntimeExecuted": False, "pass": done.returncode == 0}
(OUT / "receipt.json").write_text(json.dumps(receipt, indent=2)+"\n", encoding="utf-8", newline="\n")
print(json.dumps({"pass": receipt["pass"], "receipt": str(OUT / "receipt.json"), "sha256": sha((OUT / "receipt.json").read_bytes()), "candidatePins": receipt["candidatePins"], "preservation": preservation}))
raise SystemExit(done.returncode)
