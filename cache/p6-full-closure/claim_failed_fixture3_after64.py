from pathlib import Path
import hashlib
import json
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5"
p = root / ".cache/p6-clock6/P6-CLOCK-FIXTURE-PROC64-2e6f-result.json"
assert hashlib.sha256(p.read_bytes()).hexdigest() == "31d456a556227964528cb859aa7b6fd88e7fc4757469ea2524361dab41ee893b"
d = json.loads(p.read_text(encoding="utf-8"))
assert not d["qualified"] and d["summary"]["steps"]["pytest-B"]["report"]["outcomes"] == {"failed": 3, "passed": 61}
assert d["after"] == [] and d["image_before"] == d["image_after"]
pins = {
    "tests/unit/deploy/test_brain_helper_barrier.py": "81ae567138fccc877e964b2cf83881739a0e4c5a4835bbe07295bc6501fb803a",
    "tests/unit/deploy/test_brain_version_cold_start.py": "fd3739922b2040fd8415c09e341dea675814527f49f57e1dd48db6d87721afbc",
    "tests/unit/deploy/test_brain_image.py": "4b98dcc83c6670be9a4028e53d075e163efbe690bc231359480cd5126b9d7d8b",
}
assert all(hashlib.sha256((repo / name).read_bytes()).hexdigest() == pin for name, pin in pins.items())
assert not subprocess.check_output(["git", "status", "--porcelain"], cwd=repo, text=True).strip()
claim = base / "CLAIM-failed3-local-fixture-inputs-after64.json"
assert not claim.exists()
failures = d["summary"]["steps"]["pytest-B"]["report"]["failures"]
claim.write_text(json.dumps({
    "format": "p6.clock.failed3-local-fixture-input-claim.v1",
    "owner": "ROOT01a187fc / p6_core_invocation / win-naji",
    "base": d["head"], "actual_result_sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
    "actual_raw_sha256": d["log_sha256"],
    "write_preimages": pins,
    "exact_failed_selectors": [row["id"] for row in failures],
    "scope": {
        "barrier": "Only failed helper-death named test: use existing real ignore_term payload option for consumers so the asserted pending-cleanup state is actually present rather than already legitimately reaped in the same native _reap. Keep all assertions/SSH checks/kill-reap progression; no production changes or pretending live processes after actual reap.",
        "cold": "Only failed no-observation-before-ready named test: first pending _installation_tick legitimately arms existing configured retry; same fake Clock0 after ACK is still before _installation_retry_at. If normative contract permits that existing bounded retry (verify, no new mapping run), advance existing explicit DATA clock to the actual existing due point, keep all old before-ready and after-due assertions. Never overwrite retry/owner/group/ready state or enlarge policy/deadline. If a real mandatory immediate-start requirement contradicts this, report instead of editing expectation.",
        "image": "Only failed attestd listener/no-vault-pipe named test plus narrowly necessary imports/explicit DATA context helper: compose existing genuine native helper generation + DataOwner observation/actual Kernel acceptance producer before actual instance.start. Reuse native_owner/DataOwner test facilities as explicitly synthetic installation metadata with actual fork/pidfd/sole-reap flow. No manual InstallationLease/ready/held assignment or _require_installation bypass, no false Root acceptance. Preserve actual listener FD and forbidden vault/key assertions and real launch plumbing call.",
    },
    "shared_fixtures_and_production_frozen": True,
    "new_helpers": "Only if essential for named image DATA producer; disclose exact helper/import/signature deltas before adoption; no global fixture mutation.",
    "checks": "Scoped statics/whole old module AST except exactly3 named functions +newnecessaryhelper/imports; all old payload/assertions/decorators held. ROOT then frozen failed3 only. Prior61 reuse only after actual input/callpath proof, not fresh64; preserve original RED.",
    "classification": "Test producer/scheduling correction, no product guards/UID/caps/ceilings/wire relaxation. Existing batch review and phase gates remain required.",
    "phase_or_merge_ready": False,
}, indent=2) + "\n", encoding="utf-8", newline="\n")
claim_sha = hashlib.sha256(claim.read_bytes()).hexdigest()
path = repo / "docs/HANDOFF.md"
before = path.read_bytes()
lines = before.decode("utf-8").splitlines()
at = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[at] = lines[at].replace("NEXT coherent freeze and exact64cases (fixture45 +newprojection18+changedcontext1), then untraced actual Root observer on the same source.", f"Actualfirst64 on2e6fcc847/2028/ZIPcedb0a48 RED61PASS3FAIL result31d456a5/log7cc27ee5, all source/ZIP/imageheld/0skip-deselect-error. New18/context1 passed, only three old producer tests failed; preserve wholeRED and source-onlyreview2494ba68 CLOSED0 separately. Failed3 claim{claim_sha[:8]} NOW published BEFORE local test-only fixes; all shared fixtures/production frozen. NEXT failed3 only after static adoption with prior61 reuse requiring actual input/callpath proof; notfresh64. Untraced exact2e6 Rootobserver1 wrapper being prepared independently, not an upgrade of RED64.")
lines[at] += " Failed3 scope: deterministic native ignoreTERM consumers for pending cleanup, existing bounded retry DATA clock due point after pre-ready invalidation, and actual current-generation DataOwner observation before image launch. Every original assertion retained, no direct lease/ready assignment or guard bypass; any normative contradiction is a source finding, not fixture permission."
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 CLOCK ephemeral observer lifetime |"))
lines[at] = f"| P6 CLOCK ephemeral observer lifetime | ROOT01a187fc / Coreauthor / win-naji; PR48 DRAFT | Source2e6/2028/ZIPcedb native64 RED31d456a5/log7cc27ee5 =61PASS3FAIL/0other/sourceheld. New proc18/context1 passed, source-only seven-file review2494ba68 CLOSED0; whole64 remainsRED. Failed3 claim{claim_sha[:8]} before local named-test producer fixes, sharedfixtures/production frozen; oldasserts/payloads held. NEXT static adoption and failed3 only/prior61 actualcallpath reuse, notfresh64. Untraced positive Root1 exact2e6 preparation ongoing; no Rootstamp/target/P0/SIZE/fullgates/whole6 acceptance. |"
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي"))
lines[at] = "- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): السادسة مفتوحة. الفحص المتأثر سجّل61 ناجحة و3 إخفاقات مع سلامة المصدر. حالات هوية /proc الجديدة اجتازت؛ الإخفاقات الثلاثة في ترتيب التوقف وإعادة المحاولة وتجهيز ملاحظة التثبيت داخل اختبارات قديمة، وإصلاحها المحدد جارٍ مع حفظ تأكيداتها وحراسات المنتج. شاهد Root الحقيقي ما زال باقياً؛ مخزن الميثاق وSI9 من الخامسة والربط التشغيلي والبوابات والإصدار والنشر والقبول الكامل متبقية."
assert path.read_bytes() == before
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): preserve 64-case result and claim three failed fixture producers"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
print(json.dumps({"claim_sha256": claim_sha, "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()}))
