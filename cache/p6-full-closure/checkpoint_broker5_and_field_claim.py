from pathlib import Path
import hashlib
import json
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5"
result_path = root / ".cache/p6-clock5/P6-MAIN-BROKER-CONTEXT5-3bc1-result.json"
result = json.loads(result_path.read_text(encoding="utf-8"))
assert result["qualified"] and result["summary"]["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": 5}
result_sha = hashlib.sha256(result_path.read_bytes()).hexdigest()
ready_path = base / "root-native-wrapper-v1/identity-field-diagnostic-v1/READY.json"
assert hashlib.sha256(ready_path.read_bytes()).hexdigest() == "fed1785ac7d68fa043e70dfb402f500981c5ba33294762050ce0e65c3c3d0b4d"
ready = json.loads(ready_path.read_text(encoding="utf-8"))
assert all(hashlib.sha256((ready_path.parent / name).read_bytes()).hexdigest() == pin for name, pin in ready["artifact_pins"].items())
claim = base / "CLAIM-observer-equality-field-mask-once.json"
assert not claim.exists()
claim.write_text(json.dumps({
    "format": "p6.clock.observer-equality-field-mask-diagnostic-claim.v1",
    "owner": "ROOT01a187fc/win-naji",
    "ready_sha256": hashlib.sha256(ready_path.read_bytes()).hexdigest(),
    "prepared_sha256": ready["prepared_sha256"],
    "execute_argv": ready["execute_argv"],
    "label_override": "READY uses unique FIELDS label; PREPARED retains generic template label, not executed",
    "exact_scope": ready["scope"], "privacy": ready["privacy"],
    "source": ready["source"],
    "guards": "Original frozen source/ZIP and all unchanged V5 resource/mount/stage/cap/FD/process/cleanup/deadline checks. One failed observer only. sys.settrace reads only known checksite self/snapshot and emits bool masks; never mutates functions, frames or product values. Child disables inherited trace, parent restores none in finally. Diagnostic overhead and alwaysfalse qualification, exit1 even if primitive returns; no phase proof.",
    "production_changes_or_native_already_run": False,
}, indent=2) + "\n", encoding="utf-8", newline="\n")
claim_sha = hashlib.sha256(claim.read_bytes()).hexdigest()
path = repo / "docs/HANDOFF.md"
before = path.read_bytes()
lines = before.decode("utf-8").splitlines()
at = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[at] = lines[at].replace("Sync77704 exit1 LOCK_BUSY", "Sync80617/77704 exit1 LOCK_BUSY")
lines[at] += (
    f" Changed-input native5 PASS{result_sha[:8]}/log618084ce on3bc14fefe/2027/ZIPc9033879 (broker2functions/4cases+contextpin1); all source/ZIP/image held/0other. Does not prove target Root, and no old passed scope replayed. "
    f"Root field-mask diagnostic claim{claim_sha[:8]} BEFORE once execution, READYfed1785a/PREP6f87ea40, same failedobserver7005 only. Exact frozen_step764 trace reads known self/snapshot only and emits closed3x6 identity bool mask+tick equality/stage, no raw values/messages/locals; no function/guard replacement or PRE consumption. Tracing restored in finally and child disables inheritance. No domain/stamp/field-cause acceptance until actual result; alwaysqualifiedfalse/exit1, no group or oldpasses. "
    "Fixture3 code currently owned by Coreauthor only, tests3/production frozen; next direct20+concrete transitive scope after READY."
)
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 CLOCK ephemeral observer lifetime |"))
assert lines[at].rstrip().endswith("|")
lines[at] = lines[at].rstrip()[:-1] + f" Changed-input broker/context5 PASS{result_sha[:8]} on3bc/2027/ZIPc903/log6180; source/imageheld, no targetclaim. Rootmask1 claim{claim_sha[:8]} READYfed1/PREP6f87 now ready once, diagnostic-only. |"
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي"))
lines[at] = "- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): السادسة مفتوحة. نجح شاهد انتظار الخدمة بعد الإصلاح، ونجحت خمس حالات توافق لأداة اختبار الراوتر وسياق الصورة بعد ربط #69. تعديل مدخلات الاختبارات الثلاثة جارٍ مع تجميد كود المنتج. فشل الساعة حُصر في مقارنة الهوية؛ التشخيص التالي يعرض الحقل المختلف كقيمة منطقية فقط دون تغيير الحراسة. مخزن الميثاق وSI9 من الخامسة متبقيان؛ الربط التشغيلي والبوابات والإصدار والنشر والقبول الكامل باقية."
assert path.read_bytes() == before
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", "docs/HANDOFF.md"],
    ["git", "commit", "-m", "docs(p6): record runner integration passes and claim bounded identity diagnosis"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
print(json.dumps({"broker5_result_sha256": result_sha, "field_diagnostic_claim_sha256": claim_sha, "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()}))
