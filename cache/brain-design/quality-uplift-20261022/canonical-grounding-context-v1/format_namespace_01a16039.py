"""Allowlisted import sorting/formatting only; preserve the initial four files."""

from pathlib import Path
import ast
import hashlib
import json
import subprocess

here = Path(__file__).resolve().parent
source = here / "source"
evidence = here / "history/import-format-operation"
assert not evidence.exists()
evidence.mkdir(parents=True)
common = ["docker", "run", "--rm", "--interactive", "--pull=never", "--platform", "linux/amd64",
          "--network", "none", "--read-only", "--user", "1000:1000", "--cap-drop", "ALL",
          "--security-opt", "no-new-privileges", "--mount",
          "type=bind,source=" + str(source) + ",target=/source,readonly", "--workdir", "/source",
          "--entrypoint", "/opt/venv/bin/ruff",
          "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"]
rows = []
for index, relative in enumerate(["src/trader_domain/brain_context.py",
                                 "tests/unit/brain/test_brain_grounding.py",
                                 "tests/unit/brain/test_brain_context.py"], 1):
    path = source / relative
    before = path.read_bytes()
    raw = before
    for stage, arguments in [
        ("imports", ["check", "--select", "I", "--fix"]),
        ("format", ["format"]),
    ]:
        command = common + arguments + ["--no-cache", "--config", "/source/pyproject.toml",
                                         "--stdin-filename", relative, "-"]
        done = subprocess.run(command, input=raw, capture_output=True, timeout=60, check=False)
        prefix = f"{index}-{stage}"
        (evidence / (prefix + ".stdout.txt")).write_bytes(done.stdout)
        (evidence / (prefix + ".stderr.txt")).write_bytes(done.stderr)
        rows.append({"file": relative, "stage": stage, "command": command, "exit": done.returncode,
                     "input_sha256": hashlib.sha256(raw).hexdigest(),
                     "stdout_sha256": hashlib.sha256(done.stdout).hexdigest(),
                     "stderr_sha256": hashlib.sha256(done.stderr).hexdigest()})
        assert done.returncode == 0
        ast.parse(done.stdout)
        raw = done.stdout
    old = ast.parse(before)
    new = ast.parse(raw)
    nonimports = lambda tree: ast.dump(ast.Module(body=[n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))], type_ignores=tree.type_ignores), include_attributes=False)
    assert nonimports(old) == nonimports(new)
    path.write_bytes(raw)
(evidence / "receipt.json").write_bytes((json.dumps({"operations": rows,
    "only_import_node_order_and_whitespace_allowed": True, "source_grounding_untouched": True}, indent=2) + "\n").encode("utf-8"))
print("allowlisted import sort/format complete; no nonimport AST change")
