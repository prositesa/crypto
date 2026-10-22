"""Import sorting and formatting only, preserving non-import AST per epoch."""
import ast
import hashlib
import json
import subprocess
from pathlib import Path

here = Path(__file__).resolve().parent
source = here / "source"
repo = here.parents[3]
epochs = here / "format-epochs"
epochs.mkdir(exist_ok=True)
out = epochs / f"epoch{len(list(epochs.iterdir())) + 1:04}"
out.mkdir()
names = ["src/trader_safebox/vault/filevault.py", "tests/safebox/vault/test_atomic_file_replace.py"]
rows = []
for index, name in enumerate(names):
    path = source / name
    raw = path.read_bytes()
    old = ast.parse(raw)
    backup = out / "before" / name
    backup.parent.mkdir(parents=True, exist_ok=True)
    backup.write_bytes(raw)
    for label, args in [("imports", ["check", "--select", "I,F401", "--fix"]), ("format", ["format"])]:
        command = [str(repo / ".venv/Scripts/ruff.exe"), *args, "--no-cache", "--config", str(source / "pyproject.toml"), "--stdin-filename", name, "-"]
        result = subprocess.run(command, input=raw, capture_output=True, timeout=30, check=False)
        (out / f"{index}-{label}.stdout").write_bytes(result.stdout)
        (out / f"{index}-{label}.stderr").write_bytes(result.stderr)
        rows.append({"path": name, "label": label, "command": command, "exit": result.returncode,
                     "input_sha256": hashlib.sha256(raw).hexdigest(), "stdout_sha256": hashlib.sha256(result.stdout).hexdigest(),
                     "stderr_sha256": hashlib.sha256(result.stderr).hexdigest()})
        assert result.returncode == 0
        raw = result.stdout
    nonimports = lambda t: ast.dump(ast.Module(body=[n for n in t.body if not isinstance(n, (ast.Import, ast.ImportFrom))], type_ignores=t.type_ignores), include_attributes=False)
    assert nonimports(old) == nonimports(ast.parse(raw))
    path.write_bytes(raw)
(out / "receipt.json").write_bytes((json.dumps(rows, indent=2) + "\n").encode("utf-8"))
print(json.dumps({name: hashlib.sha256((source / name).read_bytes()).hexdigest() for name in names}, sort_keys=True))
