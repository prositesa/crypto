"""Archive actual normal-main RED3 and claim only the measured new RSS fixture repair."""

import hashlib
import json
from pathlib import Path
import subprocess
import zipfile


C = Path("C:/Users/NSDAA/CRYPTO")
R = C / ".claude/worktrees/p6-phase-join-01a20b61"
A = C / ".cache/integration/p6-phase-join-01a20b61/normal-main-static-17bf"
HEAD = "17bf27b677050d2cad122af024bd452a0dfe43f0"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git(*args):
    return subprocess.check_output(["git", "-C", str(R), *args])


assert git("rev-parse", "HEAD").decode().strip() == HEAD and not git("status", "--porcelain")
process = json.loads((A / "PROCESS.json").read_bytes())
assert process["terminal"] and process["exit"] == 1 and process["source_unchanged"] and process["tool_unchanged"]
text = (A / "stdout.txt").read_text(encoding="utf-8")
findings = [line[3:] for line in text.splitlines() if line.startswith(" - ")]
assert len(findings) == 3
assert all("paper_protection_source.py:" in finding for finding in findings[:2])
assert "test_brain_spawn_helper.py:3093: unpinned subject constant deploy.router.brain_spawn_helper.RSS_CAP_BYTES" in findings[2]
assert "711 changed files (661 .py)" in text and "FENCE-GUARD GREEN net_new=0 files_red=0 shim=0" in text
mypy_line = next(line for line in text.splitlines() if line.startswith("MYPY-COMPLETE-REPORT "))
mypy = Path(mypy_line.removeprefix("MYPY-COMPLETE-REPORT "))
assert "Success: no issues found in 661 source files" in (mypy / "stdout.txt").read_text(encoding="utf-8")
review = C / ".cache/p7-claude-provider/continuation-20261124/b6-ttl-actual-adoption-01a20b62/independent-integrated-review-24aff.json"
assert sha(review.read_bytes()) == "31bd616dc92b6a01d88e10e93d98735d95d2dab63c6047ea03eed494b2fe9a2d"
known = C / ".cache/integration/p6-completion-driver-01a20b61/known-architecture-seven-v2/SOURCE-CONTRACT-PROOF.json"
assert sha(known.read_bytes()) == "e15e375ef57da9028e942ad307c9207e19f008b5490f4ecf1f9213c116ed00dd"
payload = {name: (A / name).read_bytes() for name in ("COMMAND.json", "PROCESS.json", "SOURCE-BEFORE.json", "SOURCE-AFTER.json", "stdout.txt", "stderr.txt")}
payload["complete-mypy/stdout.txt"] = (mypy / "stdout.txt").read_bytes()
payload["complete-mypy/stderr.txt"] = (mypy / "stderr.txt").read_bytes()
payload["known-architecture-seven.json"] = known.read_bytes()
payload["actual-source31-review.json"] = review.read_bytes()
archive = A / "NORMAL-MAIN-STATIC-RESULT.zip"
with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as zipped:
    for name, raw in payload.items():
        zipped.writestr(name, raw)
with zipfile.ZipFile(archive) as zipped:
    assert len(zipped.namelist()) == len(set(zipped.namelist())) == len(payload) and zipped.testzip() is None
    assert all(zipped.read(name) == raw for name, raw in payload.items())
inspection = {**process, "status": "FULL_NORMAL_MAIN_STATIC_RED3_TWO_PROTECTED_PLUS_ONE_NEW_RSS_PIN",
              "changed_files": 711, "python_files": 661, "Mypy": "GREEN661", "fence_net_new": 0,
              "findings": findings, "archive_sha256": sha(archive.read_bytes()), "archive_members": len(payload),
              "source31_review_sha256": sha(review.read_bytes()), "known_seven_contract_sha256": sha(known.read_bytes()),
              "qualifying_B_A_native_run": False}
(A / "ROOT-INSPECTION.json").write_text(json.dumps(inspection, indent=2, sort_keys=True) + "\n", encoding="utf-8")
row = (
    "- **P6-ACTUAL31-JOIN-REVIEW-STATIC-RED3-AND-RSS-REPAIR-CLAIM-20261125 / Codex01a20b61 / p6_completion_driver / win-naji:** "
    "Clean ordinary17bf27b677050d2cad122af024bd452a0dfe43f0 joins returned31/24aff with all2843 outside31/docs3 held; guardd96ffed2, delivery71c5d55a. "
    "SAME actual31/context review31bd616d CLOSED0; source-status18/b05d and final changed-input ordinary251/1214751d are bounded components, earlier243/c048 overlaps and is not additive. "
    "ONE normal-main static17bf/base5c80 covers711files/661Python: Mypy661/fence0 GREEN, exact RED3 = two unchanged protected projections487/512 plus NEW fixture3093 unpinned RSS_CAP_BYTES. "
    "Complete byte/CRC10 archive " + inspection["archive_sha256"] + "; source/tool unchanged. Known seven actual4c HYG causes and same rule/test remain held on six protected inputs; official scope necessarily includes architecture, proofe15e375e; no redundant boundedPG or knownbad B/native run. "
    "Pure public build67f54f2a/census04581cec/archive8c817f23 has174 exact input applicability at17bf d40e9d9a/delivery41c63dee; no rebuild or runtime acceptance. "
    "Root delegates/CLAIMS ONLY existing helper_connection S20 independent literal RSS equality in tests/unit/deploy/test_brain_spawn_helper.py, plus exact B6_FIXTURE_SHA256 consumer in scripts/linux_si9_root_control.py if required; claim/commit/normal sync BEFORE source. "
    "Read actual declared1536*1024*1024; preserve every old assertion/native behavior/value/deadline/Root/Task/OS/IMAGE guard and every other product byte. Same reviewer only for actual privileged consumer delta; bounded official static repairbase17bf next. "
    "Protected11/P5 PAPER/durable recovery/Source17 None-HOLD/default/native actual900s/full B+A/all11+17/finaltrain/release/deploy remain OPEN.\n\n"
)
handoff = R / "docs/HANDOFF.md"
handoff.write_bytes(row.encode() + handoff.read_bytes())
report = R / "docs/evidence/phase-6/report.md"
content = report.read_text(encoding="utf-8")
start = content.index("Status: OPEN.")
end = content.index("\n\n", start)
content = content[:start] + (
    "Status: OPEN. Owner: Codex01a20b61 / win-naji. Current reviewed source is ordinary join `17bf27b677050d2cad122af024bd452a0dfe43f0` on `codex/p6-phase-join-01a20b61`, incorporating returned B6/TTL31 source24aff. "
    "All31 exact source pins and2843 outside31/docs3 paths are proven held; SAME actual31 and joined-context source review31bd616d is CLOSED0. "
    "The new full normal-main static is RED3 as recorded below. Component, build and review evidence does not grant whole phase/native/default/release acceptance."
) + content[end:]
anchor = "## Current results and actual blockers — 2026-11-24\n\n"
assert content.count(anchor) == 1
current = (
    "## Current source and actual blockers — 2026-11-25\n\n"
    "The actual31 ordinary join17bf preserves the returned24aff bytes, current Root product and both documentation histories (source guardd96ffed2, delivery71c5d55a). SAME integrated actual31/context review31bd616d is CLOSED0; its receipt association54f037b5 binds the actual join. "
    "These current statements supersede older pending-wording below only within their stated source/input bounds.\n\n"
    "ONE full official normal-main-base static on exact17bf/base5c80 is RED with three findings: unchanged strict Python AlgoRequest and OrderRequest recursive model_dump projections at paper_protection_source.py487/512, plus the newly exposed unpinned helper.RSS_CAP_BYTES test oracle at test_brain_spawn_helper.py3093. "
    "All711 changed files/661Python were covered; strict Mypy661 succeeds and fence net_new0/shim0 remains GREEN. Complete outputs, full Mypy success and clean source/tool identities are retained in archive " + inspection["archive_sha256"] + ". "
    "Only the genuine new fixture constant pin and its exact B6 fixture-hash consumer are claimed for repair; the protected owner actions remain unchanged. No qualifying B/A or native run followed this RED.\n\n"
    "Ordinary Linux component evidence includes18 status DATA controls on5f (b05d2165), then final changed-input251 controls on24aff (1214751d). The earlier243 controls on5f (c048cfce) overlap the final251 and are not added into a cumulative pass count. "
    "Source31 default180/productTTL900000/idle600000/frame30/cancel30/TERM5 remain unchanged; the separate closed test2 TTL observer uses fixed Root1200/host1500 only. Actual native26/root security/real900s execution and whole B6 are unrun. "
    "Historical21/55/537 retain only their original bounded inputs and are not current whole acceptance.\n\n"
    "The ONE pure public bootstrap build from5f produces wheel67f54f2ae9f1de191e3022801ac14638cc160de23a8b4c97fbf702edc3281647, source census04581cec and archive8c817f23. All174 actual build input SHA/size/mode pins equal17bf (d40e9d9a, delivery41c63dee); the original build receipt remains5f and was not relabeled. "
    "No second build, product import, installed IMAGE, native courier, provider sign-in, release distribution or deployment is claimed.\n\n"
    "The unchanged official scope rule adds tests/architecture for this source delta. The old actual seven HYG findings, their exact causal ASTs, unchanged rule/test and six current protected source pins are retained by source-contract proofe15e375e. "
    "This prevents a knownbad B replay; no rule waiver or manual scope exclusion is used. Protected11 owner adoption/release, actual P5 start→PAPER→durability→restart/recovery, Source17 production budgets None/HOLD, default/IMAGE/native/current whole B+requiredA, all eleven exits and17-project obligations, final ordinary train, release/deploy and memory remain OPEN.\n\n"
)
report.write_text(content.replace(anchor, current + anchor, 1), encoding="utf-8", newline="\n")
(A / "HANDOFF-ROW.txt").write_text(row, encoding="utf-8")
print(json.dumps({"archive_sha256": inspection["archive_sha256"], "inspection_sha256": sha((A / "ROOT-INSPECTION.json").read_bytes()), "findings": findings, "claim_paths": ["tests/unit/deploy/test_brain_spawn_helper.py", "scripts/linux_si9_root_control.py"]}))
