"""Only the changed new-test file: locked statics, no product imports/collection/run."""

import ast
import hashlib
import json
import os
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SOURCE = HERE / "source-v2"
RELATIVE = "tests/unit/brain/test_prompt_binding.py"
OUT = HERE / "test-repair-statics-v1"
assert not OUT.exists()
OUT.mkdir()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
write = lambda path, value: path.write_bytes((json.dumps(value, indent=2) + "\n").encode())
ruff = str(ROOT / ".venv/Scripts/ruff.exe")
python = str(ROOT / ".venv/Scripts/python.exe")
rows = []
before = {path.relative_to(SOURCE).as_posix(): sha(path.read_bytes()) for path in SOURCE.rglob("*") if path.is_file()}
assert len(before) == 29

def command(label, argv, offered=None):
    done = subprocess.run(argv, cwd=SOURCE, input=offered, capture_output=True, timeout=300,
        check=False, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    (OUT / (label + ".stdout")).write_bytes(done.stdout)
    (OUT / (label + ".stderr")).write_bytes(done.stderr)
    rows.append({"label": label, "argv": argv, "cwd": str(SOURCE), "exit": done.returncode,
        "stdin_sha256": sha(offered) if offered is not None else None,
        "stdout_sha256": sha(done.stdout), "stderr_sha256": sha(done.stderr)})
    return done

raw = (SOURCE / RELATIVE).read_bytes()
formatted = command("format-preparation", [ruff, "format", "--config", str(SOURCE / "pyproject.toml"), "--stdin-filename", RELATIVE, "-"], raw)
assert formatted.returncode == 0
assert ast.dump(ast.parse(raw), include_attributes=False) == ast.dump(ast.parse(formatted.stdout), include_attributes=False)
(SOURCE / RELATIVE).write_bytes(formatted.stdout)
final = formatted.stdout
command("ruff-check", [ruff, "check", "--config", str(SOURCE / "pyproject.toml"), "--stdin-filename", RELATIVE, "--output-format", "json", "-"], final)
command("format-check", [ruff, "format", "--check", "--config", str(SOURCE / "pyproject.toml"), "--stdin-filename", RELATIVE, "-"], final)
done = command("strict-mypy", [python, "-I", "-B", "-m", "mypy", "--strict", "--no-incremental",
    "--follow-imports=silent", "--cache-dir", str(OUT / "mypy-cache"), "--config-file", str(SOURCE / "pyproject.toml"), RELATIVE])
after = {path.relative_to(SOURCE).as_posix(): sha(path.read_bytes()) for path in SOURCE.rglob("*") if path.is_file()}
assert len(after) == 29 and all(after[relative] == expected for relative, expected in before.items() if relative != RELATIVE)
assert after[RELATIVE] == sha(final)
assert not any(SOURCE.rglob("*.pyc"))
receipt = {"status": "SOURCE_STATIC_GREEN_ONE_CHANGED_FILE_ONLY" if all(row["exit"] == 0 for row in rows) else "SOURCE_STATIC_RED_PRESERVED",
    "target": RELATIVE, "before_format_sha256": sha(raw), "final_sha256": sha(final),
    "format_whole_AST_exact": True, "other28_after_exact": True, "rows": rows,
    "source29_pins": after, "strict_targets": 1, "product_imports_collection_functional": 0,
    "all_other_old_suite_statics_or_runtime_repeated": False, "helper_sha256": sha(Path(__file__).read_bytes())}
write(OUT / "receipt.json", receipt)
print(json.dumps({"status": receipt["status"], "test_sha256": sha(final), "exits": [row["exit"] for row in rows], "receipt_sha256": sha((OUT / "receipt.json").read_bytes())}))
print(done.stdout.decode("utf-8", errors="backslashreplace"))
