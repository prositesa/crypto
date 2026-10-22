"""Canonical configuration; import fixes and formatting only, saved per epoch."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

here = Path(__file__).resolve().parent
repo = here.parents[4]
candidate = here / "candidate6"
out = here / sys.argv[1]
assert not out.exists()
out.mkdir()
ruff = str(repo / ".venv/Scripts/ruff.exe")
paths = [p for p in sorted(candidate.rglob("*.py")) if p.is_file()]
rows = []
for i, path in enumerate(paths):
    relative = path.relative_to(candidate).as_posix()
    before = path.read_bytes()
    backup = out / "before" / relative
    backup.parent.mkdir(parents=True, exist_ok=True)
    backup.write_bytes(before)
    old = ast.parse(before)
    raw = before
    for label, arguments in [("imports", ["check", "--select", "I,F401", "--fix"]), ("format", ["format"])]:
        command = [ruff, *arguments, "--no-cache", "--config", str(repo / "pyproject.toml"), "--stdin-filename", relative, "-"]
        result = subprocess.run(command, input=raw, capture_output=True, cwd=repo, timeout=30, check=False)
        (out / f"{i}-{label}.stdout").write_bytes(result.stdout)
        (out / f"{i}-{label}.stderr").write_bytes(result.stderr)
        rows.append({"path": relative, "label": label, "command": command, "exit": result.returncode,
                     "input_sha256": hashlib.sha256(raw).hexdigest(),
                     "stdout_sha256": hashlib.sha256(result.stdout).hexdigest(),
                     "stderr_sha256": hashlib.sha256(result.stderr).hexdigest()})
        assert result.returncode == 0
        ast.parse(result.stdout)
        raw = result.stdout
    nonimports = lambda t: ast.dump(ast.Module(body=[n for n in t.body if not isinstance(n, (ast.Import, ast.ImportFrom))], type_ignores=t.type_ignores), include_attributes=False)
    assert nonimports(old) == nonimports(ast.parse(raw))
    path.write_bytes(raw)
(out / "receipt.json").write_bytes((json.dumps(rows, indent=2) + "\n").encode("utf-8"))
print(json.dumps({p.relative_to(candidate).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}, sort_keys=True))
