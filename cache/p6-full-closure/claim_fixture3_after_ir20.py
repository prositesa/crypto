from pathlib import Path
import hashlib
import json
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5"
plan_path = base / "fixture8-exact-plan/plan-v3.json"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(plan_path) == "d9ec34cf8dd00b1e91c85ce3d73704d29c096ee7ed76a048cd83b6141572fc51"
plan = json.loads(plan_path.read_text(encoding="utf-8"))
assert all(sha(repo / name) == pin for name, pin in plan["preimages"].items())
assert not subprocess.check_output(["git", "status", "--porcelain"], cwd=repo, text=True).strip()
normative = {
    ".cache/brain-design/PLAN.md": "854c7307d482689a702533fac15ff865ad89749dada4db6f35532d8b91f8b2aa",
    ".cache/si-design/PLAN.md": "fef05b2e40ea02e62e37617df66406fcff3d31e87b0574bfb7145f1d9bbddd9d",
    "docs/spec/readme-answers.md": "80aa948e83494416ae8923fc0150ef41d7eef4a1d91d8735c3a279532b7d095a",
    "docs/spec/RULES-PRECEDENCE.md": "ebf5124fe6c341c28a9df99a0bc61149d7ff9dc16a6e804531ca6e9ff2f074fe",
}
assert all(sha(root / name) == pin for name, pin in normative.items())
stop = base / "fixture8-exact-plan/effective-plan-literal-proof-stop.json"
assert not stop.exists()
stop.write_text(json.dumps({"state": "PRECLAIM_STOP_BEFORE_SOURCE_EDIT", "cause": "ROOT copied a truncated RULES SHA literal; actual canonical bytes unchanged", "corrected_actual_sha256": normative["docs/spec/RULES-PRECEDENCE.md"], "source_or_native_ran": False}, indent=2) + "\n", encoding="utf-8")
claim = base / "CLAIM-fixture3-genuine-producers-after-IR20.json"
assert not claim.exists()
data = {
    "format": "p6.clock.fixture3-genuine-producer-claim.v1",
    "owner": "ROOT01a187fc / p6_core_invocation / win-naji",
    "base": "7ecac34c1df05fb078518303f886ec13c82f092e",
    "effective_normative_hashes": normative,
    "effective_scope": "Existing Phase6 private CLOCK/helper lifecycle; no product feature/verb/grant/UID/cap/ceiling changes. Latest amendment is p99SafeBox5ms only, unrelated; current-only HANDOFF and lean-agent use apply. All production files frozen, no takeover of Claude Gate.",
    "write_paths_preimages": plan["preimages"],
    "plan_sha256": sha(plan_path),
    "precondition": "IR20 sourceed09/Image29dc actual causal1 nowPASS4c6b44f2 on frozenf1fd/2024/ZIP0a1125; oldRED preserved. Currentmain+reviewedPR69 integrated ordinary merge7ecac; no old GREEN upgraded.",
    "exact_scope": {k: plan[k] for k in ("Home", "composition", "barrier")},
    "guardrails": "Use actual _start_helper and Supervisor central sole reaper; no group.bound/ready/PID/stat/UID flags, no second waiter, no skipped tests or payload/assertion weakening. Home metadata control is explicitly DATA, real bounded socket scheduling only, no Root/PID/cleanup invention. Composition budget bytes DATA, protected reader unchanged. Any necessary named-test delta beyond stale private metadata phase must be disclosed before adoption.",
    "checks": "Scoped Ruff/format/strict mypy+whole old AST/assert/decorator/payload comparisons. AST/reserved request selectors before native. ROOT owns native: direct20 plus transitive cold23+image1+causal1 after shared fixture input changes, newly coupled router broker selectors2, concretely affected context pin1. No unrelated33/oldRoot proofs replay.",
    "classification": "Test input producer/lifecycle correction, no production authority. Renamed/changed private expectation and test classification recorded; final integrated review/SIZE/gates remain open.",
    "phase_or_merge_ready": False,
}
claim.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
claim_sha = sha(claim)
path = repo / "docs/HANDOFF.md"
before = path.read_bytes()
lines = before.decode("utf-8").splitlines()
at = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[at] = lines[at].replace("no write lease yet", f"fixture3 claim{claim_sha[:8]} NOW published before edits")
lines[at] += f" Active fixture3 claim{claim_sha[:8]} on merged7ecac owns ONLY homes/composition/barrier test producers under plan d9ec; production frozen. ROOT runs exact direct20 and concrete transitive23+1+causal1 after static adoption; broker2/contextpin1 are separate changed-input qualification."
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 CLOCK ephemeral observer lifetime |"))
lines[at] = f"| P6 CLOCK ephemeral observer lifetime | ROOT01a187fc / Coreauthor / win-naji; PR48 DRAFT | IR20 genuine causal1 PASS4c6b44f2 onf1fd; originalRED preserved. Current main/PR69 ordinary merge7ecac, exact Gate/incoming brokerAST+priorUIDS1012/1120 held. Fixture3 claim{claim_sha[:8]} BEFORE test-only edits under plan d9ec, exact3 preimages verified/production frozen. NEXT static adoption then direct20 + transitive23+1+causal1, coupled broker2/contextpin1. Observer diagnostic identity/start equality764 RED7c842/cause-fieldunknown; no Rootproof/groupUNRUN. Fulltarget/P0/SIZE/gates/whole6 OPEN. |"
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي"))
lines[at] = "- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): السادسة مفتوحة. نجح شاهد انتظار الخدمة الحقيقي بعد الإصلاح. دُمجت تبعية اختبار الراوتر #69 في فرع السادسة، ويبدأ إصلاح ثلاثة ملفات لمدخلات الاختبارات القديمة، مع تجميد كود المنتج وحفظ تأكيدات الرفض والهوية. شاهد الساعة ما زال يرفض عدم تطابق هوية مجهول الحقل والسبب. مخزن الميثاق وSI9 من الخامسة متبقيان؛ الربط التشغيلي والبوابات والدمج والإصدار والنشر والقبول الكامل باقية."
assert path.read_bytes() == before
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): claim genuine fixture producers after pending-helper repair"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
print(json.dumps({"claim_sha256": claim_sha, "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()}))
