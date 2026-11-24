"""Package only owned CACHE proposal bytes. Does not touch tracked source or run product code."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = Path("C:/Users/NSDAA/CRYPTO")
FILES = (
    "scripts/linux_gate.py",
    "tests/unit/scaffold/test_linux_gate_precondition.py",
    "tests/unit/scaffold/test_linux_gate_brain_composed.py",
)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def oid(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data, usedforsecurity=False).hexdigest()


patch = bytearray()
rows = []
for name in FILES:
    before = ROOT / "before" / name
    after = ROOT / "source" / name
    new = after.read_bytes()
    if before.is_file():
        old = before.read_bytes()
        result = subprocess.run(
            ["git", "diff", "--no-index", "--full-index", "--", "before/" + name, "source/" + name],
            cwd=ROOT, capture_output=True,
        )
        assert result.returncode == 1
        raw = result.stdout.replace(b"a/before/", b"a/").replace(b"b/source/", b"b/")
    else:
        old = None
        lines = new.decode().splitlines()
        raw = (
            f"diff --git a/{name} b/{name}\nnew file mode 100644\n"
            f"index {'0' * 40}..{oid(new)}\n--- /dev/null\n+++ b/{name}\n"
            f"@@ -0,0 +1,{len(lines)} @@\n" + "".join("+" + line + "\n" for line in lines)
        ).encode()
    patch.extend(raw)
    rows.append({
        "path": name,
        "before_sha256": None if old is None else sha(old),
        "after_sha256": sha(new),
        "before_blob": None if old is None else oid(old),
        "after_blob": oid(new),
    })

patch_path = ROOT / "B6_COMPOSED_GATE.full-index.patch"
patch_path.write_bytes(patch)
apply = ROOT / "apply-check-v2"
for row in rows:
    original = ROOT / "before" / row["path"]
    if original.is_file():
        target = apply / row["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            assert target.read_bytes() == original.read_bytes(), "owned apply-check already used"
        else:
            target.write_bytes(original.read_bytes())
directory = apply.relative_to(REPO).as_posix()
result = subprocess.run(
    ["git", "apply", "--check", "--directory=" + directory, str(patch_path)],
    cwd=REPO, capture_output=True,
)
assert result.returncode == 0, result.stderr.decode()
result = subprocess.run(
    ["git", "apply", "--directory=" + directory, str(patch_path)], cwd=REPO, capture_output=True,
)
assert result.returncode == 0, result.stderr.decode()
assert all((apply / row["path"]).read_bytes() == (ROOT / "source" / row["path"]).read_bytes() for row in rows)
manifest = {
    "format": "p7.b6.gate-cache.manifest.v1",
    "base": "4c2399027f0b965601146b8a547e6bbeddbb40fd",
    "case": "brain-b6-composed",
    "status": "CACHE_PROPOSAL_STATIC_ONLY",
    "patch": {"file": patch_path.name, "sha256": sha(patch), "bytes": len(patch)},
    "files": rows,
    "patch_check": "PASS_ON_ORIGINAL_CACHE_BYTES",
    "patch_apply": "CACHE_BYTES_MATCH_SOURCE",
    "source_owner": "P6 actual shared Gate/scaffold owner; contextual release/adoption required",
    "root_counterpart": "Parent-owned linux_si9_root_control.py run_brain_composed_fixture",
    "qualification": None,
    "runtime_executed": False,
    "tracked_source_edited": False,
    "preserved": [
        "all original Gate top-level AST after mechanical removal of B6-only additions",
        "same protected bootstrap/RootRoleScope/RootRoleFence/RouterLock/namespace/180s timers",
        "same public-only immutable source capture and owned archive/cleanup lifecycle",
        "original approved installer case and vendor approval table",
        "same actual /data restoration verifier; uncertain state keeps marker",
    ],
    "static_proof": {"file": "STATIC_PROOF.json", "sha256": sha((ROOT / "STATIC_PROOF.json").read_bytes())},
    "mypy": {"mode": "original-config shadow-file", "source_files": 3, "exit": 0},
    "linux_controls_prepared_not_run": [
        "closed Phase7 B test2 selector, args/mode/foreign target refusals",
        "same packed/loaded whole closed-table declaration",
        "missing original helper-client source refuses before artifacts",
        "synthetic receipt grammar positive and 14 one-fact hostile controls",
        "actual S01 OK and S09 lockdown through original runner/attestd/root helper/fake",
    ],
    "semantic_mutant_plan_unexecuted": [
        "remove --tools empty value: existing receipt enabled-tool control must bite",
        "bypass live lockdown watch: actual S09 must cease returning init_tool:Bash",
        "skip owned /data restoration: native fence must keep uncertainty marker",
        "skip original child retirement: ECHILD fence must refuse and preserve owned resources",
    ],
    "known_integration_obligation": (
        "exact4c test_linux_gate_retire retains obsolete whole-function UNCHANGED hashes for "
        "_RootRoleFence/router_role_inner_main; P6 already owns their bounded retirement in "
        "the scaffold4 candidate. Do not update hashes or weaken their real historical cleanup "
        "assertions; contextual union with that owner is required before qualification."
    ),
}
(ROOT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"patch_sha256": sha(patch), "files": len(rows), "apply": manifest["patch_apply"]}))
