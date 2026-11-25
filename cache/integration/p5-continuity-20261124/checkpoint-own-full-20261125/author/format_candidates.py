"""Canonical Ruff stdin format for CACHE candidates only."""
from __future__ import annotations

import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
paths = {
    "paper": "src/trader/store/repos/paper.py",
    "paper_protection": "src/trader/store/repos/paper_protection.py",
}
out = HERE / "format-final-v2"
out.mkdir(exist_ok=False)
patches, inverses, proof = [], [], {}
for name, path in paths.items():
    file = HERE / f"{name}.candidate.py"
    raw = file.read_bytes()
    (out / f"{name}.unformatted.py").write_bytes(raw)
    proc = subprocess.run(["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", "format", "--no-cache", "--stdin-filename", str(ROOT/path), "-"], input=raw, cwd=ROOT, capture_output=True)
    (out / f"{name}.stderr.txt").write_bytes(proc.stderr)
    assert proc.returncode == 0
    assert ast.dump(ast.parse(raw), include_attributes=False) == ast.dump(ast.parse(proc.stdout), include_attributes=False)
    file.write_bytes(proc.stdout)
    original = (HERE / f"{name}.original.py").read_bytes()
    patches.append("".join(difflib.unified_diff(original.decode().splitlines(keepends=True), proc.stdout.decode().splitlines(keepends=True), fromfile=f"a/{path}", tofile=f"b/{path}")))
    inverses.append("".join(difflib.unified_diff(proc.stdout.decode().splitlines(keepends=True), original.decode().splitlines(keepends=True), fromfile=f"a/{path}", tofile=f"b/{path}")))
    proof[path] = hashlib.sha256(proc.stdout).hexdigest()
(HERE / "checkpoint-own-full.patch").write_text("".join(patches))
(HERE / "checkpoint-own-full.inverse.patch").write_text("".join(inverses))
proof["patch_sha256"] = hashlib.sha256((HERE/"checkpoint-own-full.patch").read_bytes()).hexdigest()
proof["inverse_sha256"] = hashlib.sha256((HERE/"checkpoint-own-full.inverse.patch").read_bytes()).hexdigest()
(out / "results.json").write_text(json.dumps(proof, indent=2) + "\n")
print(json.dumps(proof, indent=2))
