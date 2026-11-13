"""Claim two disjoint missing Phase6 producer prerequisites before any source edits."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
V = R / ".claude/worktrees/p6-canary-verdict"
B = R / ".cache/p6-full-closure/canary-schedule-20261113"
BASE = "56f48ce1d488b1da9b4e7c564792459ff12cb08e"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
proposal_path = B / "author-v1/AUTOMATIC_BACKOFF_QUOTA_IDLE_SOURCE_LEASE_PROPOSAL_V1.json"
assert sha(proposal_path.read_bytes()) == "04900e3b981677bc7deeecd515e51fe13bb05e1f5911bc12a3448b400b4381ff"
proposal = json.loads(proposal_path.read_bytes())
assert proposal["source_pins"] == {name: sha((V / name).read_bytes()) for name in proposal["source_pins"]}
for name, expected in proposal["effective_scope"]["plan_hashes"].items():
    assert sha((R / name).read_bytes()) == expected
review_path = B / "startup-status-review-v1/INDEPENDENT_CONTRACT_REVIEW.json"
assert sha(review_path.read_bytes()) == "4c98b97b95dbba6ae73d0fa52fa40988589958a74fe1d328ba42720bb1e96ec8"
data_paths = [
    "src/trader_domain/brain_wire.py", "src/trader_domain/brain_ids.py",
    "src/trader_safebox/attestd/status_protocol.py",
    "tests/unit/brain/test_current_account_status_wire.py",
    "tests/unit/brain/test_current_status_ids.py",
    "tests/safebox/attestd/test_current_account_status_protocol.py",
]
tasks = [
    ("codex/p6-canary-timers", "p6-canary-timers", "P6 automatic backoff quota and idle producer",
     "/root/canary_context_author", [row["path"] for row in proposal["exact_eight_path_lease"]]),
    ("codex/p6-current-status-data", "p6-current-status-data", "P6 current-account STATUS v2 paired DATA",
     "/root/p6_transport_continuation", data_paths),
]
assert not set(tasks[0][4]) & set(tasks[1][4])
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
E = B / "producer-leases-v1"
assert not E.exists()
E.mkdir()
claims = []
for branch, folder, title, owner, paths in tasks:
    W = R / ".claude/worktrees" / folder
    assert not W.exists()
    probe = subprocess.run(["git", "show-ref", "--verify", "--quiet", "refs/heads/" + branch], cwd=R)
    assert probe.returncode == 1
    claim = {
        "utc": stamp, "task": title, "owner": f"Codex01a1d35d-6f16 / {owner} / win-naji",
        "branch": branch, "worktree": str(W), "base": BASE,
        "effective_phase_owner": "Existing Phase6 B6/B7 under current brain PLAN0b990 + superseding amendments, no later-phase expansion",
        "exact_paths": paths, "source_before": {
            name: sha((V / name).read_bytes()) if (V / name).exists() else None for name in paths
        },
        "frozen_existing_inputs": "Original runtime/verdict record/history-v1/HUMAN/factory/old tests remain fixed except exact own listed paths",
        "authority": "Original native owners final; no new Ready/default model/activation/paid/native/IMAGE/gate waiver",
        "proposal_sha256": sha(proposal_path.read_bytes()) if "timers" in folder else "bc000495722a1886b65cd5a02a70a147182c9387b3c48d0c8249b7015bc5bb11",
        "independent_startup_review_sha256": sha(review_path.read_bytes()),
        "next": "Author exact source/static/inverse/freeze only after Root release; integrated independent source review and original gates remain",
    }
    if "timers" in folder:
        claim["contract"] = proposal["recommended_implementation_contract"]
        claim["limits"] = [
            "Finite original owner, one Event/deadline waiter, actual native verdict reset only; original reserve/debt/currentness final",
            "CS01 exact original completed receipt/intent guard before SID access/dispatch, unknown variants DATA reject only until real new producer integration",
            "No runtime/brain.py/currentSTATUS22 edits. Same-pin automatic Event notification gap remains explicit coordinated dependency",
            "No status/result fabrication for missing verdict UNKNOWN; delayed new step still a new original accounted probe",
            "Original existing budget functions byte/AST exact; only additive advisory check, no grant/debit/refund",
        ]
    else:
        claim["contract"] = {
            "goal": "Six-file pure paired current-account STATUS operation2 metadata/ID slice, explicitly UNHOOKED, not the22path executable vertical",
            "wire": "New AccountStatusCheckV2/AccountStatusReportV2 under existing account.check/status.report; strict native operation_version int2. Exact request keys operation_version/account_id/operation_id/context_sha256, NO session_id. Correlated report mirrors existing native provider/install/version/auth/reason/observed-time DATA fields without SignIn SID.",
            "attestd": "Separate strict account.status version string2 request/output/refusal codecs with NO session_id. Same identity/output fields as correspondingv1 except SID absent; reject duplicate/mixed/unknown/bool/noncanonical/bounds. Any new binding is metadata only, not native receipt/Root admission.",
            "id": "New pure current_status_operation_id_of with canonical SHA256 lowercase64 and fixed tag brain.current-account-status/v1. Closed purpose STARTUP or VERIFIED_VERSION plus exact actual provider/account, HUMAN add+effective activation hashes/generation>=1, current runner start_nonce, actual boot/time domain and stable approved installation hash. Issued/expiry/observed refreshed installation bytes are NOT identity inputs; no time/counter/random/signin/fake HUMAN record.",
            "legacy": "All existingv1 model/validator/codec/function bytes and old tests unchanged except minimal explicit shared frame encode/decode dispatch branches/maps supporting type/version2, fully mapped whole-byte/AST inverse. No v1 validator meaning changed, no SID alias/dummy or Root operation_version fields.",
            "boundaries": "RootPolicy23f70/spawn5b73 and all runtime/account/current-status/services/runner/attestd execution/IMAGE paths BYTEFIXED. Later Homes decoder must return SAME AccountContext and keep existing helper_version2 CALL/STATUS selector-only ABI.",
            "CS01": "New family stays UNHOOKED; no mixed completed row publication before same actual automatic consumer exact-shape guard and genuine cross-family integration checks.",
            "CS02": "No trigger enablement here. Later STARTUP and real verified-version notifications share one actual event attempt key, selected purpose once. Initial missing/compiled-to-installed seed is STARTUP/UNKNOWN, never VERSION; same-pin/raw refresh no newattempt. Root coalescing contract remainsOPEN until genuine producer.",
        }
    (E / (folder + ".json")).write_text(json.dumps(claim, indent=2) + "\n", encoding="utf-8", newline="\n")
    subprocess.run(["git", "-c", "core.fsmonitor=false", "worktree", "add", "-b", branch, str(W), BASE], cwd=R, check=True, stdout=subprocess.DEVNULL)
    claims.append(claim)
    assert not subprocess.check_output(["git", "status", "--porcelain"], cwd=W).strip()
    handoff = W / "docs/HANDOFF.md"
    raw = handoff.read_bytes()
    text = raw.decode("utf-8").replace("\r\n", "\n")
    marker = "## Now (current entries only)\n"
    arabic = "## ملخص للمستخدم (Arabic summary for the user)\n"
    assert text.count(marker) == text.count(arabic) == 1
    paragraphs = [p for p in text.split("\n\n") if not (p.startswith("ANSWER 2026-11-13") and "TO ROOT / CODEX-P5:" in p)]
    now = (
        f"ANSWER {stamp} TO ROOT / CODEX-P5: CLAIM BEFORE SOURCE {title}, owner{owner}/Codex01a1d35d-6f16/win-naji, branch{branch} base56f. "
        f"Exact{len(paths)} paths in producer-leases-v1/{folder}.json, effectivebrain0b990/amendments held. "
        "Timereight04900 requires original actualnative verdict ACCEPTED_CURRENT reset only, original debt/budget/currentness/no paid authority, CS01 exactold receipt guard, existing Event one-deadline waiter; runtime/oldtests held. "
        "CurrentSTATUSdata6 selected under independent4c98OPEN2; operation2 noSID pairedmetadata/puretaggedID only, ALLexecution/Roothelpers/IMAGEheld. "
        "CS01 newfamily UNHOOKED until sameowner guard/real integration, CS02 STARTUP/versiononeattempt+initialseed distinction remainsbeforetriggerenablement. "
        "Both goals UNIMPLEMENTED untilRootrelease/authorwork; source/static/inverse/freeze then independentbatch/preflight/healthyfirst/gates. "
        "CurrentHTTP6a957FROZEN/staticsPASS/IRdeltaACTIVE/PGpending; Pairfull8RUNNING11980 andverdictfull4RUNNING39844, notterminal. "
        "P5 app/IMAGE/.3maintenance leasesheld, no additional broadsource/nativeoperation. FullPhase6 OPEN."
    )
    text = "\n\n".join(paragraphs).replace(marker, marker + "\n" + now + "\n", 1)
    board_marker = "| P6 automatic post-signin canary producer |"
    lines = text.splitlines()
    matches = [i for i, line in enumerate(lines) if line.startswith(board_marker)]
    assert len(matches) == 1
    row = f"| {title} | Codex01a1d35d-6f16 / {owner} / win-naji; {branch} | CLAIMED exact{len(paths)} before source, lease producer-leases-v1/{folder}.json/base56f. SourceUNIMPLEMENTED; static/inverse/freeze + independentreview/actualgatesNEXT. Dependencies/no native or fullphase acceptance explicit. |"
    assert not any(line.startswith("| " + title + " |") for line in lines)
    lines.insert(matches[0] + 1, row)
    text = ("\n".join(lines) + "\n").replace(arabic, arabic + "\n- حُجز تنفيذ محفزات التراجع والحصة والخمول، وعقد بياناتSTATUS عند الإقلاع، في ملفات منفصلة قبل التعديل. لا يعد الحجز تنفيذًا أو قبولًا؛ التشغيل الكامل وربطه وضوابطه باقية.\n", 1)
    tmp = handoff.with_name(".HANDOFF.producer-claim.tmp")
    assert not tmp.exists()
    tmp.write_text(text, encoding="utf-8", newline="\n")
    assert handoff.read_bytes() == raw
    os.replace(tmp, handoff)
    subprocess.run(["git", "add", "--", "docs/HANDOFF.md"], cwd=W, check=True)
    subprocess.run(["git", "commit", "-m", "Claim " + title + " on the current retained source"], cwd=W, check=True)
    subprocess.run(["git", "push", "-u", "origin", branch], cwd=W, check=True)

assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=R).strip()
assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=R).strip()
path = R / "docs/HANDOFF.md"
raw = path.read_bytes()
text = raw.decode("utf-8").replace("\r\n", "\n")
paragraphs = text.split("\n\n")
own = [p for p in paragraphs if p.startswith("ANSWER 2026-11-13") and "TO ROOT / CODEX-P5:" in p]
assert len(own) == 1
text = text.replace(own[0], own[0] + " Exact disjoint Timers8+CurrentSTATUSdata6 CLAIMS committed/pushed BEFORE SOURCE on codex/p6-canary-timers andcodex/p6-current-status-data, same56f retainedbase/19pins/plan0b990. SourceUNIMPLEMENTED; Rootreleases after currentHTTP6independentdelta. NewdatafamilyUNHOOKED/CS01oldshape guard coordinated; CS02oneattempt/realversionclassifier beforeenablement. Leases producer-leases-v1; allotherbusy source/Roothelpers held.", 1)
lines = text.splitlines()
idx = next(i for i, line in enumerate(lines) if line.startswith("| P6 automatic post-signin canary producer |"))
for claim in claims:
    assert not any(line.startswith("| " + claim["task"] + " |") for line in lines)
    lines.insert(idx + 1, f"| {claim['task']} | {claim['owner']}; {claim['branch']} | CLAIMED exact{len(claim['exact_paths'])}/base56f before source; producer-leases-v1. SourceUNIMPLEMENTED; Rootrelease/static/freeze/independentreview/actualgatesNEXT. No executablecurrentSTATUS/native/default/full6 acceptance. |")
text = "\n".join(lines) + "\n"
tmp = path.with_name(".HANDOFF.producer-claims-main.tmp")
assert not tmp.exists()
tmp.write_text(text, encoding="utf-8", newline="\n")
assert path.read_bytes() == raw
os.replace(tmp, path)
subprocess.run(["git", "add", "--", "docs/HANDOFF.md"], cwd=R, check=True)
subprocess.run(["git", "commit", "-m", "Record disjoint Phase 6 timer and current-status data source claims"], cwd=R, check=True)
subprocess.run(["git", "push", "origin", "main"], cwd=R, check=True)
print("P6_TIMERS8_CURRENTSTATUS6_CLAIMS_PUBLISHED_SOURCE_UNCHANGED", flush=True)
