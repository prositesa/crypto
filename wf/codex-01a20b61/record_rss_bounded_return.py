"""Archive actual bounded GREEN, retain both refusals, and return the exact RSS repair paths."""

import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

C = Path("C:/Users/NSDAA/CRYPTO")
R = C / ".claude/worktrees/p6-phase-join-01a20b61"
A = C / ".cache/integration/p6-phase-join-01a20b61/rss-bounded-static-3cd0"
O = C / ".cache/integration/p6-completion-driver-01a20b61/rss-final-delivery-v1"
HEAD = "3cd074123ac66d620690d63c2fc35c31d6e05d8e"
BASE = "17bf27b677050d2cad122af024bd452a0dfe43f0"
FIXTURE = "tests/unit/deploy/test_brain_spawn_helper.py"
CONSUMER = "scripts/linux_si9_root_control.py"


def git(*args):
    return subprocess.check_output(["git", "-C", str(R), *args])


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


assert git("rev-parse", "HEAD").decode().strip() == HEAD and not git("status", "--porcelain")
process = json.loads((A / "PROCESS.json").read_bytes())
assert process["terminal"] and process["exit"] == 0 and process["source_unchanged"] and process["tool_unchanged"]
text = (A / "stdout.txt").read_text(encoding="utf-8")
assert "6 changed files (2 .py)" in text and "FENCE-GUARD GREEN net_new=0 files_red=0 shim=0" in text
assert "PREGATE RED:" not in text and "PREGATE GREEN (static)." in text
paths_b = json.loads(next(line.removeprefix("PREGATE-AFFECTED ") for line in text.splitlines() if line.startswith("PREGATE-AFFECTED ")))
paths_a = json.loads(next(line.removeprefix("PREGATE-LEG-A ") for line in text.splitlines() if line.startswith("PREGATE-LEG-A ")))
assert len(paths_b) == 11 and "tests/architecture" in paths_b and paths_a == []
mypy = Path(next(line.removeprefix("MYPY-COMPLETE-REPORT ") for line in text.splitlines() if line.startswith("MYPY-COMPLETE-REPORT ")))
assert "Success: no issues found in 2 source files" in (mypy / "stdout.txt").read_text(encoding="utf-8")
actual = {path: git("show", HEAD + ":" + path) for path in (FIXTURE, CONSUMER)}
before = {path: git("show", BASE + ":" + path) for path in (FIXTURE, CONSUMER)}
direct = b'    assert helper.RSS_CAP_BYTES == 1_610_612_736\n'
assert actual[FIXTURE].count(direct) == 1 and actual[FIXTURE].replace(direct, b"", 1) == before[FIXTURE]
assert actual[CONSUMER].replace(sha(actual[FIXTURE]).encode(), sha(before[FIXTURE]).encode(), 1) == before[CONSUMER]
assertions_before = Counter(ast.dump(node) for node in ast.walk(ast.parse(before[FIXTURE])) if isinstance(node, ast.Assert))
assertions_after = Counter(ast.dump(node) for node in ast.walk(ast.parse(actual[FIXTURE])) if isinstance(node, ast.Assert))
assert sum(assertions_before.values()) == 385 and sum(assertions_after.values()) == 386 and not assertions_before - assertions_after
changed = git("diff", "--name-only", BASE, HEAD).decode().splitlines()
docs = {"docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md", "docs/evidence/phase-6/report.md"}
assert set(changed) - docs == {FIXTURE, CONSUMER}
build = C / ".cache/integration/p6-sbox-build-5f05-01a20b61/applicability-17bf/CURRENT-BUILD-174-PINS.json"
assert sha(build.read_bytes()) == "859bbfb657bd68e8b4b8284a07885c618e8719abc7a3ffb58f722c701f3c6d1e"
pins = json.loads(build.read_bytes())["selected"]
assert len(pins) == 174 and not set(actual) & set(pins)
pure = C / ".cache/integration/p6-completion-driver-01a20b61/rss-pin-repair-v2/PURE-ADDED-SCOPE-API-PROOF.json"
assert sha(pure.read_bytes()) == "49af628f1aa17e9132ad867ad146a43a15de1de20aa87c457d673d6bf9564b44"
O.mkdir(parents=True, exist_ok=False)
core = {"status": "EXACT_RSS2_REPAIR_BOUNDED_STATIC_GREEN_RUNTIME_HELD_RETURNED",
        "code_head": HEAD, "repair_base": BASE, "files": {path: {"sha256": sha(raw), "bytes": len(raw)} for path, raw in actual.items()},
        "whole_file_inverse_to_reviewed31_baseline": True, "original_assertions_held": 385, "one_direct_independent_pin": True,
        "bounded_static": {"exit": 0, "changed_files": 6, "Python": 2, "Mypy": "GREEN2", "fence_net_new": 0, "B": paths_b, "A": paths_a},
        "whole_normal_main_GREEN_claimed": False, "known_architecture_seven_excluded_or_waived": False,
        "runtime_B_A_or_native": False, "review": "Existing actual31 C0 remains baseline17bf; SAME reviewer extends actual RSS+R8 union once after its return",
        "build174_input_overlap": [], "rebuild": False, "custody": {"returned_to": "RootP6", "active_completion_driver_source_writer": False, "exact_paths": [FIXTURE, CONSUMER]},
        "prior_normal_RED3_archive": "86924b1f723b18a79390fd2297b329925d6616e7b8ab94dc1c27fe6eebd8319c",
        "prior_bounded_nested_RED1_archive": "3b89993e98b81b3ad6010889365c461bafa0521a034eb1ce6c1a458696ab0a64",
        "original_added_scope_API_before_RED1_after_zero_sha256": sha(pure.read_bytes()),
        "whole_phase_native_default_Source17_None_HOLD_protected11_finaltrain_release_deploy": "OPEN"}
(O / "DELIVERY-CORE.json").write_text(json.dumps(core, indent=2, sort_keys=True) + "\n", encoding="utf-8")
payload = {name: (A / name).read_bytes() for name in ("COMMAND.json", "PROCESS.json", "SOURCE-BEFORE.json", "SOURCE-AFTER.json", "stdout.txt", "stderr.txt")}
payload["complete-mypy/stdout.txt"] = (mypy / "stdout.txt").read_bytes()
payload["complete-mypy/stderr.txt"] = (mypy / "stderr.txt").read_bytes()
payload["actual-added-scope-API-proof.json"] = pure.read_bytes()
payload["delivery-core.json"] = (O / "DELIVERY-CORE.json").read_bytes()
archive = O / "RSS-BOUNDED-STATIC-AND-SOURCE-PROOF.zip"
with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as zipped:
    for name, raw in payload.items():
        zipped.writestr(name, raw)
with zipfile.ZipFile(archive) as zipped:
    assert len(zipped.namelist()) == len(set(zipped.namelist())) == 10 and zipped.testzip() is None
    assert all(zipped.read(name) == raw for name, raw in payload.items())
archive_sha = sha(archive.read_bytes())
inspection = {**core, "archive": str(archive), "archive_sha256": archive_sha, "archive_members_unique_CRC_byteverified": len(payload)}
(O / "ROOT-INSPECTION.json").write_text(json.dumps(inspection, indent=2, sort_keys=True) + "\n", encoding="utf-8")
row = (
    "- **P6-RSS2-BOUNDED-STATIC-GREEN-EXPLICIT-RETURN-20261125 / p6_completion_driver:** Exact code3cd074123ac66d620690d63c2fc35c31d6e05d8e/base17bf now passes original full bounded static0:6files/2Python/Mypy2/fence0, source/tool unchanged; archive " + archive_sha
    + ". Literal tool scopeB11 includes mandatory architecture; A=[]; known7 remain unchanged, so no B/runtime/native or manual narrowing. All385 original fixture assertions and every baseline31 byte outside one direct1610612736 pin/exact consumer are held; fixturef05add8e/helperae44b812. "
    "The initial nested pin RED1/3b89993e and original normal RED3/86924b1f are retained; originalchanged_python_lines+unchangedASTguard proves actual before7e6 RED1/current3cd0 (49af628f), old unchanged886 outside actual added lines. "
    "An overbroad pureAPI expectation failed and outer orchestration still committed3cd; history is preserved, and existing checked_commit --preflight now makes validation/add/commit/push dependent rather than relying on the caller. "
    "EXPLICIT RETURN of tests/unit/deploy/test_brain_spawn_helper.py and scripts/linux_si9_root_control.py to RootP6 now; no completion-driver source writer remains. Parent may grant contextual R8 from this final clean return carrier, preserving direct RSS pin and exact updated consumer; SAME review extends RSS+R8 actual union once. "
    "Both paths remain disjoint174 build inputs/no rebuild. Baseline31 C0/251/18/build174 stay bounded; protected11/P5 PAPER/Source17 None-HOLD/default/real900/native/all11+17/fullgates/finaltrain/release/deploy remain OPEN.\n\n"
)
handoff = R / "docs/HANDOFF.md"
handoff.write_bytes(row.encode() + handoff.read_bytes())
report = R / "docs/evidence/phase-6/report.md"
content = report.read_text(encoding="utf-8")
start = content.index("Status: OPEN.")
end = content.index("\n\n", start)
content = content[:start] + (
    "Status: OPEN. Owner: Codex01a20b61 / win-naji. Current source code `3cd074123ac66d620690d63c2fc35c31d6e05d8e` retains the reviewed returned31 ordinary join17bf and adds only a direct independent RSS fixture pin plus its exact fixture-hash consumer. "
    "The RSS repair passes official bounded static against17bf; its SAME actual source review will be extended with the upcoming R8 cohort once, not relabeled from baseline31 review31bd616d. "
    "No whole normal-main GREEN, qualifying runtime, native/default or phase/release acceptance is inferred."
) + content[end:]
anchor = "## Current source and actual blockers — 2026-11-25\n\n"
assert content.count(anchor) == 1
addition = (
    "The measured new RSS oracle is repaired in exact3cd/base17bf: original full bounded static passes0 on6changed files/2Python, strict Mypy2 and fence0, with clean unchanged source/tool. "
    "The literal B11 scope includes tests/architecture and A=[]; known seven protected HYG causes therefore keep B/runtime/native held without manual exclusions. Archive " + archive_sha
    + " retains all original outputs, full Mypy success and source/guard proof. This is bounded static, not whole normal-main GREEN.\n\n"
    "All385 original fixture assertions remain; the new1610612736 equality is a direct helper_connection statement after original RootUID/socket guards and before helper execution. Only the exact B6_FIXTURE_SHA256 consumer changes. "
    "The initial nested S20 pin was not credited by reachable_direct and stayed RED1 (3b89993e); it remains preserved. Pure source analysis using the original changed_python_lines contract and unchanged guard reproduces before7e6 RED1/current3cd0 (49af628f). "
    "The broad probe also examined old unchanged886 and was not an original added-line result. A mistaken outer-call commit after that failed broad expectation is preserved in history; the existing checked_commit --preflight now binds all dependent steps. "
    "Both repair paths are disjoint from174 actual build inputs, so the original67f54 build is reused without rebuild. Both paths are explicitly RETURNED to Root for contextual R8 adoption and a single SAME RSS+R8 review; no source writer remains here.\n\n"
)
report.write_text(content.replace(anchor, anchor + addition, 1), encoding="utf-8", newline="\n")
lessons = R / "docs/spec/lessons.md"
content = lessons.read_text(encoding="utf-8")
needle = "Keep existing self_oracle_guard as the automated prevention; a narrow repair-base static does not promote the still-RED protected whole source, and disjoint artifact inputs do not need rebuilding."
assert content.count(needle) == 1
addition = " Actual original changed_python_lines(base17bf) reproduces nested7e6 RED1/direct3cd0; the official bounded3cd pre-gate then passes Mypy2/fence0 with B11/A[]. Preserve the first refusal. A broader probe's old unchanged886 reference is outside that added-line contract; never call it a new official finding or silently waive it. Keep failed proof and later commits in history, and use checked_commit --preflight so failure stops dependent add/commit/push in the same pipeline."
lessons.write_text(content.replace(needle, needle + addition, 1), encoding="utf-8", newline="\n")
ledger = R / "docs/spec/mistakes-ledger.md"
content = ledger.read_text(encoding="utf-8")
needle = "Bounded static17bf and subsequent SAME RSS+R8 actual review remain required; no knownbad architecture B/native or whole acceptance follows from this repair."
assert content.count(needle) == 1
replacement = (
    "Actual puretext analysis using original changed_python_lines(base17bf) reproduces before7e6 RED1/current3cd0, then official bounded3cd static passes0/Mypy2/fence0/B11/A[]; runtime remains held because architecture is mandatory. "
    "An initial pureAPI probe mistakenly included unchanged old886 beyond the original added-line contract, so its broad zero-finding expectation failed despite the new direct references being accepted. Outer orchestration incorrectly let commit3cd follow that failed proof; preserve history and make future dependent steps atomic with existing checked_commit --preflight. "
    "GREEN archive " + archive_sha + "; original normal3/nested1 refusals remain intact. SAME RSS+R8 actual review remains required; no knownbad architecture B/native or whole acceptance follows."
)
ledger.write_text(content.replace(needle, replacement, 1), encoding="utf-8", newline="\n")
git("diff", "--check")
(O / "HANDOFF-ROW.txt").write_text(row, encoding="utf-8")
print(json.dumps({"archive_sha256": archive_sha, "inspection_sha256": sha((O / "ROOT-INSPECTION.json").read_bytes()), "B": paths_b, "A": paths_a, "source_code_head": HEAD, "explicit_RETURN": [FIXTURE, CONSUMER]}))
