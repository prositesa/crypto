"""Claim a bounded existing producer prerequisite before cache-only authoring."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
C = R / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1"
ext = lambda p: Path("\\\\?\\" + str(p))
sha = lambda b: hashlib.sha256(b).hexdigest()
proposal_path = ext(C / "candle-completeness-observation-producer-preflight-v1/ORIGINAL_CANDLE_OBSERVATION_LEASE_PROPOSAL_R2.json")
proposal_raw = proposal_path.read_bytes()
assert sha(proposal_raw) == "fb1b59c12631a97e3d6230a5152ee54b5b62b2ebd406a2ec31445c533d0eb117"
proposal = json.loads(proposal_raw)
for name, record in proposal["plans"].items():
    assert sha((R / name).read_bytes()) == record["sha256"], name
for name, record in proposal["evidence_inputs"].items():
    assert sha((W / name).read_bytes()) == record["sha256"], name
files = {**proposal["minimum_lease"], proposal["optional_fifth_dependent_metadata_only"]["path"]: {"sha256": proposal["optional_fifth_dependent_metadata_only"]["sha256"], "bytes": proposal["optional_fifth_dependent_metadata_only"]["bytes"], "scope": "OPTIONAL exact compile-proven PAGE co_firstlineno literals ONLY"}}
for name, record in files.items():
    assert sha((W / name).read_bytes()) == record["sha256"]
assert [s for s in (R / "docs/ARCHITECTURE.md").read_text(encoding="utf-8").splitlines() if "AR-P-03" in s] == [s for s in (W / "docs/ARCHITECTURE.md").read_text(encoding="utf-8").splitlines() if "AR-P-03" in s]
canonical_specs = {name: sha((R / name).read_bytes()) for name in ("docs/spec/master-prompt.md", "docs/spec/readme-answers.md", "docs/spec/RULES-PRECEDENCE.md", "docs/ARCHITECTURE.md")}
assert canonical_specs["docs/spec/readme-answers.md"] == "2b73d03415792ea820ba78bce760670c613b1d5f2e96fd3010482438cc49e2b9"
lease = {
    "at": datetime.now(timezone.utc).isoformat(),
    "status": "CLAIMED_CACHE_SOURCE_ONLY_WAIT_ROOT_PUBLISH_SYNC_ATTEMPT_AND_RELEASE",
    "owner": "/root/postcommit_controls; Root Codex01a1d35d / win-naji physical integrator; same PR181 actual native PAPER default prerequisite",
    "proposal_sha256": sha(proposal_raw),
    "files_before": files,
    "effective_owner": proposal["effective_owner"],
    "canonical_authoritative_specs": canonical_specs,
    "canonical_vs_branch_review": "Master prompt and RULES-PRECEDENCE exact; AR-P-03 rows exact. Canonical readme has later user amendments (no Windows product tests; AnyIO maintenance isolated PR188; actual handover/continue/document rules; no provider signins before P7/P8; OBSERVE/PAPER/SHADOW never skipped). Read applicable additions; no new Candle/Core write/authority scope. Branch old readme is not authority over canonical.",
    "implementation_scope": proposal["implementation_goal"],
    "tests": proposal["meaningful_controls"],
    "old_test_exceptions": "Only explicitly affected StageA assertions expecting None/original completeness as_of=now; all unrelated tests/old guard/coverage/Root/oracle semantics remain. Preserve original pre-change evidence. No source-body relocation.",
    "optional_metadata_scope": proposal["optional_fifth_dependent_metadata_only"],
    "excluded": proposal["held_excluded"],
    "dispatch": "CACHE source/text patches only after Root release. No physical W/main edits, Git mutations, Docker/pytest/Mypy/product imports/router/jobs. Configured Ruff/format and stdlib AST/compile-only permitted when source candidates freeze; preserve every initial failure. Root owns actual configured types/runtime gates.",
    "integration": "Do not physically integrate these files before terminal required evidence for current cdae AH/new19. New candidates must preserve original product limits/data/lineage and original error/abort/end; no witness from getter or unrelated frame. No new age3s policy, Domain DTO or polling.",
    "qualified_history": "Accepted Phase1-3 report is historical provenance, not current changed-source acceptance. P1 separate plan NOT_LINKED in bounded references; effective AR-P-03/T14, MV a7f9, P5 d89 apply.",
    "sync": "Exact sync6797 attempted and terminal LOCK_HELD1. Claim is published by ordinary tracked Git push; a new exact sync attempt follows this commit. Ignored cache/shared-memory GitHub mirror remains unconfirmed until actual successful sync; never override live lock.",
}
T = R / ".cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/P5_ORIGINAL_CANDLE_OBSERVATION_PRODUCER5_LEASE.json"
assert not T.exists()
lease_raw = json.dumps(lease, indent=2).encode("utf-8") + b"\n"
lease_sha = sha(lease_raw)
updates = []
for root in (W, R):
    p = root / "docs/HANDOFF.md"
    before = p.read_bytes()
    lines = before.decode("utf-8").splitlines()
    indexes = [i for i, s in enumerate(lines) if s.startswith("ANSWER ") and "Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji." in s]
    assert len(indexes) == 1
    i = indexes[0]
    start = lines[i].index("Postcontrols reads only")
    end = lines[i].index("All17exits", start)
    lines[i] = lines[i][:start] + (
        "Original candle observation prerequisite CLAIMED cache-only to postcommit_controls, lease " + lease_sha + ": CandleStore/market_source + stream/StageA tests; optional PAGE literal pins only. Effective owner Phase3 AR-P-03/T14, MV a7f9, P5 d89 E17/E19; no wholesale old-phase reopening. Genuine producer timestamp and existing OwnedSeries field; no getter restamp/new DTO/heartbeat/age limit. Canonical later readme2b73 reviewed, branch old79e8 is not authority. No physical integration before current cdae AH/new19 terminal evidence. "
    ) + lines[i][end:]
    lines[i] = lines[i].replace("SYNC56094LOCK_HELD1", "SYNC6797 terminal LOCK_HELD1", 1)
    prefix = "| P5 original candle observation producer |"
    assert not any(s.startswith(prefix) for s in lines)
    factory_idx = next(j for j, s in enumerate(lines) if s.startswith("| P5 genuine native PAPER input factory |"))
    lines.insert(factory_idx + 1, prefix + " RootCodex01a1d35d / postcommit_controls / win-naji; samePR181 prerequisite | CLAIMED cache-only lease" + lease_sha + ". Four substantive paths: CandleStore, market_source, stream/StageA controls; fifth only compile-proven PAGE line literals. Phase3 AR-P-03/T14 +MV a7f9 +P5 d89 E17/E19; actual original observation/lineage and existing field, no getter restamp/DTO/age limit. No physical merge/types/runtime yet; await Root release after publish/sync attempt. |")
    updates.append((p, before, ("\n".join(lines) + "\n").encode("utf-8")))
    p = root / "docs/evidence/phase-5/report.md"
    before = p.read_bytes()
    text = before.decode("utf-8")
    marker = "ربطCore/OMS/admin وزمن مشاهدة الشموع والقبول الافتراضي لم يكتملوا."
    assert marker in text
    text = text.replace(marker, "أُسند منتج وقت مشاهدة الشموع الأصلي إلى postcommit_controls في أربعة ملفات مصدر/اختبار، وخامس لأرقام أسطر PAGE المثبتة فقط؛ التأليف في cache بعد تسجيل النطاق، دون دمج أو قبول بعد. ربط Core/OMS/admin والقبول الافتراضي ما زالا غير مكتملين.", 1)
    updates.append((p, before, text.encode("utf-8")))
for p, before, after in updates:
    assert p.read_bytes() == before
T.write_bytes(lease_raw)
for p, before, after in updates:
    p.write_bytes(after)
environment = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
for root in (W, R):
    subprocess.run(["git", "-c", "core.fsmonitor=false", "commit", "--only", "-m", "docs: claim genuine candle observation prerequisite with exact scope", "--", "docs/HANDOFF.md", "docs/evidence/phase-5/report.md"], cwd=root, env=environment, check=True)
    print("COMMIT", root, subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip())
print("LEASE", lease_sha)
