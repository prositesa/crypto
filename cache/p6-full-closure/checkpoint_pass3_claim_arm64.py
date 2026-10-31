from pathlib import Path
import hashlib
import json
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
validation = Path("C:/Users/NSDAA/.codex/worktrees/p6-native-validation/CRYPTO")
base = root / ".cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
p = root / ".cache/p6-clock7/P6-CLOCK-FAILED3-4963-result.json"
assert sha(p) == "0084b340cc1f0f419fcbf5094f04a51a485297ab46cf5a70a0bbfbde8b03ca1c"
d = json.loads(p.read_text(encoding="utf-8"))
assert d["qualified"] and d["summary"]["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": 3}
peer = base / "failed3-local-repair/independent-source-native3-and61-bridge-4963.json"
assert sha(peer) == "cc4f213725af75a2cdd68fbaa7eab000e27ddc01e6c6a912cf5b041e69a070ed"
assert not subprocess.check_output(["git", "status", "--porcelain"], cwd=validation, text=True).strip()
claim = base / "CLAIM-native-ARM64-focused-current4963.json"
assert not claim.exists()
fixture = base / "fixture3-genuine-repair"
selectors = [line for name in ("direct20.txt", "cold23.txt", "image1.txt", "causal1.txt") for line in (fixture / name).read_text(encoding="utf-8").splitlines() if line]
selectors += ["tests/unit/deploy/test_brain_clock_proc_identity.py::" + name for name in (
    "test_proc_root_process_counter_does_not_replace_structural_identity",
    "test_proc_root_device_inode_mode_and_credentials_still_fence_identity",
    "test_original_peer_and_namespace_link_counts_still_fence_identity",
    "test_original_peer_and_namespace_other_identity_fields_stay_fenced",
)]
selectors += ["tests/unit/deploy/test_image_context.py::test_account_modules_enter_exact_closed25_context_with_original_pins_and_wheels"]
assert len(selectors) == len(set(selectors)) == 41
data = {
    "format": "p6.clock.native-ARM64-focused-claim.v1",
    "owner": "ROOT01a187fc/win-naji",
    "source": "49630cffdf11b425f93109d9d2bb5ccef83ba178",
    "archive_sha256": "2105b3c4fd937663fe814eaf83056eb78834cda1cc581d369bb49f91bcc90621",
    "tracked_count": 2028,
    "validation": str(validation),
    "validation_preimage_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=validation, text=True).strip(),
    "basis": "Clean detached validation checkout only; no implementation, cache/memory restore or worktree creation. Move to exact committed4963, preflight literal selectors/reserved names before official runner.",
    "runner": "scripts/linux_gate.py router-pytest --leg B --label P6-CLOCK-ARM64-4963 -- selectors; exacteba8 official root-login/broker runner from reviewed PR69, drops tests to1000. SSH uses Windowsagent, never keyfile/password read/copy or handRoot/RouterOS actions. Only trader-test172.31.0.3, never product.2.",
    "selectors": selectors, "expected_cases": 64,
    "scope": "FIRST actual ARM64 run of changed component64 on current code; x8661+repaired3 and Root1 retained, no repeat of old qualified ARM14/10 or Root2/12. OrdinaryUID focus, not Root-native observer/daemon/group/P0/phase acceptance. If official lock BUSY preserve result and don't take another owner's window; no unbounded retry. All runner/source/instrumentation/cleanup facts judged strictly.",
    "source_freeze": "All code frozen; no deploy/LIVE/paid calls/quota/secrets/schedules. Root positive30f remains an x86 source2e6 proof, not targetRoot.",
    "phase_or_merge_ready": False,
}
claim.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
claim_sha = sha(claim)
path = repo / "docs/HANDOFF.md"
before = path.read_bytes()
lines = before.decode("utf-8").splitlines()
current = (
    "- **P6 integrated startup CURRENT CLAIM (ROOT01a187fc / win-naji; 2026-10-31):** Whole6 OPEN, then7 then8; PR48 and PR70 DRAFT/unready, no main Phase6 code acceptance/merge/release/deployment. Current qualified focused code49630cffd/2028/ZIP2105b3c4. "
    "CLOCK unit packet: original2e6/ZIPcedb actual64 RED31d456a5/log7cc27ee5=61PASS3FAIL/0other preserved; repaired3 on4963 actual3PASS0084b340/log7c788990/allsource+ZIP+imageheld. Same integrated reviewcc4f2137 verifies exact3-function/newimagehelper-only diff and concrete per-test Clock/Owner/cleanup/import callpaths, so prior61 retained, not a fresh64 run. All old assertions/signatures/decorators/shared fixtures/payload oracles held. IR20 genuinepending-helper source+causal+affected-input bounded correction CLOSED under cc4f; Kernel ed09/Image29dc. "
    "IR21 proc-root volatile nlink correction bounded source+x86 native direct observer CLOSED40e86d65: Probe259b6ddf, RootPolicyae972b63/contextdd5 exact pins, DATA18/context1 within prior61. Actual UNTRACED Root1 on exact2e6/2028/ZIPcedb PASS30f3961d/log14e73eb9: Root0/defaultcaps, nativepeer1120, observerraw0+reap-beforestamp/peerstillalive, full source/ZIP/instrumentation/image/V5 ownID inspect+rm+absence/FD/process/mount/stage cleanup held. Subsequent3 test functions are outside its runtime imports/12criticalpins, no Root replay or source metadata rewrite. OriginalRoot7cb9/7c842/b89 and oldRoot12PYC/Root2metadata UNQUAL preserved. No targetRoot/daemon/group/centralreaper/P0/wholephase acceptance from primitive. "
    f"FIRST native ARM64 component64 claim{claim_sha[:8]} now published before run: clean detached validation4953→exact4963, only officialeba8 router-pytest B on trader-test.3/root broker→UID1000,41selectors/64cases. No new checkout or cache/memory restore; no tests/product.2, no handRoot/RouterOS/keycopy. Preserve lockBUSY/no replay of priorARM14/10 or passedRootcontrols. Target scope is ordinaryUID64 only, actualRoot/UID1001/1120/cross-container/P0 still need their native acceptance. "
    "CLOCK next after target scope: first actual unrun helper-group primitive, real helper-daemon relay with central Supervisor reaper and target/P0. Preexisting worker setpgid-before-PDEATHSIG birth gap remains static candidate, not assigned a newIR or accepted. No fake process/identity/group/ready flags. "
    "R12 PR70 source2e29/current6135a94d3 has protected native intent9 (Context362f/Runtime1e6/testfa026), bounded repair3PASS081d+prior43 with reviewed input bridge. Operational STATUS/account.check/signout wire/factory/Runner-SBox RootEOF cleanup/canary still unfinished. Cache-only transport/closure0c4bf646 explicitly requires current native-session receipt in _prepare/forecast_routes, no legacy _reports fallback; physicalwork/debt cannot clear from CoreEOF/freshHELLO or revive cancelled sessions. "
    "Whole6 remaining inventory0c313c0d: actual account status/signout/canary, minimal authenticated portal and official account metadata, approved charter/Receiver+SI9confirmed export/DBseq integration, signed currentCLI/wheels/offline image, actual Root/Core1001/1120/cross-container/P0, fullauthoritative gates/mutations/integratedbatchreview, final SIZE split/disposition and verified merges/release/deploy/router acceptance. c2d91773/8b899760 SIZE/classification debt remains; futureSI12 classifier not a PASS, no waiver. "
    "Fresh Phase5 verification still actualPR66 OPEN/DRAFT0b78 explicitly leavescharter.py; latest canonical Claudehandover lists SI9 NOT BUILT after stack. Credit existing ceilings/consent/permissions/keycustody; actual approved baseline/confirmed producer integration remains open. Claude85437152 owns5/Gate; PR69 MERGED7e3a8ca7 officialRoot test runner imported7ecac, no takeover or manual gateway edits. "
    "Canonical coordinator/cache/existing Claude memory only; current-only HANDOFF, closed component detail stays in Git/cache. Ordinary code/docs Git published, background sync watcher85788/manual80617/77704 LOCK_BUSY, no lockbreak/deletion override; longcache inventory/mirror INCOMPLETE. No Kimi messages, schedules, LIVE/paid calls/quota/secrets. NEXT consume FIRST ARM64 scope once, preserve result/source/runner/cleanup identity, update pointer/shared memory/sync; then remaining actual CLOCK and R12 integration without relabelling component passes as whole6."
)
values = {
    "- **P6 integrated startup CURRENT CLAIM": current,
    "- 2026-10-30 (ROOT الحالي": "- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): السادسة مفتوحة. نجحت الحالات الثلاث المصلحة، مع حفظ61 السابقة بإثبات عزل المدخلات؛ لا ادعاء بتشغيل64 جديد. خللا انتظار الخدمة وهوية /proc مغلقان ضمن نطاق المصدر وشواهد x86، وشاهد Root الحقيقي ناجح. التالي أول فحص ARM64 للحالات المتأثرة عبر أداة الراوتر الرسمية؛ قبول Root على الراوتر والتكامل الكامل والبوابات والنشر باقية. ربط الميثاق المعتمد وSI9 من الخامسة ما زال متبقيًا بتحقق جديد من #66 وتسليم كلاودي.",
    "| P6 CLOCK ephemeral observer lifetime |": f"| P6 CLOCK ephemeral observer lifetime | ROOT01a187fc / win-naji; PR48 DRAFT | Current4963/2028/ZIP2105 actualrepaired3 PASS0084/log7c78 +prior61 validbridgecc4f, original64RED31d kept/notfresh64. IR20 bounded source/causal/affected-input CLOSEDcc4f; IR21 bounded source+x86 Root CLOSED40e86 (Root30f/log14e7 on2e6). FIRST native ARM64 41selectors/64cases claim{claim_sha[:8]} clean validation→4963/officialeba8/test.3 UID1000 only, no Root/targetphase claim. NEXT strict targetresult then firstgroup/daemon/centralreaper/P0; SIZE/gates/merge/release/whole6 OPEN. |",
}
for prefix, value in values.items():
    indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(indexes) == 1, prefix
    lines[indexes[0]] = value
at = next(i for i, line in enumerate(lines) if line.startswith("| Phase 6 full closure ("))
lines[at] = "| Phase 6 full closure (then 7, then 8) | ROOT Codex01a187fc / win-naji | OPEN; PR48/70 DRAFT. CLOCK bounded source/x86 cases and Rootobserver pass qualified; nativeARM64 affected scope next. Actual daemon/group/targetRoot/P0, operational STATUS/canary/portal, Phase5 authority, gates/SIZE/review/release/deploy remain open. Exact evidence and next step in Now. |"
assert path.read_bytes() == before
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): qualify three repaired cases and claim first current ARM64 run"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
print(json.dumps({"claim_sha256": claim_sha, "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()}))
