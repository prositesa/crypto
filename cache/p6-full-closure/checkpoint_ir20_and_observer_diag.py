from pathlib import Path
import hashlib
import json
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
repo = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9")
cache = Path("C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure")
base = cache / "account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5"
ready = base / "root-native-wrapper-v1/observer-diagnostic-v1/READY.json"
assert hashlib.sha256(ready.read_bytes()).hexdigest() == "417a959d8ab810a7e17a88decc7e55df7f6e79931e14ae4902a897261817e94b"
data = json.loads(ready.read_text(encoding="utf-8"))
assert all(hashlib.sha256((ready.parent / name).read_bytes()).hexdigest() == pin for name, pin in data["artifact_pins"].items())
claim = base / "CLAIM-failed-observer-diagnostic-one.json"
assert not claim.exists()
claim.write_text(json.dumps({
    "format": "p6.clock.failed-observer-diagnostic-one-claim.v1",
    "owner": "ROOT01a187fc / win-naji",
    "ready_sha256": hashlib.sha256(ready.read_bytes()).hexdigest(),
    "prepared_sha256": data["prepared_sha256"],
    "execute_argv": data["execute_argv"],
    "source": data["source"],
    "scope": "Exactly the failed observer once, no group or passed-control replay. All original source/resource/cleanup/FD/process/mount/deadline predicates retained. Real suppressed context and errno sanitized; no error messages, args, locals or proc text. Always qualified=false/exit1, even if primitive returns.",
    "original_failure_preserved": data["original"],
    "ROOT_static_pin_review": "all READY artifact hashes and exact embedded/container driver bytes checked; sanitizer bounded and no messages/locals; peer independent static review pending, no merge acceptance",
    "source_changes": False,
    "phase_ready": False,
}, indent=2) + "\n", encoding="utf-8", newline="\n")
claim_sha = hashlib.sha256(claim.read_bytes()).hexdigest()
path = repo / "docs/HANDOFF.md"
before = path.read_bytes()
lines = before.decode("utf-8").splitlines()
current = (
    "- **P6 integrated startup CURRENT CLAIM (ROOT01a187fc / win-naji; 2026-10-31):** "
    "Whole Phase6 OPEN, then7 then8. PR48 and PR70 DRAFT/unready; no main-code acceptance, merge, release, deployment or whole-phase acceptance. "
    "Current PR48 source907c9c91e plus docs claimd6bf8be70: IR19 bounded source+x86 CLOSED bc8bc3db after actual9PASS0cadeb00/log358cb4f5/sourcef613/2024/ZIPe99f; Helper884f7266/test6dbc0da7 exact65-byte metadata framing preserves valid4-byteUID1101 and all other guards. Original69 mixed60PASS9FAIL f717/loged055 remains RED. "
    "New actual genuine-pending-helper causal1 on907/2024/ZIP87d1 FAILED2a50e676/log38d5f752 with all source/ZIP/image held: real _start_helper birth, ARMED/openFD4, native pidfd+PPID/PGID/SID; _helper_allows removes healthy pending barrier before readiness. IR20 MAJOR CONFIRMED. Claim43c04546 published before edit; Coreworker owns ONLY supervisor._helper_allows; ROOT alone Image.KERNEL_SHA exact companion. Tests8eaf and other production frozen. NEXT source/static/independent narrow review, coherent freeze, failedcausal1 first. Healthy unbound pending must hold consumers without invalidation; missing/wrong/dead/uncertain owners and marker/deadline faults still invalidate; no admission before real marker+EOF+native bind. "
    "Old barrier6 fixture-only diagnosis WITHDRAWN/provisional until IR20 corrected. Fixtureplanv3 d9ec34cf is readonly/no edit lease yet: direct20 (14barrier functions/18cases+Home1+composition1), transitive cold23/image1/newcausal1 explicitly affected when producer changes. No fake bound/PID/stat/UID, manual second waiter, assert deletion or blanket reuse of raw60. "
    "Original native Root primitive firstobserver FAILED ClockProbeHeldError 7cb9cbe5/log4a2a3b93 on frozen700533e4b/2024/ZIPe5b130ad; source/resource/V5 own64hexID removal/FD/process/mount/stage cleanup held, no Root positive proof, group UNRUN. "
    f"Failed-observer-only diagnostic claim{claim_sha[:8]} now published BEFORE once execution: READY417a959d/PREP3d2f5685, runner6c976f8b/inner954de60d, unchanged frozen7005/defaultRootcaps/V5/5s operation guard/all cleanup predicates. Only bounded real cause/context/errno/checksite diagnostics; no production/test changes, no messages/locals. Always qualifiedfalse/exit1, group and passed controls not replayed. "
    "DirectProbe/manual-group primitives do not prove full daemon relay, Supervisor central reaper, Root death/P0 or target isolation. Preexisting worker setpgid-before-PDEATHSIG birth gap remains a static candidate, not a confirmed IR. "
    "R12 Coreintent PR70 current6135a94d3/source2e29/2023/ZIP6ce8: Context362f/Runtime1e6/testfa026. Exact9-field intent from protected14-field document/currentnativeVERIFYING/journal/SID+nonce, independent retirement/recovery; no wire/factory/consumer/DONE_OK/canary or mkdir. Initial44 RED43P1F8aa3/loge1f; correct CURRENT semantics retained per3b19a572, failed test replaced3 controls retaining6 assertions. Actualrepair3PASS081d30a9/logeea138b2; prior43 reused by actualcallpath+AST, not fresh46. ROOT50ea9135+peerd861a4cb bounded reviews. Core transport remains cache-only preflight; general-admission/current-status and physicalwork/EOF-cleanup ownership must be explicit before operational merge. "
    "Whole6 inventory0c313c0d credits default attestd factory, Core livewatcher and IMAGE coldowner/HOME. Remaining: actual STATUS/account.check/signout, Core canary, minimal authenticated portal and official account metadata, Phase5 authority producers, signed CLI/current wheels/offline image, actual Root/Core1001/1120/cross-container/P0, authoritative gates/mutations/integrated batch review, verified merges/release/deploy/router acceptance. SIZE final split/disposition remains OPEN on both candidates c2d91773/8b899760; renamed test classification recorded, no waived flags; actual classifier is futureSI12/unavailable, not PASS. "
    "IR17 bounded source+x86+actualARM10 CLOSED8b025a0b; IR18 bounded source+x86+actualARM14 CLOSED7b1ee61e; original failures and evidence retained. Old Root12 strict hostPYC/sourceidentity UNQUAL198dcbc8 and Root2 missing hostmetadata UNQUAL remain so, without replay. "
    "Fresh Phase5 proof99d820fd: actual PR66 OPEN/DRAFT0b78 explicitly leaves charter.py; clean SI7 trees/file absent; Claude latest handover SI9 not yet built. Existing ceilings/consent/permissions/key custody credited; actual approved charter/Receiver/confirmed export+DB sequence still OPEN. Claude85437152 owns5/linux_gate.py, no takeover. User replaced TEST trader-test image0.1.3/root@.3 only/root2+layers2; PR69 official Root broker qualification/merge pending. Prior ARM evidence is ordinary-UID proof, never Root; no hand Root/RouterOS commands or product-container tests. "
    "Canonical cache and existing shared memory only. Ordinary Git source/docs published, cache mirror still INCOMPLETE: manual sync15709 and predecessors LOCK_BUSY on live watcher85788, no lockbreak/deletion override; earlier41467 success retained. Long-path recovery inventory incomplete; localcore.longpaths=true is not mirror proof. No LIVE/paid calls/quota/secrets/new schedules/Kimi messages. NEXT IR20 repair+failedcausal1, observer-only diagnosis, then genuine fixture-producer qualification and actual R12 consumer, with checkpoint/pointer/memory/sync."
)
values = {
    "- **P6 integrated startup CURRENT CLAIM": current,
    "- 2026-10-30 (ROOT الحالي": "- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): السادسة كاملة مفتوحة. إصلاح تمييز UID1101 اجتاز الحالات التسع، ووحدة إذن STATUS اجتازت حالات التصحيح الثلاث مع حفظ نتائجها السابقة. الشاهد الحقيقي أكد خلل إيقاف الخدمة أثناء انتظار الجاهزية؛ إصلاحه محدد الآن قبل إعادة فحصه. تشخيص شاهد Root المخفق محصور في السبب الفعلي ويحفظ شروط العزل والتنظيف. ربط مخزن الميثاق وSI9 من الخامسة ما زال متبقيًا بتحقق GitHub وتسليم كلاودي، مع احتساب ما أنجزه. الربط التشغيلي والبوابات والمراجعة والدمج والإصدار والنشر والقبول الكامل باقية؛ ثم السابعة ثم الثامنة.",
    "| P6 CLOCK ephemeral observer lifetime |": f"| P6 CLOCK ephemeral observer lifetime | ROOT01a187fc / Coreworker / win-naji; PR48 DRAFT | IR19 bounded source+x86 CLOSED bc8/9PASS0cade. Genuine pending causal1 RED2a50/log38d5/source907/2024/ZIP87d1 confirms IR20 MAJOR; claim43c04546 before _helper_allows-only repair, ROOT Image hash companion; tests8eaf/otherprod frozen. Failedobserver diagnostic claim{claim_sha[:8]} READY417/PREP3d2 source7005/count1 only now ready for once execution; always nonacceptance. OriginalRoot7cb9 resource/cleanup held, no proof/groupUNRUN. Fixtureplan d9ec direct20 + transitive23+1+causal1, no lease yet. WholeRoot/target/P0/SIZE/gates/merge/release/whole6 OPEN. |",
}
for prefix, value in values.items():
    indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(indexes) == 1, prefix
    lines[indexes[0]] = value
assert path.read_bytes() == before
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): consolidate current failures and claim observer-only diagnosis"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
print(json.dumps({"claim_sha256": claim_sha, "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()}))
