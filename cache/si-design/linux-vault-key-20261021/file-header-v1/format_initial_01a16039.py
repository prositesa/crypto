"""Style-only fix before any runtime proof; preserve initial RED and AST."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess

here = Path(__file__).resolve().parent
source = here / "source"
paths = ["src/trader_safebox/vault/errors.py", "tests/safebox/vault/test_file_header.py"]
rows = []
for relative in paths:
    path = source / relative
    original = path.read_bytes()
    submitted = original.replace(b'match="^', b'match=r"^')
    argv = ["docker", "run", "--rm", "--interactive", "--pull=never", "--network", "none", "--read-only",
            "--user", "1000:1000", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--mount", "type=bind,source=" + str(source) + ",target=/prototype,readonly",
            "--entrypoint", "/opt/venv/bin/ruff",
            "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba",
            "format", "--no-cache", "--config", "/prototype/pyproject.toml",
            "--stdin-filename", "/prototype/" + relative, "-"]
    done = subprocess.run(argv, input=submitted, capture_output=True, timeout=30, check=False)
    assert done.returncode == 0, done.stderr.decode("ascii", errors="backslashreplace")
    assert ast.dump(ast.parse(original), include_attributes=False) == ast.dump(ast.parse(done.stdout), include_attributes=False)
    path.write_bytes(done.stdout)
    rows.append({"path": relative, "before_sha256": hashlib.sha256(original).hexdigest(),
                 "after_sha256": hashlib.sha256(done.stdout).hexdigest(), "AST_exact": True,
                 "command": argv, "stderr": done.stderr.decode("ascii", errors="backslashreplace")})
(here / "style-only-reuse.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
print(json.dumps(rows, indent=2))
