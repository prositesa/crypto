"""Claim two disjoint existing Phase6 prerequisites before source authoring."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import re
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
sha = lambda raw: hashlib.sha256(raw).hexdigest()
http_path = R / ".cache/p6-full-closure/early-portal-20261113/core-http-next-preflight-v1/NEXT_HTTP_ADMISSION_CLAIM.json"
verdict_path = R / ".cache/p6-full-closure/canary-schedule-20261113/author-v1/DURABLE_CANARY_VERDICT_FOCUSED_ADDENDUM_V1.json"
assert sha(http_path.read_bytes()) == "8d049444d2966da3d29374925e84ee237bd3cf6d8dfe50dafdb50442c3bf3911"
assert sha(verdict_path.read_bytes()) == "d87b181c562272248b8603815816b6d7e52d1f35fdce8667ee7200e2b3a0a4c2"
http = json.loads(http_path.read_bytes())
verdict = json.loads(verdict_path.read_bytes())
assert sha((R / "src/trader_domain/brain_records.py").read_bytes()) == "f08efe1bb9822c6ee3e7bf6c970a786458d61db7b53afb6ced2233573e93bd99"
specs = [
    {
        "branch": "codex/p6-portal-request-admission",
        "worktree": "p6-portal-request-admission",
        "base": "cc5f2684ed50518ff891cb483dadd519442f0ab4",
        "files": http["smallest_next_reviewable_claim"]["exact4_new_paths"],
        "label": "P6 current-device HTTP admission consumer",
        "author": "/root/p6_acceptance_audit",
        "status": "CLAIMED source4NEW/preflight8d04/baseDevicecc5. Originalkernel/check_request exact; namedpartial reject-only metadata+actualcurrentcookie/hashCSRF/nativecustody. ExplicitinitialpairPOST andcsrf-onlybootstrapPOST engineeringcontract, no GETmutation/generalwriteexemption. UNHOOKEDactualHTTP/UID1002/TLS/Core/SSE/default/native/full6OPEN.",
    },
    {
        "branch": "codex/p6-canary-verdict",
        "worktree": "p6-canary-verdict",
        "base": "2dd641ae70db1cfbbe35b550e4505c8612bfaca5",
        "files": [row[0].removeprefix("NEW ") for row in verdict["proposed_exact_source_lease"]],
        "label": "P6 native durable canary verdict",
        "author": "/root/canary_context_author",
        "status": "CLAIMED exact8/preflightd87b/baseAuto2dd/repaired1PASS5617/formal4running88014. NewCANARY_VERDICTv1/reader7 nativeactualdisposition+exactoriginaldispatch/callhashes, historyDATA only. OriginalAiCallPROBE NOT_CHECKED/receiptHash/debt/budget/currentness/legacygoldensfixed. Realreader-releasebinding/backoff/startup/native/full6OPEN.",
    },
]
utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
now = (
    f"ANSWER {utc} TO ROOT / CODEX-P5 / P6 OWNERS: Root CLAIMS two disjoint requiredPhase6 prerequisites before source, preserving currentPR185/186 formalruns. "
    "HTTPadmission codex/p6-portal-request-admission basedDevicecc5, preflight8d049444, ONLY4NEW portal_http_prelude.py/trader_dash/security.py+dedicateddomain/dashtests, sourceauthor/root/p6_acceptance_audit. "
    "Retainedportal_security/check_request/kernels/alloldtests BYTEFIXED: namedpartial reject-only metadata composition, CSRF_MISSING/UNPAIRED remainsPENDING notgrant; actualcurrentDeviceCustodylookup/check_csrf beforeeveryordinarypairedwrite/reply. "
    "Root explicitLOCALengineering contract: dedicatedinitialPOST/api/v1/devices/pair consumesoriginaloneusepair afteractualHost/client/POST/Origin/fetch/JSON; lostrawCSRF usesdistinctPOST/api/v1/device/csrf withsameactualcurrentcookie/fullmetadata, ONLYrotate+immediateprivateno-store rawreply. "
    "NoGETmutation, plaintextrecovery, expected=presented/fakeexpected/pairedflag/READforWRITE/generalwriteexemption; no inspectedoldpolicyclaimedtoacceptbootstrap. Actualadapter/factory/TLS/nativeUID1002/Core/SSE remainOPEN. "
    "Nativeverdict codex/p6-canary-verdict basedAuto2dd/repaired1PASS5617/formal4running88014, preflightd87b181c, ONLY8 exactpaths inaddendum, sourceauthor/root/canary_context_author. "
    "Root selects newclosedCANARY_VERDICTv1/reader7/25pairs actualnativeaccepted-or-rejected disposition afterunchangedoriginal_probe branch, exactoriginalAiDispatch+AiCallhashes, durablebeforeoriginalreceipt/debtcontinuation. "
    "No newClock failure may silently leave a healthyacceptedcaller; sourceordering/errorguard must be qualified. Original_probe_current/_one/_expire/cancel/budget/statusbusiness/receiptAiCallhash/PROBE NOT_CHECKED/old17goldens fixed. "
    "Historicalrecord/missingverdictUNKNOWN neverliveReady orcachedSTATUS; realrelease/rollbackreaderbinding remainsOPENbeforewriterdeployment, no capabilitydigest-as-grant. "
    "ExistingRootB6/B7 P6 exception owns these prerequisitefiles; inheritedP9 namespace work remainsretained/stoppedsource, currentbrain_recordsMainf08exact, nootheractivewriter/newlaterphaseexpansion. "
    "Pair4source55596/5876/staticb3ae/51UNRUN held; /root/p6_transport_continuation nowowns NONAUTHOR INTEGRATED REVIEW ofexact4+originalcustodyinputs; Rootalone exactnetworkregistration. "
    "Devicefull6PASS3162db5e/Corehealthy2PASS1ba6+full5running90229/Auto1PASS5617+full4running88014 preserved. Native .3windowP5; no ordinaryARM/role/RouterOS/LIVE/paid action. FullPhase6/finaltrain/merge/deployOPEN."
)
def update(root: Path, new_spec: dict | None) -> None:
    assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=root).strip()
    assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=root).strip()
    path = root / "docs/HANDOFF.md"
    old = path.read_bytes()
    text = old.decode("utf-8").replace("\r\n", "\n")
    marker = "## Now (current entries only)\n"
    arabic = "## ملخص للمستخدم (Arabic summary for the user)\n"
    assert text.count(marker) == text.count(arabic) == 1
    lines = text.splitlines()
    anchor = [i for i, line in enumerate(lines) if line.startswith("| P6 early portal device custody |")]
    if not anchor:
        anchor = [i for i, line in enumerate(lines) if line.startswith("| P6 ")][:1]
    assert len(anchor) == 1, "No existing P6 work-board anchor"
    candidates = specs if new_spec is None else [new_spec]
    for spec in reversed(candidates):
        assert not any(line.startswith("| " + spec["label"] + " |") for line in lines)
        lines.insert(anchor[0], f"| {spec['label']} | Codex01a1d35d-6f16 / {spec['author']} / win-naji; {spec['branch']} | {spec['status']} |")
    for i, line in enumerate(lines):
        if line.startswith("| P6 portal operator pairing Unix transport |"):
            cells = line.split("|")
            cells[3] = " Source55596/5876/staticPASSb3ae/51UNRUN; Coreauthor asNONAUTHOR integrated4reviewACTIVE, sourceauthorHOLD/Rootarchitecture exactnetworkclaim. Actualnative1002/1003/SSHclient/IMAGE/HTTPS/CSRF/SSE/default/full6OPEN. "
            lines[i] = "|".join(cells)
    text = re.sub("\n{3,}", "\n\n", "\n".join(lines) + "\n")
    text = text.replace(marker, marker + "\n" + now + "\n", 1)
    text = text.replace(arabic, arabic + "\n- أُسند تنفيذ متطلبَي التحقق الحالي من الجهاز وCSRF وحفظ نتيجة الفحص الأصلية إلى ملفاتهما المحددة. تُراجع قناة الاقتران مستقلاً، والفحوص الكاملة القائمة مستمرة؛ لا قبول أو إغلاق للمرحلة بعد.\n", 1)
    temporary = path.with_name("." + path.name + ".p6-nextclaims.tmp")
    assert not temporary.exists()
    temporary.write_text(text, encoding="utf-8", newline="\n")
    assert path.read_bytes() == old
    os.replace(temporary, path)
    subprocess.run(["git", "add", "--", "docs/HANDOFF.md"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", "Claim current-device admission and original native canary verdict producers"], cwd=root, check=True)

for spec in specs:
    root = R / ".claude/worktrees" / spec["worktree"]
    if root.exists():
        assert subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip() == spec["base"]
        assert subprocess.check_output(["git", "branch", "--show-current"], cwd=root, text=True).strip() == spec["branch"]
        assert not subprocess.check_output(["git", "status", "--porcelain"], cwd=root).strip()
    else:
        subprocess.run(["git", "-c", "core.fsmonitor=false", "worktree", "add", "-b", spec["branch"], str(root), spec["base"]], cwd=R, check=True, stdout=subprocess.DEVNULL)
    if spec is specs[0]:
        assert all(not (root / name).exists() for name in spec["files"])
    update(root, spec)
    subprocess.run(["git", "push", "-u", "origin", spec["branch"]], cwd=root, check=True)
update(R, None)
subprocess.run(["git", "push", "origin", "main"], cwd=R, check=True)
print("TWO_REQUIRED_PHASE6_SOURCE_LEASES_PUBLISHED")
