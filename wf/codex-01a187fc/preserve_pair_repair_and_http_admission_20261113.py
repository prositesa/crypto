"""Preserve two separately owned frozen deliveries and their current review debt."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/early-portal-20261113"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
specs = [
    {
        "root": R / ".claude/worktrees/p6-portal-pairing",
        "branch": "codex/p6-portal-pairing",
        "evidence": B / "pairing-author-v1/pair01-02-repair-checkpoint-002-final",
        "checkpoint": "b48318e7a009b7f41b8039804c7a4a9fbde4ad5d1556423f59b68195dc51cbd6",
        "static": B / "pairing-author-v1/pair01-02-repair-static-004/RESULT.json",
        "row": "P6 portal operator pairing Unix transport",
        "title": "Retire original pairing resources and retain primary failure notification",
        "status": " Source2repairb483/productab9/test6dab/staticPASSca24/proof8635, old53AST+56cprefixexact/new54. Oldbaselinee62b2P2F preserved; adjacentparentFDoldruntimeUNMEASURED. Integrateddelta/currentPG thenfailed2+new1NEXT; native/default/full6OPEN.",
        "rule": "Owned cleanup must continue through every peer, path and parent descriptor after any earlier failure. Cancelled-before-entry Tasks cannot supply coroutine-finally cleanup; sweep the original owner map and guarantee original-primary notification even when secondary cleanup fails.",
    },
    {
        "root": R / ".claude/worktrees/p6-portal-request-admission",
        "branch": "codex/p6-portal-request-admission",
        "evidence": B / "http-admission-author-v1/checkpoint-003-final-source-static",
        "checkpoint": "51415181d0251007e993f86d0628b1ee75702abcfee06c7ac64f964e9825ec37",
        "static": B / "http-admission-author-v1/static-004/RESULT.json",
        "row": "P6 current-device HTTP admission consumer",
        "title": "Compose original HTTP policy with current device and hash CSRF custody",
        "status": " Source4final5141/staticPASSb9c6/proofda0d/70ALLUNRUN, old10inputsBYTEEXACT. PartialPENDING nevergrant; actualcurrentcookie/hashCSRF, explicitinitialpair/csrf-onlybootstrap. NonauthorIR/architecture/healthyfirst/nativeHTTP/TLS/Core/SSE/default/full6OPEN.",
        "rule": "A partial HTTP metadata prelude grants nothing. Ordinary writes consume the original current cookie and stored CSRF hash, then recheck currentness before private completion; initial pairing and token-only bootstrap remain explicit narrow routes, with one redacted refusal event and no replay after an uncertain committed response.",
    },
]
utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
now = (
    f"ANSWER {utc} TO ROOT / CODEX-P5: SamePairauthor delivered two FROZEN separategoals, allruntimeUNRUN aftersourcechanges. "
    "Pair187 lifecycle2repair b48318e7/productab9/test6dab/static2PASSca24/proof8635; ONLYEndpoint.close/_done/_finish_close +twohelpers, no newstate, wholeold5df inverse andwhole_serve/auth/framing/currentness exact. "
    "Residualoriginalclients swept afteractualTaskretirement withsameFDguards/allcleanupattempts; primaryretained+cancel/notify finally, parentFDretirementfinally. Alloriginal53byteprefix/ASTfixed, append1=>54. "
    "Originale62b actual2PASS2FAIL preserved; parentFDadjacentbranchsource-onlyoldruntimeUNMEASURED, new1control no historicalcure. Rootnonauthordelta/currentPG thenoriginalfailed2+new1 only. "
    "HTTP4final51415181/prelude df850/securitye9e6/domain4110/dasha831/statics4PASSb9c6/proofda0d, all70UNRUN/original10inputsBYTEEXACT. "
    "No oldkernel/check_request change: namedpartialREJECT/PENDING_CSRF nevergrant, actualoriginalcustody/currentcookie/hashbefore/afterwrite; explicitinitialpair andcsrf-onlybootstrap only, no genericwriteexemption/GETmutation/expected=presented. "
    "Committedlost/refusedreplyuncertain/no internalreplay, currentness rechecked atprivateencoding, onefixedredactedevent/backlog128+dropcount; actualHTTP/eventpublisher/TLS/native1002/Core/SSE/factory remainUNHOOKED. "
    "Rootpreservesbothgoalswithrules/ledger SAME respectivecommit; independentreviews andactualarchitecture/normalgatesNEXT, no earlynativeadmission/phaseacceptance. "
    "Nativeverdict56f IR8324CLOSED0/PG4GREEN/firsthealthy2PASS1a154; remaining37+affectedscopeNEXT. Startup/currentSTATUSbc000495 sourceproposal22paths stillUNIMPLEMENTED/ownercoordination, Rootexecutorheld. "
    "ExistingAuto7634/Core7699/Device3162 passes reused. P5nativewindow/IMAGE/app leasesheld; allfullPhase6/finaltrain/verifiedmerge/deployOPEN."
)
heads = {}
for spec in specs:
    root, E = spec["root"], spec["evidence"]
    packet_path = E / "CHECKPOINT.json"
    assert sha(packet_path.read_bytes()) == spec["checkpoint"]
    packet = json.loads(packet_path.read_bytes())
    assert sha((E / "SOURCE_PROOF.json").read_bytes()) == packet["source_proof_sha256"]
    assert sha(spec["static"].read_bytes()) == packet["static_receipt_sha256"]
    for name, row in packet["files"].items():
        assert sha((root / name).read_bytes()) == row["sha256"], name
    assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=root).strip()
    docs = ["AGENTS.md", "docs/spec/mistakes-ledger.md", "docs/HANDOFF.md"]
    original = {name: (root / name).read_bytes() for name in docs}
    texts = {name: raw.decode("utf-8").replace("\r\n", "\n") for name, raw in original.items()}
    stop = "## 5. Before you stop (or when a usage limit is near)"
    rule = "- " + spec["rule"] + "\n\n"
    assert texts["AGENTS.md"].count(stop) == 1 and rule not in texts["AGENTS.md"]
    texts["AGENTS.md"] = texts["AGENTS.md"].replace(stop, rule + stop, 1)
    texts["docs/spec/mistakes-ledger.md"] += (
        "\n\n### 2026-11-13 Root / Phase6: " + spec["title"] + "\n\n"
        + spec["rule"] + " Frozen checkpoint " + spec["checkpoint"] + "; source/static only. "
        "Original failures, first coherent WIPs and static refusals remain preserved. "
        "Actual current-owner/UID/native/HTTP/default qualification and full Phase6 remain OPEN; source review is not runtime cure. "
        "Pair old53 are exact with one new adjacent parent-FD control; that third old branch remains runtime-unmeasured. HTTP old10 inputs stay byte-exact and all70 runtime UNRUN.\n"
    )
    marker = "## Now (current entries only)\n"
    arabic = "## ملخص للمستخدم (Arabic summary for the user)\n"
    assert texts[docs[2]].count(marker) == texts[docs[2]].count(arabic) == 1
    lines = texts[docs[2]].replace(marker, marker + "\n" + now + "\n", 1).splitlines()
    indexes = [i for i, line in enumerate(lines) if line.startswith("| " + spec["row"] + " |")]
    assert len(indexes) == 1
    cells = lines[indexes[0]].split("|")
    cells[3] = spec["status"]
    lines[indexes[0]] = "|".join(cells)
    texts[docs[2]] = ("\n".join(lines) + "\n").replace(arabic, arabic + "\n- حُفظ إصلاح إنهاء الاقتران ومكوّن حماية الطلبات في فرعين مستقلين، وفحوصهما الثابتة ناجحة. المراجعة والتشغيل المتأثر والربط الفعلي باقية؛ النتائج الأصلية محفوظة ولا إغلاق للمرحلة بعد.\n", 1)
    for name in docs:
        target = root / name
        temporary = target.with_name("." + target.name + ".pair-http-source.tmp")
        assert not temporary.exists()
        temporary.write_text(texts[name], encoding="utf-8", newline="\n")
        assert target.read_bytes() == original[name]
        os.replace(temporary, target)
    subprocess.run(["git", "add", "--", *packet["files"], *docs], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", spec["title"]], cwd=root, check=True)
    subprocess.run(["git", "push", "origin", spec["branch"]], cwd=root, check=True)
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=root, text=True).strip()
    count = len(subprocess.check_output(["git", "ls-files", "-z"], cwd=root).split(b"\0")) - 1
    assert count == 2503
    heads[spec["branch"]] = head
    (E / "ROOT_SOURCE_FREEZE.json").write_text(json.dumps({"head": head, "tree": tree, "count": count, "files": packet["files"], "runtime": "UNRUN_CHANGED_SCOPE", "integrated_review": "OPEN"}, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("FROZEN_GOAL_SOURCE", spec["branch"], head, tree, flush=True)

assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=R).strip()
path = R / "docs/HANDOFF.md"
before = path.read_bytes()
text = before.decode("utf-8").replace("\r\n", "\n")
marker = "## Now (current entries only)\n"
arabic = "## ملخص للمستخدم (Arabic summary for the user)\n"
assert text.count(marker) == text.count(arabic) == 1
lines = text.replace(marker, marker + "\n" + now + "\n", 1).splitlines()
for spec in specs:
    indexes = [i for i, line in enumerate(lines) if line.startswith("| " + spec["row"] + " |")]
    assert len(indexes) == 1
    cells = lines[indexes[0]].split("|")
    cells[3] = spec["status"] + " Sourcehead" + heads[spec["branch"]][:9] + ". "
    lines[indexes[0]] = "|".join(cells)
text = ("\n".join(lines) + "\n").replace(arabic, arabic + "\n- حُفظ إصلاح إنهاء الاقتران ومكوّن حماية الطلبات في فرعين مستقلين، وفحوصهما الثابتة ناجحة. المراجعة والتشغيل المتأثر والربط الفعلي باقية؛ النتائج الأصلية محفوظة ولا إغلاق للمرحلة بعد.\n", 1)
temporary = path.with_name("." + path.name + ".pair-http-pointer.tmp")
assert not temporary.exists()
temporary.write_text(text, encoding="utf-8", newline="\n")
assert path.read_bytes() == before
os.replace(temporary, path)
subprocess.run(["git", "add", "--", "docs/HANDOFF.md"], cwd=R, check=True)
subprocess.run(["git", "commit", "-m", "Record separately preserved pairing repair and current-device HTTP admission"], cwd=R, check=True)
subprocess.run(["git", "push", "origin", "main"], cwd=R, check=True)
print("PAIR_REPAIR_AND_HTTP_SOURCE_PRESERVED")
