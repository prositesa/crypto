from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
E = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/main-pointer193-v1"
assert not E.exists()
assert subprocess.check_output(["git", "branch", "--show-current"], cwd=R).strip() == b"main"
assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=R).strip()
source_head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=W).decode().strip()
source_hf = (W / "docs/HANDOFF.md").read_bytes()
hf = R / "docs/HANDOFF.md"
old = hf.read_bytes()
parts = old.decode("utf-8").split("\n\n")
matches = [i for i, p in enumerate(parts) if p.startswith("ANSWER ") and "CURRENTSTARTUP" in p]
wave_prefix = None
if not matches:
    matches = [i for i, p in enumerate(parts) if p.startswith("ANSWER ") and "Phase6 OPEN, sameCodex01a1d35d-6f16" in p]
    assert len(matches) == 1
    old_wave = parts[matches[0]]
    marker = " GenuineSTARTUP exact20/"
    assert old_wave.count(marker) == 1
    wave_prefix = old_wave.split(marker, 1)[0]
assert len(matches) == 1
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
pointer = (
    f"ANSWER {stamp} TO ROOT / CODEX-P5: CURRENTSTARTUP POINTER ONLY, "
    f"DraftPR193 https://github.com/prositesa/crypto/pull/193/sourcebranch{source_head}, "
    "codex/p6-current-status-startup; allcode NONMERGED/UNACCEPTED. Original20production+exactTimerconsumer/"
    "AccountOperationOwner companions, new5tests/oldcodec1/MF1, one Phase6goal. "
    "ImmutableCorebase9a928/static5775/60UNRUN preserved4a73 viaindex-only withno livefilesrewritten; currentCore "
    "denial/knownheld+wake/capability/obsoleteproof-lifetime sources+controls activelysealing, notcurrentbase9qualification. "
    "SafeBoxfinal12FROZEN06a/static3ca heldatitsinputs/source+100UNRUN preservede3dda; MF321e43 "
    "only5FILEsha/all321hashes/PIN-INVARIANT+7locks held, finalcomposedchecks needed afterCoredependencychanges. "
    "Rootfactoryrecovery80d1sourcewired/newrealrestartcontrolUNRUN; typeddenialclaimdb4a/companionheld545f "
    "explicitbeforeedits, no newRootgrant/request/positivefence/paid/livepermission. "
    "Canonicalanswers3a vsinherited21c/base4a qualifiedexactexistinginstructionadditions thenreconciledsamepath2e9; "
    "all5effectivepinsmatchc70, originalscope-refusal retained. ONEintegratednonauthorreview stableparts read/no newfinding, "
    "OPENpendingfinalCorefreeze/proofs/static/controls; RootGatehelper preparingoriginal3da/845 withno flags/waivers/"
    "protectedphysicalread. No current20runtimepass/native/default/cohort/phasecredit. "
    "PR192 sourcec990 originalFULL4A7755PASS/CLEAN488edef2 retainedseparateoldinputs; no replay/upgradeof42cRED. "
    "Source/docs ordinarypushed; sharedexistingmemoryfeedback_errors updatedINPLACE392e659a, no newproviderstore; "
    "latestoriginalsync54326LOCK_HELD/no break/fullcachemirrorUNCONFIRMED. "
    "NEXT finalCore10packet/combinedpre-gate/healthy-first+affected; portal8proposal4837afterfreeze/newclaim. "
    "VERSION/portalCore/pairedread/HTTPS/SSE/default/native/release/finaltrain/verifiedmerge/deploy/full6OPEN; "
    "P5existingownership/priorityqueue/native leases preserved."
)
parts[matches[0]] = (wave_prefix + "\n\n" + pointer) if wave_prefix is not None else pointer
t = "\n\n".join(parts)
lines = t.splitlines()
rows = [i for i, line in enumerate(lines) if line.startswith("| P6 genuine current-account STARTUP STATUS vertical |")]
assert len(rows) == 1
lines[rows[0]] = (
    "| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / Coretransport +SafeBoxcanary +Root / win-naji; "
    f"codex/p6-current-status-startup/[Draft#193](https://github.com/prositesa/crypto/pull/193) source{source_head[:12]} | "
    "POINTERONLY/NONMERGED: original20+exact2prodcompanions/new5+oldcodec1/MF1 scope. Corecurrenttypeddeny/held/wake/capability/"
    "boundproof source+controls sealing, historicalbase9a928/static5775/60UNRUN preserved4a73. SBoxfinal12 06a/static3ca/"
    "100UNRUN preservede3dda/MF321e43kindsPIN+7lockshold; finalcomposedgateOPEN. Recovery80d1/answers3aqualified2e9. "
    "ONEintegratedbatchOPEN/finalCorepacketpending/ALLnewruntimeUNRUN; c990Timer7755oldscopeGreenonly. "
    "No default/native/cohort/VERSION/portal/release/full6acceptance. NEXT combinedpre-gate/healthy/affected thenportal8proposal. |"
)
summaries = [i for i, line in enumerate(lines) if line.startswith(("- حُفظ تنفيذSTATUS عند الإقلاع", "- اجتاز فحص التوقيت الكامل٧٧٥٥ اختبارًا"))]
assert len(summaries) == 1
lines[summaries[0]] = (
    "- حُفظ مسارSTATUS عند الإقلاع في طلب مراجعة مسودة١٩٣، مع ضوابطCore والخزنة وقواعدRoot غير المشغّلة بعد. "
    "تُستكمل النسخة المشتركة والمراجعة قبل أول تشغيل؛ نجاح التوقيت٧٧٥٥ يخص نسخته السابقة. "
    "البوابة والراوتر والقبول الكامل للمرحلة٦ باقية، وتعليمات المستخدم والذاكرة المشتركة موثقة."
)
assert hf.read_bytes() == old
temp = hf.with_name(hf.name + ".p6-cas-tmp")
assert not temp.exists()
temp.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
assert hf.read_bytes() == old
os.replace(temp, hf)
assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=R).strip()
subprocess.run(["git", "add", "--", "docs/HANDOFF.md"], cwd=R, check=True)
assert subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=R).strip() == b"docs/HANDOFF.md"
subprocess.run(["git", "commit", "-m", "docs: point Phase6 coordination to current startup draft and remaining acceptance"], cwd=R, check=True)
subprocess.run(["git", "push", "origin", "main"], cwd=R, check=True)
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=R).decode().strip()
assert subprocess.check_output(["git", "ls-remote", "origin", "refs/heads/main"], cwd=R).decode().split()[0] == head
assert (W / "docs/HANDOFF.md").read_bytes() == source_hf
E.mkdir()
(E / "RESULT.json").write_text(json.dumps({"main": head, "source_branch": source_head,
    "main_HF_only": True, "all_other_owner_updates_preserved": True, "no_source_or_merge_action": True,
    "source_HF_unchanged": True}, indent=2) + "\n", encoding="utf-8", newline="\n")
(E / "INITIAL_MATCH_REFUSAL.json").write_text(json.dumps({
    "cause": "Main current startup pointer was a tail inside the combined Phase6 verification-wave paragraph, not a separate CURRENTSTARTUP entry",
    "effects": "Original Now matcher and subsequent Arabic-prefix matcher refused before HF/temp/stage/commit/cache creation",
    "correction": "Inspect actual paragraph; preserve all HTTP/Pair/DATA/Timer wave prefix and replace only superseded startup tail with one current dedicated pointer",
}, indent=2) + "\n", encoding="utf-8", newline="\n")
print(head)
