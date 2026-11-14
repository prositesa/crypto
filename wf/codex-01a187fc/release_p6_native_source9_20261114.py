"""Release only reviewed native release source9 into an isolated claimed review branch."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
sha = lambda b: hashlib.sha256(b).hexdigest()
items = {
    "native-release-version196-context-companion-v1/P5_PHYSICAL_SOURCE_HANDOVER_REQUEST.json": "0fe33e75080b69042f9e270b860d4f10479e07076957d626861a29daa961d09a",
    "native-release-producer-cache-review-v1/CORRECTED9_JOINED_SOURCE_REVIEW.json": "a050be62815e673c08163a48d51555aa2860bd65df424950825cb40f1e887551",
    "native-release-producer-cache-review-v1/PRODUCTION5_CORRECTED_DELTA_REVIEW.json": "cdaa4a1506e21cf530b8d48a0eaf0337c1f2c9cdf34eba9b4c5cf1d8397ab4d2",
    "native-release-producer-cache-review-v1/TEST4_CORRECTED_DELTA_REVIEW.json": "4f9e5ced7822d96f60c45511a0e097fa634f52f43844447d1397b9bd0a9edeb7",
    "native-release-version196-context-companion-v1/INDEPENDENT_REVIEW.json": "aba3e24d2c8e1afef0ca73d42919282053de4333bd93fd1dcfcf5bf512ac612c",
    "native-release-producer-cache-open4-repair-claim-v1/CLAIM.json": "52115ba5fc5e963f3472b6bd57f0399240fd1f89c218a86b544fc09374cabeb6",
    "native-release-producer-cache-open4-repair-author-v1/checkpoint-001-final-open4-repair/CHECKPOINT.json": "c64f8f44c284ceb77d5c6ef9e84dbc54afb4fc979efca6e31be75949dc3ee200",
}
packets = {}
for name, expected in items.items():
    raw = (B / name).read_bytes()
    assert sha(raw) == expected
    packets[name] = json.loads(raw)
request = packets["native-release-version196-context-companion-v1/P5_PHYSICAL_SOURCE_HANDOVER_REQUEST.json"]
claim = packets["native-release-producer-cache-open4-repair-claim-v1/CLAIM.json"]
joined = packets["native-release-producer-cache-review-v1/CORRECTED9_JOINED_SOURCE_REVIEW.json"]
prod = packets["native-release-producer-cache-review-v1/PRODUCTION5_CORRECTED_DELTA_REVIEW.json"]
assert prod["closed_prior_findings"] == 4 and prod["open_findings"] == []
assert packets["native-release-version196-context-companion-v1/INDEPENDENT_REVIEW.json"]["open_findings"] == []
for name, expected in claim["plan_precedence_hashes"].items():
    assert sha((R / name).read_bytes()) == expected
assert "deploy/router/bootstrap.toml" not in request["target_source9"]
current_before = {}
base_before = {}
target = {}
environment = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
cp = B / "native-release-producer-cache-open4-repair-author-v1/checkpoint-001-final-open4-repair/candidate"
for name, expected in request["prospective_before9"].items():
    raw = subprocess.check_output(["git", "-c", "core.fsmonitor=false", "show", request["prospective_base"] + ":" + name], cwd=R, env=environment)
    assert sha(raw) == expected, name
    base_before[name] = sha(raw)
    current_before[name] = sha((R / name).read_bytes())
    assert current_before[name] == joined["physical_before9"][name], name
    source = (B / "native-release-version196-context-companion-v1/target" / name) if name == "tests/unit/deploy/test_image_context.py" else cp / name
    target[name] = sha(source.read_bytes())
    assert target[name] == request["target_source9"][name]
assert sum(current_before[n] == base_before[n] for n in current_before) == 8
evidence = {
    "at": datetime.now(timezone.utc).isoformat(),
    "status": "EXPLICIT_PHYSICAL_SOURCE9_HANDOVER_TO_CLAIMED_ISOLATED_BRANCH_ONLY",
    "from_owner": "RootP5 Codex01a1d35d-362d / win-naji",
    "to_owner": "RootP6 Codex01a1d35d-6f16 / win-naji",
    "authorization": "Create/claim codex/p6-native-release-facts review branch from exact Version1966b080609c48cf7a9b10988c2608d802302b50b48; after claim/commit/sync attempt apply only target9 validated here and continue meaningful source/dependency/integration checks. Existing canonical checkout remains memory/cache/coordination owner.",
    "prospective_base": request["prospective_base"],
    "prospective_before9": base_before,
    "canonical_before9": current_before,
    "target9": target,
    "source_review_evidence": items,
    "source_review_limits": "Root read actual request, joined independent Source9 review, four production closure dispositions, actual test4 source disposition, literal companion/proof; verified original/base/target9 bytes. This is ownership/source staging permission, not a new Root full-runtime review or source acceptance.",
    "context_dependency": "Canonical test_context add4 differs from Version1965383 in the actual brain_account_homes MF hash. Target97ad explicitly retains Version1961764 with only reviewed one-literal companion. Do not overwrite canonical add4, retag c64, or silently treat Version196 as main acceptance.",
    "unchanged_invariants": claim["invariants"],
    "excluded": [
        "No edits to canonical main/P5 physical source9; integrate only in claimed temporary review worktree and preserve all source.",
        "Core/Store/app/runtime, market schema10 originals, release_manifest, protected bootstrap, vault, credentials and other source owners remain held.",
        "No Docker/native/ARM/router/build/deploy/RouterOS/activation/runtime/LIVE window is granted by this source handover. Current x86 runtime window is separately coordinated.",
        "No new daemon/endpoint/SetUID/sudo or privilege policy, no fake installed DB/schema/image/UID/falseLIVE/PASS/Ready; absent original Core export/market producer remains HOLD.",
        "All155 cases and actual Root healthy-first/source-owner/EOF/signal/partialHOLD/retirement controls remain unrun or unfinished; preserve exact debt. No unfinished auto-merge or main merge."
    ],
    "next": "P6 records exact branch claim before mutation, continues actual source integration/dependency qualification and causal native controls. New scope or shared files need original-owner release. Full L10/P5/P6 acceptance remains OPEN.",
    "sync": "Ordinary tracked claim/release pointers will be pushed; required synchronizer is genuinely live owner4920 and may return LOCK_HELD. Do not override it. Mirror individual finalized artifacts only when remotely verified."
}
out = R / ".cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/P6_NATIVE_RELEASE_SOURCE9_PHYSICAL_HANDOVER.json"
assert not out.exists()
raw = json.dumps(evidence, indent=2).encode("utf-8") + b"\n"
release_sha = sha(raw)
updates = []
for root in (W, R):
    p = root / "docs/HANDOFF.md"
    before = p.read_bytes()
    lines = before.decode("utf-8").splitlines()
    row = "| P6 L10 bundle and manifest |"
    indexes = [i for i, line in enumerate(lines) if line.startswith(row)]
    assert len(indexes) == 1
    lines[indexes[0]] = row + " RootP6Codex01a1d35d-6f16 / win-naji; isolated source branch after exact claim | P5 explicit PHYSICAL SOURCE9 handover " + release_sha + " permits only reviewed target9/c64+Version196 companion97ad on claimed codex/p6-native-release-facts from6b080. Canonical source9 stays frozen; all155/native Root controls/current gates/fullL10/merge/release OPEN. No Core/Store/app/schema10/router/build/deploy/runtime/LIVE window release. |"
    anchor = next(i for i, line in enumerate(lines) if line.startswith("ANSWER ") and "Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji." in line)
    lines.insert(anchor + 1, "ANSWER " + evidence["at"] + " TO CODEX-P6 FROM ROOT-P5: explicit PHYSICAL SOURCE9 branch-only handover " + release_sha + ". Verified request0fe33/joineda050/prodC0cdaa/test4f9e/targetleafaba3 and actual9 before/target bytes; Version1966b080 branch preserves MF1764 via97ad. After exact P6 branch claim, integrate target9 in temporary review copy only, qualify current dependencies and author actual Root controls. Canonical source9/Core/Store/app/market10/router/runtime/build/deploy/LIVE remain held. All155UNRUN/debt/fullL10/P5/P6OPEN. Existing x86 runtime window separately coordinated; no source permission implies acceptance or auto-merge.")
    updates.append((p, before, ("\n".join(lines) + "\n").encode("utf-8")))
for p, before, after in updates:
    assert p.read_bytes() == before
out.write_bytes(raw)
for p, before, after in updates:
    p.write_bytes(after)
for root in (W, R):
    subprocess.run(["git", "-c", "core.fsmonitor=false", "commit", "--only", "-m", "docs: hand reviewed native release source to isolated P6 branch", "--", "docs/HANDOFF.md"], cwd=root, env=environment, check=True)
    print("COMMIT", root, subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip())
print("PHYSICAL_SOURCE9_HANDOVER", release_sha)
