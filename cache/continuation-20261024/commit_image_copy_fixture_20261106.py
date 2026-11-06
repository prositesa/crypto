from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/p6-image-input-identity"
BASE = "5e3d4b3c5ad08095afaaaa9e2bae90a28aac713f"
def git(*args):
    return subprocess.check_output(["git", *args], cwd=WORK, encoding="utf-8").strip()
assert git("rev-parse", "HEAD") == BASE
assert git("diff", "--name-only") == "tests/unit/deploy/test_container_checks.py"
path = WORK / "docs/HANDOFF.md"
before = path.read_text(encoding="utf-8")
lines = before.splitlines()
for prefix in ("- **P6 full image input identity CURRENT", "| P6 full image input identity |"):
    indices = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(indices) == 1
    i = indices[0]
    addition = " Before the first native run, the new COPY unit fixture now reads only the actual Dockerfile; other file contents are explicit public DATA. The official snapshot intentionally omits real bootstrap.toml. No product code or assertion changed."
    lines[i] = lines[i][:-2] + addition + " |" if lines[i].endswith(" |") else lines[i] + addition
assert path.read_text(encoding="utf-8") == before
path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
for argv in (
    ["git", "diff", "--check"],
    ["git", "add", "tests/unit/deploy/test_container_checks.py", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "test: keep COPY fixture public while reading the actual Docker producer"],
    ["git", "push", "origin", "codex/p6-image-input-identity"],
):
    subprocess.run(argv, cwd=WORK, check=True)
head = git("rev-parse", "HEAD")
assert git("ls-remote", "origin", "refs/heads/codex/p6-image-input-identity").split()[0] == head
(ROOT / ".cache/p6-full-closure/image-input-identity-20261106/COPY_FIXTURE_PRE_NATIVE.json").write_text(json.dumps({
    "head": head, "parent": BASE, "reason": "The original official snapshot deliberately omits real bootstrap.toml. This new COPY census unit needs actual Dockerfile plus public source/wheel DATA only; it makes no source or build acceptance claim.",
    "product_source_unchanged": True, "assertions_unchanged": True, "native_tests_before_change": 0,
}, indent=2) + "\n", encoding="utf-8")
print(head, flush=True)
