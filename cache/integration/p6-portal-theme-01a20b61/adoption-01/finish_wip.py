"""Archive the actual official predicate refusal and record the exact integration handoff."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import zipfile

CANON = Path("C:/Users/NSDAA/CRYPTO")
REPO = CANON / ".claude/worktrees/p6-portal-01a20b61"
ROOT = CANON / ".cache/integration/p6-portal-theme-01a20b61/adoption-01"
HEAD = "3820549950656a2511e4c884a321ed96e91540ac"
proof = json.loads((ROOT / "official-pregate/proof.json").read_text(encoding="utf-8"))
if proof["head"] != HEAD or proof["head_after"] != HEAD or proof["exit"] != 1 or not proof["clean_after"] or proof["linux_jobs_launched"] != 0:
    raise RuntimeError("Do not hide unexpected official predicate state")
output = (ROOT / "official-pregate/pregate.stdout.txt").read_text(encoding="utf-8")
errors = [line.strip() for line in output.splitlines() if ": error:" in line]
if len(errors) != 1 or "service\\server.py:484" not in errors[0] or "[arg-type]" not in errors[0] or "PREGATE RED:" not in output:
    raise RuntimeError("The exact inherited sole failure was not established")
environment = dict(os.environ)
environment["GIT_OPTIONAL_LOCKS"] = "0"

def git(*args):
    return subprocess.run(["git", "-C", str(REPO), *args], env=environment, capture_output=True, check=True).stdout

if git("rev-parse", "HEAD").decode().strip() != HEAD or git("status", "--porcelain", "--", ".", ":(exclude,glob)**/bootstrap*.toml"):
    raise RuntimeError("Expected the exact still-clean source before evidence-only commit")
archive = CANON / ".cache/integration/run-logs/P6-PORTAL-THEME-382-PREGATE.zip"
if archive.exists():
    raise RuntimeError("Preserve immutable previous archive")
files = {}
for relative in ("SOURCE-DELIVERY.json", "claim-inputs.json", "applied/proof.json", "static-first/proof.json", "static-first/ruff-check.stdout.txt", "static-first/ruff-check.stderr.txt", "static-first/ruff-format.stdout.txt", "static-first/ruff-format.stderr.txt", "static-first/mypy.stdout.txt", "static-first/mypy.stderr.txt", "official-pregate/proof.json", "official-pregate/pregate.stdout.txt", "official-pregate/pregate.stderr.txt"):
    files[relative] = (ROOT / relative).read_bytes()
with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as saved:
    for name, raw in files.items():
        saved.writestr(name, raw)
with zipfile.ZipFile(archive) as saved:
    if saved.testzip() is not None or set(saved.namelist()) != set(files) or any(saved.read(name) != raw for name, raw in files.items()):
        raise RuntimeError("Evidence archive CRC/byte census failed")
handoff_proof = {"status": "SOURCE_WIP_READY_FOR_OWNED_UNION_NOT_RUNTIME_ACCEPTANCE", "source_head": HEAD, "predicate": proof, "sole_official_error": errors[0], "archive": str(archive), "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(), "archive_members": len(files), "archive_byte_crc_verified": True, "source_delivery_sha256": "044019a8751f8246cba48ce062a4b047bd51cf98feb44227275000c94722503b", "pre_theme_boundary_sha256": "160094f40055fb6cac61fdca60ef81c3cbde52a5e622fdd153fe5014d819acac", "source_changes_after_382": False, "runtime_jobs": 0, "native_jobs": 0, "core_held_not_edited": True, "next": "Ordinary owned component union; owner-release Core public2; exact complete pre-gate and tool-selected scopes on the coherent source; actual UI/runtime/native/whole-phase acceptance remains open"}
final = ROOT / "HANDOFF-382.json"
if final.exists():
    raise RuntimeError("Preserve prior final source handoff")
final.write_text(json.dumps(handoff_proof, indent=2) + "\n", encoding="utf-8")
handoff = REPO / "docs/HANDOFF.md"
raw = handoff.read_bytes()
newline = b"\r\n" if b"\r\n" in raw else b"\n"
lines = raw.splitlines(keepends=True)
matched = [index for index, line in enumerate(lines) if line.startswith(b"- **P6-PORTAL-THEME SOURCE WIP01a20b61-20261124:")]
if len(matched) != 1:
    raise RuntimeError("Expected current theme WIP result row")
row = b"- **P6-PORTAL-THEME SOURCE WIP01a20b61-20261124:** source3820549950 adopted exact CSS6 after claim642/normal sync attempt11023 (LOCK_HELD preserved). Trade now uses existing default-light/optional-dark tokens; closest light-positive#287a6f (soft4.5396/surface5.1175), dark focus/existing danger. CSS82274458/shell8c5dd32f/provenance98a4578e/catalog/routes/expected hashes moved together; CSS prefix/layout/JS/API/DOM controls/current tripwire34fe/scope415/P5 guards held, six-file inverse exact. Actual Ruff/format3 GREEN; strictMypy3 AND official full pregate382 RED1 ONLY inherited held Core public2 union3/5 at service/server.py484, identical baseline, fence0/shim0. No suppression, Core edit, Docker/native/runtime dispatch or acceptance. Exact source382 stays available for Root's ordinary owned join; only evidence changes after it. Predicate/source/static full evidence byte-archived and CRC verified: P6-PORTAL-THEME-382-PREGATE.zip; final pointers adoption-01/HANDOFF-382.json. Pre-theme EAB B421/A434 boundary remains separately160094f4 and never qualifies this changed CSS head. Root/owned_merge_prepare received actual dependency; complete coherent pre-gate, affected tests and real unified UI/Hub/role/whole-phase acceptance remain OPEN. Source custody returned to Root after this evidence commit."
lines[matched[0]] = row + newline
ledger = REPO / "docs/spec/mistakes-ledger.md"
before_ledger = ledger.read_bytes()
entry = b"\nOfficial final predicate on exact clean CSS source3820549950 is RED1 solely for the already measured held Core public2 union3/5 at service/server.py484; fence0/shim0 and source unchanged after the predicate. Full stdout/stderr, source/static/before/inverse input proofs are byte-archived/CRC verified in P6-PORTAL-THEME-382-PREGATE.zip. No runtime job was launched and no refusal is waived. Root's owned-component merger received exact source and the unresolved Core owner boundary; the earlier EAB Green source is not promoted into CSS/runtime acceptance.\n"
handoff.write_bytes(b"".join(lines))
ledger.write_bytes(before_ledger + (entry.replace(b"\n", b"\r\n") if b"\r\n" in before_ledger else entry))
print(json.dumps({"handoff_sha256": hashlib.sha256(final.read_bytes()).hexdigest(), "archive_sha256": handoff_proof["archive_sha256"], "source_head": HEAD, "runtime_jobs": 0}))
