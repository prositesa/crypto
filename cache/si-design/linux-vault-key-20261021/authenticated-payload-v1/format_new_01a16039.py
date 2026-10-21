"""Format only the two new files via the existing immutable Linux toolchain."""
from pathlib import Path
import subprocess
import ast

here = Path(__file__).resolve().parent
source = here / "source"
common = [
    "docker", "run", "--rm", "--interactive", "--pull=never", "--network", "none",
    "--read-only", "--user", "1000:1000", "--cap-drop", "ALL", "--security-opt",
    "no-new-privileges", "--mount", "type=bind,source=" + str(source) + ",target=/source,readonly",
    "--entrypoint", "/opt/venv/bin/ruff",
    "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba",
]
for relative in ["src/trader_safebox/vault/envelope.py", "tests/safebox/vault/test_authenticated_payload.py"]:
    path = source / relative
    raw = path.read_bytes()
    if relative.startswith("tests/"):
        fixed = subprocess.run(
            common + ["check", "--no-cache", "--config", "/source/pyproject.toml", "--fix", "--stdin-filename", relative, "-"],
            input=raw, capture_output=True, check=False,
        )
        print(fixed.stderr.decode())
        ast.parse(fixed.stdout)
        raw = fixed.stdout
    formatted = subprocess.run(
        common + ["format", "--no-cache", "--config", "/source/pyproject.toml", "--stdin-filename", relative, "-"],
        input=raw, capture_output=True, check=True,
    )
    ast.parse(formatted.stdout)
    path.write_bytes(formatted.stdout)
print("two new files formatted; inherited27 + prior errors AST untouched")
