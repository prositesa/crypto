"""Cache-only Ruff/AST preparation; no product imports or pytest."""
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
TARGETS = ("src/trader_domain/brain_ensemble.py", "tests/unit/brain/test_ensemble.py")
RUFF = ROOT / ".venv/Scripts/ruff.exe"

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

before = {name: (ROOT / name).read_bytes() for name in TARGETS}
for name, raw in before.items():
    assert raw == (HERE / "before" / name).read_bytes()
out = HERE / ("statics-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
out.mkdir()
steps = []
for index, name in enumerate(TARGETS):
    candidate = HERE / "candidate" / name
    raw = candidate.read_bytes()
    for phase, args in (("fix", ["check", "--fix"]), ("format", ["format"])):
        command = [str(RUFF), *args, "--config", str(ROOT / "pyproject.toml"), "--stdin-filename", name, "-"]
        run = subprocess.run(command, cwd=ROOT, input=raw, capture_output=True, timeout=120)
        (out / f"{index}-{phase}.stderr").write_bytes(run.stderr)
        (out / f"{index}-{phase}.stdout").write_bytes(run.stdout)
        steps.append({"path": name, "phase": phase, "exit": run.returncode})
        assert run.returncode == 0, steps[-1]
        raw = run.stdout
    candidate.write_bytes(raw)
    for phase, args in (("check", ["check"]), ("format-check", ["format", "--check"])):
        run = subprocess.run([str(RUFF), *args, "--config", str(ROOT / "pyproject.toml"), "--stdin-filename", name, "-"], cwd=ROOT, input=raw, capture_output=True, timeout=120)
        (out / f"{index}-{phase}.stderr").write_bytes(run.stderr)
        (out / f"{index}-{phase}.stdout").write_bytes(run.stdout)
        steps.append({"path": name, "phase": phase, "exit": run.returncode})
        assert run.returncode == 0, steps[-1]

preservation = {}
for name, old in before.items():
    new = (HERE / "candidate" / name).read_bytes()
    old_ast = ast.parse(old)
    new_ast = ast.parse(new)
    old_defs = {item.name: item for item in old_ast.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    new_defs = {item.name: item for item in new_ast.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    allowed = {"discussion_outcome"} if name.startswith("src/") else set()
    for definition, old_node in old_defs.items():
        if definition in allowed:
            continue
        assert ast.dump(old_node, include_attributes=False) == ast.dump(new_defs[definition], include_attributes=False), definition
        assert ast.get_source_segment(old.decode(), old_node) == ast.get_source_segment(new.decode(), new_defs[definition]), definition
    if name.startswith("src/"):
        assert old_defs.keys() == new_defs.keys()
        old_outcome = old_defs["discussion_outcome"]
        new_outcome = new_defs["discussion_outcome"]
        old_statements = old_outcome.body
        new_statements = new_outcome.body
        changed = next(i for i, item in enumerate(old_statements) if isinstance(item, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "votes" for t in item.targets))
        assert [ast.dump(x, include_attributes=False) for x in old_statements[:changed]] == [ast.dump(x, include_attributes=False) for x in new_statements[:changed]]
        assert [ast.dump(x, include_attributes=False) for x in old_statements[changed+1:]] == [ast.dump(x, include_attributes=False) for x in new_statements[changed+2:]]
    preservation[name] = {"oldTopLevelDefinitions": len(old_defs), "allOldDefinitionsSourceAndASTExactExcept": sorted(allowed), "newDefinitions": sorted(new_defs.keys() - old_defs.keys())}
assert all((ROOT / name).read_bytes() == raw for name, raw in before.items())
receipt = {"schema": "cache-only-minimal-discussion-dissent-static-proof-v1", "at": datetime.now(timezone.utc).isoformat(), "actualTwoBeforeAfterExact": True, "productImportsOrTests": False, "reproStatus": "NOT_RUN; root must run new positive dissent regression against old actual source before adopting source fix", "ruff": steps, "preservation": preservation, "before": {name: {"bytes": len(raw), "sha256": sha(raw)} for name, raw in before.items()}, "candidates": {name: {"bytes": len((HERE / "candidate" / name).read_bytes()), "sha256": sha((HERE / "candidate" / name).read_bytes())} for name in TARGETS}}
path = out / "receipt.json"
path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(path), "sha256": sha(path.read_bytes()), "candidatePins": receipt["candidates"]}))
