from pathlib import Path
import hashlib
import json
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
p = base / "root-native-wrapper-v1/identity-field-diagnostic-v1/bound/P6-CLOCK-OBSERVER-DIAG-FIELDS-7005/result.json"
assert sha(p) == "b89ce68ca69e974ebb7b8ebe6cd28ca2b1ff0474b7e71869c3ca1febcb78d518"
d = json.loads(p.read_text(encoding="utf-8"))
assert d["diagnostic_capture_complete"] and d["resources_held"] and d["driver_cleanup_held"] and not d["qualified"]
rows = d["identity_field_diagnostics"]
assert len(rows) == 1 and rows[0]["stage"] == "PRE" and rows[0]["start_ticks_equal"]
assert rows[0]["identity_equal_mask"] == [[True, True, True, True, True, False], [True] * 6, [True] * 6]
pins = {
    "deploy/router/brain_clock_probe.py": "f0669d8c86c6f592abcb79555cdbe2b472345ead3a0c5084c40cc110633fe2d0",
    "deploy/router/brain_root_policy.py": "e5fa37a6c87022313fcae584a6b6079f3b66f739c45cf878761132558374bacd",
    "tests/unit/deploy/test_image_context.py": "5896f3f1e97b60bfcfff0c30f83d9b04111a9b90be3f8c43aa9bb1e07f2387f0",
}
assert all(sha(repo / name) == pin for name, pin in pins.items())
assert not (repo / "tests/unit/deploy/test_brain_clock_proc_identity.py").exists()
claim = base / "CLAIM-IR21-proc-root-structural-identity-repair.json"
assert not claim.exists()
claim.write_text(json.dumps({
    "format": "p6.IR21-proc-root-structural-identity-claim.v1",
    "owner": "ROOT01a187fc/win-naji",
    "state": "RESERVED_NOT_RELEASED_UNTIL_FIXTURE3_STATIC_ADOPTION_COMMIT",
    "finding": "IR21 MAJOR: genuine Root observer PRE was rejected only because proc-root st_nlink differs from parent pre-fork base; original peer/ns identities and ticks all match. Actual source trace at unchanged764 shows no field except root nlink differs. Linux proc-root nlink is a mutable process-count-related kernel statistic; never identify a peer by it. Instrumentation diagnoses rejection, not positive Root/equality/phase acceptance or attribution of every count change specifically to this fork.",
    "diagnostic_result_sha256": sha(p), "diagnostic_raw_sha256": d["log_sha256"],
    "original_failures": ["7cb9cbe5", "7c842402"],
    "write_preimages": pins,
    "new_test": "tests/unit/deploy/test_brain_clock_proc_identity.py",
    "exact_scope": "Probe: one pure structural projection helper and only _base_peer calls into it for held-FD/path tuples. For proc-root retain dev/ino/mode/uid/gid and all real procfs/mount/FD/path checks; omit only volatile root nlink from long-lived identity. Preserve full six-field peer/ns identity including nlink, start_ticks, pidfd liveness, credentials, source hash, domain/pre/post and real reap-before-stamp checks. Do NOT change coordinator._clock_identity globally or insert fake counter/sentinel. RootPolicy only exact new _PRODUCTION_PROBE_SHA literal, context test only exact Probe hash literal. New DATA invariants explicitly test that other identity fields and peer/ns link counts stay fenced, no native UID/stamp claim.",
    "native": "ROOT after coherent committed freeze: new pure invariant cases + changed context pin and claimed fixture direct20/transitive23+1+causal1. New exact source positive Root wrapper for failed observer only, no traced/instrumented acceptance, existing native control AST unchanged; actual group remains unrun. Retain all failures and default V5 resource/source/stage/cleanup/deadline guards. No target or P0/daemon/central-reaper claim from primitive.",
    "production_freeze_coordination": "No ROOT edit until Coreauthor fixture3 READY has been reviewed/adopted/committed, then amend existing freeze explicitly. Current fixture3 author owns only his3 test files, never these4.",
    "classification": "Existing private IMAGE CLOCK identity correctness, no public13/CLOCK3/CallRun6/R7/MATRIX/UID/cap/ceiling/authority expansion. Exact private identity shape changes from root6 to root5; record manual classifier and existing SIZE/SI925/fullgates/integrated review debt, no waiver.",
    "phase_or_merge_ready": False,
}, indent=2) + "\n", encoding="utf-8", newline="\n")
claim_sha = sha(claim)
current = (
    "- **P6 integrated startup CURRENT CLAIM (ROOT01a187fc / win-naji; 2026-10-31):** Whole6 OPEN, then7 then8; PR48/70 DRAFT, no Phase6 main acceptance/release/deployment. "
    "PR69 verified MERGED7e3a8ca7 and imported via ordinary main merge7ecac; Gate incoming exact, broker whole AST incoming except preserved prior1012/1120 fixture UID-set union. Changed-input5 PASSd2e78adc/log618084ce on3bc14/2027/ZIPc903 (broker4cases+context1), source/ZIP/image held. "
    "IR20 Kernel ed09/Image29dc sourcef1fd causal1 PASS4c6b44f2/log0cb8 on2024/ZIP0a1125; same pending helper stays live/held then native marker+EOF/bind admits. Reviews e5f7+f430; original907 causalRED2a50 and original69mixedREDf717 preserved. Affected helper fixture qualification/target remain OPEN. "
    "Active fixture3 claimb22ffa31: Coreauthor owns ONLY Home/composition/barrier test producers under exactplan d9ec, all production still frozen until static adoption. Genuine _start_helper, central sole-reaper retirement, nonoverlapping native generations/stale-object replay; no fake PID/stat/group/UID/ready or assertion weakening. Direct20 and transitive cold23+image1+causal1 next on coherent source; no unrelated33/oldRoot replay. "
    "IR21 MAJOR actual field diagnosis b89ce68c/log288a5850 on original7005: authenticated canonical PRE snapshot differs ONLY proc_root.nlink; other17 identity fields and start_ticks match. Source/resources/FD/process/mount/stage cleanup held, qualifiedfalse/no Rootstamp/groupUNRUN. Earlier7cb9 and7c842 failures retained. Mutable process-count-linked proc-root nlink cannot be a long-lived identity; this identifies the failing field, not every count change's origin or positive clock-domain acceptance. "
    f"Root repair claim{claim_sha[:8]} RESERVED, NOT RELEASED until fixture3 static adoption commit: Probe structural root5-field projection only, retain all full peer/ns identities and other guards; RootPolicy exact Probe pin/context Probe pin companions +new DATA invariants. Coordinator global identity unchanged, no fake count, no expanded UID/cap/authority or public protocol. Then coherent freeze/changed-input tests and untraced actual positive Root observer. Full daemon/central reaper/Root death/P0 remain open. "
    "R12 PR70 current6135a94d3/source2e29 Context362f/Runtime1e6/testfa026 has protected native intent9, bounded repaired3PASS081d+prior43 retained by callpath/AST. Actual STATUS consumer/factory/DONE_OK/canary not built. Cache-only transport/closure preflight0c4bf646 explicitly names current native receipt admission for _prepare/forecast_routes and real physicalwork/quiescence/RootEOF producer debt; no legacy report fallback or cancelled-session resurrection. CoreEOF never proves downstreamcleanup. "
    "Phase5 proof99d820fd/currentPR66 OPEN DRAFT0b78 still leaves charter.py; actual approved charter/Receiver+confirmed SI9export/DBseq remain open per Claude handover. Existing ceilings/consent/permissions/key custody credited. Claude85437152 owns5/Gate. Official test runner root@.3 only/TESTimage0.1.3 is on main; no handRoot/RouterOS/product.2 tests. "
    "Whole6 remaining inventory0c313c0d: STATUS/account.check/signout/canary, minimal authenticated portal+official account metadata, Phase5 authority integration, signed CLI/current wheels/offline image, actual Root/Core1001/1120/cross-container/P0, authoritative gates/mutations/batch review, verified merges/release/deploy/router acceptance. SIZE final split/disposition c2d91773/8b899760 and classification debt remain open, no SI12 classifier PASS/waiver. Old Root12 sourcePYC/Root2 metadata UNQUAL remain preserved. "
    "Latest normative Brain854c/SIfef05/RULESebf512/readme80aa: current-only HANDOFF and lean agent use, only substantial code author plus one integrated reviewer; no new mapping runs. Canonical cache and existing shared memory only; ordinary Git published, sync80617/77704 LOCK_BUSY on live85788/no lockbreak or deletion override, cache mirror/inventory INCOMPLETE. No Kimi messaging/schedules/LIVE/paid calls/quota/secrets. NEXT fixture3 static adoption, release IR21 precise source fix, coherent focused qualification and untraced Root witness; complete operational R12 and final release prerequisites."
)
path = repo / "docs/HANDOFF.md"
before = path.read_bytes()
lines = before.decode("utf-8").splitlines()
values = {
    "- **P6 integrated startup CURRENT CLAIM": current,
    "- 2026-10-30 (ROOT الحالي": "- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): السادسة مفتوحة. نجح إصلاح انتظار الخدمة وشواهد توافق أداة الراوتر الخمسة. تعديلات مدخلات الاختبارات الثلاثة تنتظر اعتماد المصدر ثم فحصها. حُدد فشل الساعة: عدّاد روابط /proc وحده تغيّر، وبقية الهوية ووقت البداية تطابقت. إصلاحه الدقيق محجوز بعد حفظ تعديلات الاختبارات؛ لم ينجح شاهد Root بعد. مخزن الميثاق وSI9 من الخامسة متبقيان، والربط التشغيلي والبوابات والإصدار والنشر والقبول الكامل باقية.",
    "| P6 CLOCK ephemeral observer lifetime |": f"| P6 CLOCK ephemeral observer lifetime | ROOT01a187fc / Coreauthor / win-naji; PR48 DRAFT | IR20 genuine causal1 PASS4c6b44f2, affected fixture3 claimb22f static adoption pending/direct20+transitive23+1+causal1. Main/PR69 integrated7ecac, changed broker/context5 PASSd2e78adc. IR21 PRE diagnosticb89ce68c/log288a5850: only root nlink differs, other identities/ticks match, resources/cleanup held, qualifiedfalse/groupUNRUN. Root repair4 claim{claim_sha[:8]} RESERVED before source edit, waits fixture3 adoption; root structural5 fields/fullpeer6 retained, exact pins only. No Rootstamp/target/P0/gates/release/whole6 acceptance. |",
}
for prefix, value in values.items():
    indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(indexes) == 1, prefix
    lines[indexes[0]] = value
assert path.read_bytes() == before
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): identify volatile proc-root link counter and reserve precise repair"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
print(json.dumps({"claim_sha256": claim_sha, "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()}))
