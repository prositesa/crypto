"""Archive static CACHE proposals; neither source adoption nor runtime proof."""
from pathlib import Path
import hashlib
import json
import subprocess
import zipfile

O = Path(__file__).resolve().parent
R = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-phase-join-01a20b61")
H = "4c2399027f0b965601146b8a547e6bbeddbb40fd"
OUT = O / "delivery"
OUT.mkdir(exist_ok=False)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def run(*args: str) -> dict[str, object]:
    result = subprocess.run(args, cwd=R, capture_output=True)
    return {"argv": list(args), "exit": result.returncode,
            "stdout": result.stdout.decode(errors="replace"), "stderr": result.stderr.decode(errors="replace")}


head = run("git", "rev-parse", "HEAD")
status = run("git", "status", "--porcelain=v1")
assert head["exit"] == status["exit"] == 0
assert head["stdout"].strip() == H and status["stdout"] == ""
parts = (
    ("schema", "v2", "SCHEMA_METADATA_FINANCIAL_READ.patch", "SOURCE_READY_RUNTIME_UNRUN"),
    ("app", "app-public-observers-v1", "PUBLIC_OBSERVER_FUNCTIONAL_WAIT.patch", "FULL_TRACE_PENDING_RUNTIME_UNRUN"),
)
manifest: dict[str, object] = {
    "status": "CACHE_PROPOSALS_ONLY_NOT_SOURCE_ACCEPTANCE",
    "head": H,
    "source_unchanged": {"head": head, "status": status},
    "source_custody": "Root; helper has no tracked source lease and modified no tracked files",
    "checks": "Windows static tooling only; zero product imports/tests/Docker/native/SSH",
    "parts": [],
    "v1_static_red_preserved": "../STATIC.json: doc line length and static narrowing; neither runtime nor production failure",
}
files: list[Path] = []
for label, folder, patch_name, state in parts:
    area = O / folder
    proof = json.loads((area / "SOURCE-PROOF.json").read_bytes())
    static = json.loads((area / "STATIC.json").read_bytes())
    assert static["status"] == "STATIC_GREEN"
    assert static["candidate_sha256"] == proof["after_sha256"]
    apply = run("git", "apply", "--check", str(area / patch_name))
    assert apply["exit"] == 0
    (OUT / (label + "-apply-check.json")).write_bytes((json.dumps(apply, indent=2, sort_keys=True) + "\n").encode())
    selected = [area / proof["path"].join(["source/", ""])] if False else [
        area / "source" / proof["path"], area / patch_name,
        area / "SOURCE-PROOF.json", area / "STATIC.json", area / "ORIGINAL-FAILURE-PROGRESS.json",
        area / "check_static.py",
    ]
    for name in ("ruff", "format", "mypy"):
        selected += [area / (name + ".stdout"), area / (name + ".stderr")]
    files.extend(selected)
    manifest["parts"].append({
        "name": label, "status": state, "path": proof["path"],
        "candidate_sha256": proof["after_sha256"], "patch_sha256": proof["patch_sha256"],
        "source_proof_sha256": sha((area / "SOURCE-PROOF.json").read_bytes()),
        "static_sha256": sha((area / "STATIC.json").read_bytes()),
        "git_apply_check": apply,
    })
readme = """# CACHE-only bounded service test proposals

Exact base: 4c2399027f0b965601146b8a547e6bbeddbb40fd. No tracked source was edited.

## Schema / ready for Root contextual adoption

Original actual failure: release.schemas returned ReadReply after a deliberately corrupted order
row. The current SchemaReads reads schema metadata and does not attest financial rows. The
actual orders.list path checks the materialized effect_hash against the financial audit, raises
AuditIntegrityError, and withdraws this same admin lifetime. Preserve metadata-only reads.

The test proposal keeps the absent-Safety/native market-schema setup and initial successful
schema read. After the same actual corruption, it verifies that metadata is still readable,
then invokes the actual order read. Every original refusal, lifetime withdrawal, halted,
schema-close and open-owner assertion remains. No production or financial source change.

Suggested later Root-owned failed-subset boundary: the renamed schema test plus existing
test_actual_native_metadata_snapshot_and_integrity_retirement[corrupt] and healthy pair.
This is a proposed selection only; no test was run here.

## App / terminal traceback still required before adoption

The retained source starts CoreServer, awaits independent start_paper(), then reaches
require_execution_safety/create. start_paper retains the original exec.report_wait_ms deadline
(default8000ms). This test's HTTP503/stream-refused DATA cannot publish PAPER readiness. Two
observer waits use5000ms. The only proposed edit changes these two test waits to the existing
FUNCTIONAL_JOURNAL_WAIT_MS/1000 (30000ms), preserving all72 original assertions and their order.

The source ordering establishes a bounded mismatch, but the full terminal traceback must
confirm the first actual await line for the three observed CancelledError/TimeoutError cases.
The pending-cancel branch only calls service.cancel after the public assertions; an earlier
observer timeout reaches finally without that call, explaining the secondary DID NOT RAISE.
No production deadline, PAPER readiness path, Safety behavior, authority, broker identity,
effect refusal, cancellation assertion, cleanup or physical-worker reaping was changed.

## Static proof / limits

Both independent candidates passed Ruff, format and strict Mypy shadow-file checks in the real
repository configuration. git apply --check passed against exact clean4c. Original full-module
raw inverse and every-other-definition AST equality are recorded. Schema keeps all10 original
assertions and adds2. App keeps all72 original assertions byte-equivalent as ASTs in order.
The earlier schema v1 static RED remains preserved outside this delivery, with its own bytes.

No Docker, product tests/imports, DIAG, native, SSH, router changes, runtime acceptance or source
review was performed by this helper. Root owns tracked adoption/claims and any later one failed-
subset run after the existing fullB job terminates. FullB remains sole and independent evidence.
"""
(OUT / "README.md").write_text(readme, encoding="utf-8", newline="\n")
files += [OUT / "README.md", OUT / "schema-apply-check.json", OUT / "app-apply-check.json",
          O / "prepare_candidate.py", O / "prepare_v2.py", O / "prepare_app_candidate.py"]
manifest["files"] = {str(p.relative_to(O)).replace("\\", "/"): {"sha256": sha(p.read_bytes()), "bytes": p.stat().st_size} for p in files}
manifest_path = OUT / "MANIFEST.json"
manifest_path.write_bytes((json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode())
files.append(manifest_path)
archive = OUT / "SERVICE_TEST_PROPOSALS.zip"
with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as z:
    for p in files:
        z.write(p, str(p.relative_to(O)).replace("\\", "/"))
with zipfile.ZipFile(archive) as z:
    assert len(z.namelist()) == len(set(z.namelist())) == len(files)
    assert z.testzip() is None
    for p in files:
        assert z.read(str(p.relative_to(O)).replace("\\", "/")) == p.read_bytes()
receipt = {"manifest_sha256": sha(manifest_path.read_bytes()), "zip_sha256": sha(archive.read_bytes()),
           "members": len(files), "CRC_all_bytes_verified": True, "runtime": "UNRUN"}
(OUT / "PACKAGE-PROOF.json").write_bytes((json.dumps(receipt, indent=2, sort_keys=True) + "\n").encode())
print(json.dumps(receipt))
