"""Use the already authenticated current snapshot in the new flat-MARKET check."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/wf_716d3a0b-6d1-1"
C = R / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1"
ext = lambda p: Path("\\\\?\\" + str(p))
sha = lambda b: hashlib.sha256(b).hexdigest()
N = ext(C / "current-native-quote9-combined-delta-pregate-r17-4")
result_raw = (N / "RESULT.json").read_bytes()
assert sha(result_raw) == "d9f2d126e9032353415444ed827aa392b23a0c9dd99787965018beff71eb583a"
result = json.loads(result_raw)
assert result["exit"] == 1 and result["included_RAW_and_all_metadata_before_after_exact"]
assert result["actual_affected_paths"] == []
assert b"Found 1 error in 1 file (checked 9 source files)" in (N / "PREGATE.stdout.log").read_bytes()
path = W / "src/trader/sys/service/paper_financial_source.py"
before_source = path.read_bytes()
assert sha(before_source) == "4446fffc322bb6faa64787c1984109468edc616cb8fba9c6d743ca1579a3f1a2"
old = b"        if not pending.machine.orders:\n            self._check_flat_market_source(read_source, machine)\n"
new = b"        if not machine.orders:\n            self._check_flat_market_source(read_source, machine)\n"
assert before_source.count(old) == 1
after_source = before_source.replace(old, new, 1)
after_sha = sha(after_source)
evidence = {
    "at": datetime.now(timezone.utc).isoformat(),
    "status": "SOURCE_ONLY_CURRENT_MACHINE_READ_REPAIR_TYPES_RUNTIME_PENDING",
    "before": sha(before_source), "after": after_sha,
    "failed_actual": sha(result_raw),
    "changed_only": "NEW flat-MARKET condition pending.machine.orders -> machine.orders",
    "reason": "Pending.machine is statically object. Existing authenticated original methods['_snapshot'] result is already captured into machine immediately before this condition and passed to the same new flat-cut check. The original admission/current checks fence Pending identity before and after acquiring admission. The current snapshot is the correct original subject; no cast/Any/ignore/schema change or predicate bypass.",
    "source_review": "Root physical owner; author notified. Original snapshot call/arguments, admission, retained task, all old code and new source checker unchanged. No new callback.",
    "preserved": "PG35/93de, PG7/7aa2, actualPG9RED1/d9f2 all remain failed. Eight other selected files and prior seven type sites are clean only within failed batch, not overall acceptance.",
    "next": "Same canonical currentPG9 with newsourcehead/hash then union19 only if actualGREEN/bothobligations; no runtime yet.",
}
E = ext(C / "first-unit-real-guard-account-producer-r17-v1/current-machine-condition-remedy-r7-v1")
assert not E.exists()
raw = json.dumps(evidence, indent=2).encode("utf-8") + b"\n"
review_sha = sha(raw)
updates = []
for root in (W, R):
    path_h = root / "docs/HANDOFF.md"
    before = path_h.read_bytes()
    lines = before.decode("utf-8").splitlines()
    idx = next(i for i, line in enumerate(lines) if line.startswith("ANSWER ") and "Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji." in line)
    line = lines[idx]
    assert "PFS4446/" in line
    line = line.replace("PFS4446/", "PFS" + after_sha[:8] + "/", 1)
    start = line.index("RemainingactualNative1/PFS6 type-site source repairs")
    end = line.index("HISTORICAL currentat-e1cf", start)
    line = line[:start] + (
        "ActualPG9 on4404017 TERMINALRED1error1file checked9 d9f2d126/all2591metadata2590RAWheld; priorNative1/PFS6 repaired, no errors inother8selectedfiles. "
        "ONLYNEWflatcondition pending.machine.orders usedobject-typedPending; nowreadsSAMEauthenticatedcurrentmachine.orders alreadycapturedandpassedtochecker, Source1review/" + review_sha + ", no guard/callback/ABI/math change. "
        "NextsamecanonicalcurrentPG9/newsourcepin, BOTHarchitecture+hardeningrequired thenunion19 NEW14+NEW4+actualstoreV2[commit]. RuntimeUNRUN/noGREENupgrade. "
    ) + line[end:]
    lines[idx] = line
    for i, value in enumerate(lines):
        if value.startswith("| P5 Native-owned PAPER quote consumer |"):
            lines[i] = "| P5 Native-owned PAPER quote consumer | RootCodex01a1d35d / sourceowners FROZEN / win-naji; PR181 | CurrentactualPG9 RED1error1file/d9f2 on4404017/all2591metadata2590RAWheld. Previous7 typeerrors fixed; sole NEWproducer Pending.machine objectread corrected to actualheldcurrentmachine. Source1hash" + after_sha + "; samePG9 next/BOTHarchitecture+hardening thenunion19 required, no fullacceptance. |"
        if value.startswith("| P5 first-flat native financial observation |"):
            lines[i] = "| P5 first-flat native financial observation | RootCodex01a1d35d / postcommit_controls FROZEN / win-naji; PR181 | Source4 integrated/review8f5d+e06ef; PFS" + after_sha[:8] + "/recovery3f4c/market5dc9/observedd2ee. ActualPG9 sole NEWcondition typeerror/d9f2 corrected to sameauthenticatedcurrentmachine read. CurrentPG9+union19/default/fullacceptance OPEN; oldflatrefusal/FULL/rollback/coldrestart/oracles retained. |"
    updates.append((path_h, before, ("\n".join(lines) + "\n").encode("utf-8")))
    path_r = root / "docs/evidence/phase-5/report.md"
    before = path_r.read_bytes()
    text = before.decode("utf-8")
    marker = "فحص الأنواع الحالي لهذه النسخة وتشغيلها ما زالا مطلوبين:"
    assert marker in text
    text = text.replace(marker, "فحص strict9 لهذه النسخة انتهى RED بخطأ واحد في شرط MARKET الجديد (d9f2d126، تطابق2591بياناتGit/2590ملفا عاما). الأخطاء السبعة السابقة أُصلحت؛ الشرط الآن يقرأ نفس لقطة الجهاز الأصلية الملتقطة بالفعل بدل حقل Pending المصنف object، ببصمة PFS " + after_sha[:12] + ". إعادة التأهيل الحالي وتشغيل الاختبارات ما زالا مطلوبين:", 1)
    updates.append((path_r, before, text.encode("utf-8")))
assert path.read_bytes() == before_source
for p, before, after in updates:
    assert p.read_bytes() == before
E.mkdir()
(E / "ROOT_CURRENT_MACHINE_SOURCE1_REPAIR.json").write_bytes(raw)
(E / "paper_financial_source.py").write_bytes(after_source)
path.write_bytes(after_source)
for p, before, after in updates:
    p.write_bytes(after)
environment = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
for root in (W, R):
    names = ["docs/HANDOFF.md", "docs/evidence/phase-5/report.md"] + (["src/trader/sys/service/paper_financial_source.py"] if root == W else [])
    subprocess.run(["git", "-c", "core.fsmonitor=false", "add", "--", *names], cwd=root, env=environment, check=True)
    subprocess.run(["git", "-c", "core.fsmonitor=false", "commit", "-m", "fix: read authenticated current machine for initial paper market"], cwd=root, env=environment, check=True)
    print("COMMIT", root, subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(), subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=root, text=True).strip())
print("PFS_FINAL", after_sha, "SOURCE1_REVIEW", review_sha)
