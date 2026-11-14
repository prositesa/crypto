"""Publish the bounded declaring-property repair claim before any source edit."""
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-version-durable-status"
V = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/version-runtime-next-v1"
E = V / "clock-origin-repair-claim-v1"
E.mkdir(parents=True, exist_ok=False)


def run(w, *args):
    return subprocess.run(args, cwd=w, check=True, capture_output=True, encoding="utf-8").stdout.strip()


assert run(W, "git", "rev-parse", "HEAD") == "f1d71057136921371c1c96a6f0c71e50f2f72b14"
assert not run(W, "git", "status", "--porcelain", "--untracked-files=no")
finding = V / "integrated-review-v1/FACTORY_NATIVE_SOURCE28_REVIEW.json"
assert hashlib.sha256(finding.read_bytes()).hexdigest() == "98d947e08f7b50f11ae222dd48779d0350b246a8a954fc4fdef97632679f1208"
cp = json.loads((V / "author-v1/checkpoint-004-source28-frozen/CHECKPOINT.json").read_text(encoding="utf-8"))
paths = ("src/trader/sys/service/brain.py", "src/trader/sys/service/brain_installation_history.py", "tests/unit/service/test_brain_installation_history.py")
pins = {path: hashlib.sha256((W / path).read_bytes()).hexdigest() for path in paths}
assert all(pin == cp["sources29"][path] for path, pin in pins.items())
now = datetime.now(UTC).isoformat()
claim = {
    "at": now, "owner": "RootCodex01a1d35d-6f16/win-naji +p6_transport_continuation author",
    "scope": "SAME source29/PR196, three-file source-origin correction only",
    "before_head": "f1d71057136921371c1c96a6f0c71e50f2f72b14", "source_before": "72f4985dd6407086e76069b5bfa096630cccd2ba",
    "before3": pins, "finding_sha256": "98d947e08f7b50f11ae222dd48779d0350b246a8a954fc4fdef97632679f1208",
    "finding_id": "VERSION_FACTORY_01_CLOCK_DECLARING_ORIGIN", "kind": "CONFIRMED_SOURCE_ONLY_NOT_RUNTIME_RED",
    "required_delta": "Retain the original declaring _InstallationOwner.clock property descriptor, original fget object and its CodeType; reject any replacement BEFORE first getter execution at actual native binding and BEFORE later native snapshot. History's merged guard must consume the same original origin without getter evaluation or late recapture.",
    "required_controls": "Genuine original factory/owner baseline and restoration; changed property descriptor and same-fget changed CodeType that would return the original Clock must make zero foreign getter calls and zero bind/snapshot/append effects. Also cover the post-bind native refresh/snapshot boundary. Append to existing new history test without changing existing150 control bodies/oracles.",
    "fixed": ["No new authority flag/callback or current getter/Clock re-adoption", "No original runtime.py/other26 path edits; report a measured amendment first if exact native consumption needs another file", "Original IDs/UID/Root16/CheckV2/identity20/argv/limits/reader8releaseSTOP fixed", "CP004150 tests/originalCore32fn60cases/legacy goldens/MF322 metadata and pin scope held", "Original3da68GREEN on72f remains source-qualified old evidence, not fixed-source proof"],
    "release": "PENDING pushed task+main claim and original sync invocation, then explicit Root author release",
    "next": "source3/static/proof/freeze/HFcommit/push, Gate independent exact Clock delta review plus Root source qualification, fresh original defaultPG and first genuine Linux healthy/new/affected only",
    "gates_runtime_native_or_main_by_author": False,
}
out = E / "CLAIM.json"
out.write_text(json.dumps(claim, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
sha = hashlib.sha256(out.read_bytes()).hexdigest()
value = f"ANSWER {now} TO ROOT / CODEX-P5: VERSIONDURABLE29 CLOCK_ORIGIN_REPAIR CLAIM; SAME196/RootCodex01a1d35d-6f16/win-naji +transport author, no newlane. Frozen28source72f498/T75b1/all2546/CP00416e4/static28PASS89ab/originalPG68GREEN6899 retained onORIGINALsource; new150ALLUNRUN/native8STOP. RootHistoryconsumer subset730f660 CLOSED0_SOURCE_ONLY and independent record/native subsetcdefd9cf CLOSED0_SOURCE_ONLY; Gate factory/native review98d947e0 OPEN1 HIGH sourcefinding VERSION_FACTORY_01_CLOCK_DECLARING_ORIGIN, NOT runtimeRED. Original clock property/fget/code unsealed: firstgetter inruntime730 beforeNativeHistory and laternative snapshotbrain213; classidentity/equal returnedClock cannot prevent foreign getter execution. BEFOREeditbounded3 claimSHA{sha} atV/clock-origin-repair-claim-v1/CLAIM.json exactbrain/history/newhistorytest beforepins held. Retain declaring descriptor/fget/code BEFOREfirstactualgetter/bind and BEFORElaternativeprobe; History sameoriginal guard/no getter evaluation/latecurrentcapture/authorityflag. Appendgenuine prebind/postbind descriptor+samefgetCode donor controls zeroForeignCall/noeffects+restore; all existing150/originalCore32fn60/legacy/MF322/nativeABI fixed. Other26/sourceRuntime specificallyHOLD unless measuredRoot amendment BEFOREedit. SourceNOTSTARTED pendingpushedclaims/originalsyncinvoked/Rootrelease; authorowns onlytask3/GitHF afterrelease, Rootmain/review. NEXT sourcefreeze/static/proof then exactindependentClockdelta/newcurrentPG/firstgenuineLinux only, no oldGREENreplay/readerrollout/phaseclaim. HTTP195actual2repair3 source72c0/2542/CP379a/staticd1a/RootsourceC0b9c nowownedSBoxfororiginalPG thenfailed/new/affected8 only; old12608P2F remainsRED/BSTOP. Disable197healthy1PASSfae on666/remaining139HOLD sharedfixintegration/newidentity; healthz2e46readonly/no sourceclaim. Native/default/cohort/earlyconsumers/requiredgates/finaltrainphaseIR/verifiedmerge/release/deploy/HFmemory/full6 OPEN; realaccountsBLOCKEDP7P8/P5appIMAGE.3held/no paidLIVErouteract."
row = "| P6 productive VERSION observation and durable admission | RootCodex01a1d35d-6f16 / transport CLOCKorigin repair3 +ownTaskGitHF / win-naji; [Draft196](https://github.com/prositesa/crypto/pull/196) | Oldsource72f498/2546/CP004/static28PASS89ab/defaultPG68GREEN6899 retained. IndependentHistory730f/record-nativecdef sourceC0; factory98d947 OPEN1 HIGH originalclock property/fget/code beforefirstconsumption. Beforeeditclaim3 brain/history/newhistorytest; authorreleasepending. New150UNRUN/native8releaseSTOP/gates/merge/full6 OPEN. |"
records = []
for w, branch in ((W, "codex/p6-version-durable-status"), (R, "main")):
    assert run(w, "git", "diff", "--cached", "--name-only") == ""
    head = run(w, "git", "rev-parse", "HEAD")
    hf = w / "docs/HANDOFF.md"
    before = hf.read_bytes()
    lines = before.decode("utf-8").splitlines(keepends=True)
    nl = "\r\n" if b"\r\n" in before else "\n"
    def replace(predicate, text):
        found = [i for i, line in enumerate(lines) if predicate(line)]
        assert len(found) == 1, found
        lines[found[0]] = text + nl
    replace(lambda s: s.startswith("ANSWER ") and "VERSIONDURABLE29 " in s, value)
    replace(lambda s: s.startswith("| P6 productive VERSION observation and durable admission |"), row)
    replace(lambda s: s.startswith("- نجحت الرجلA لربط البوابة") or s.startswith("- انتهى فحصHTTP الأوسع"),
        "- أصلح مصدرHTTP إخفاقي المراجعة المعمارية واجتاز الفحص الثابت؛ يليه الفحص الأصلي ثم٨ حالات فاشلة وجديدة ومتأثرة، وتبقى النتيجة الشاملة القديمة فاشلة. نجحت أول حالة تعطيل فعلية، وبقية حالاته تنتظر دمج المدخل المصحح. نجح فحصVERSION الأصلي في٦٨ مسارًا؛ مراجعة مصدره طلبت توثيق أصل دالة الساعة قبل استخدامها، وأُسند إصلاح محدود وضوابطه. الحالات١٥٠ غير منفذة، والمرحلة٦ مفتوحة.")
    if w == R:
        for i, line in enumerate(lines):
            if line.startswith("ANSWER ") and "PHASE6 FULL CLOSURE CURRENT OPEN;" in line:
                lines[i] = line.replace("150newUNRUN/currentindependentreviewOPEN/no native8 releasecredit", "150newUNRUN/History-record sourceC0/factoryOPEN1clockOrigin repair3claimed/no native8 releasecredit")
    after = "".join(lines).encode("utf-8")
    assert run(w, "git", "rev-parse", "HEAD") == head and hf.read_bytes() == before
    hf.write_bytes(after)
    run(w, "git", "diff", "--check", "--", "docs/HANDOFF.md")
    run(w, "git", "add", "--", "docs/HANDOFF.md")
    assert run(w, "git", "diff", "--cached", "--name-only") == "docs/HANDOFF.md"
    run(w, "git", "commit", "-m", "docs: claim confirmed VERSION declaring-clock origin repair")
    run(w, "git", "push", "origin", branch)
    records.append({"branch": branch, "head": run(w, "git", "rev-parse", "HEAD")})
(E / "PUSHED_CLAIMS.json").write_text(json.dumps({"claim_sha256": sha, "records": records}, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"claim_sha256": sha, "records": records}))
