from pathlib import Path
import hashlib
import json
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
base = root / ".cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5/IR21-proc-root-repair"
ready_path = base / "READY.json"
assert hashlib.sha256(ready_path.read_bytes()).hexdigest() == "29c95286df8b0fe3ce4e4842868364aae5f69193b7f88f0c8f85c67188c0702f"
ready = json.loads(ready_path.read_text(encoding="utf-8"))
assert all(hashlib.sha256((repo / name).read_bytes()).hexdigest() == pin for name, pin in ready["source"].items())
changed = set(subprocess.check_output(["git", "diff", "--name-only"], cwd=repo, text=True).splitlines())
assert changed == set(ready["source"]) - {"tests/unit/deploy/test_brain_clock_proc_identity.py"}
assert subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard"], cwd=repo, text=True).splitlines() == ["tests/unit/deploy/test_brain_clock_proc_identity.py"]
assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=repo, text=True).strip()
path = repo / "docs/HANDOFF.md"
before = path.read_bytes()
lines = before.decode("utf-8").splitlines()
at = next(i for i, line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[at] = lines[at].replace("Then coherent freeze/changed-input tests and untraced actual positive Root observer.", "IR21 source4 READY29c95286 now STATIC GREEN and adopted THIScommit as UNQUAL candidate: Probe259b6ddf, RootPolicyae972b63 Probe-pin only, contextdd5ce9e2 Probe-pin only, new DATA testsa0947eae. Root projection keeps dev/ino/mode/uid/gid, peer/ns still6fields; same procfs/FD/path/credentials/ticks/pidfd/domain/exit0/reap guards. Initial Ruffmagic-values and format stops preserved, corrected only named width/format; no native before all3 statics GREEN. NEXT coherent freeze and exact64cases (fixture45 +newprojection18+changedcontext1), then untraced actual Root observer on the same source. No routine Root2/12/broker replay.")
lines[at] += " Fixture3 source adopted183fdd5ae remains byteexact13b2/496e/81ae after Root source4; qualified new source requires actual focused+Root checks, no old rawGREEN upgrade."
at = next(i for i, line in enumerate(lines) if line.startswith("| P6 CLOCK ephemeral observer lifetime |"))
lines[at] = "| P6 CLOCK ephemeral observer lifetime | ROOT01a187fc / win-naji; PR48 DRAFT | Fixture3 adopted183fdd5ae/static8650, Rootreview9f0712ca; native45 UNRUN. IR21 source4 READY29c95286/staticGREEN adopted THIScommit Probe259b6ddf/RootPolicyae972b63/contextdd5ce9e2/new DATA18 a0947eae; exact pin companions only. Initial static stops retained; unchanged actual native observer control next after exact64case focused qualification. Oldb89 diagnosis qualifiedfalse/no Rootstamp, originals7cb9/7c842 and pendingRED2a50/mixed69REDf717 preserved. WholeRoot/target/P0/SIZE/gates/merge/release/whole6 OPEN. |"
at = next(i for i, line in enumerate(lines) if line.startswith("- 2026-10-30 (ROOT الحالي"))
lines[at] = "- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): السادسة مفتوحة. حُفظ إصلاح مدخلات الاختبارات وتصحيح هوية /proc، وفحوص المصدر الأربعة سليمة. لا تُستخدم قيمة عدّاد الروابط المتغيّرة لهوية دليل /proc، وتبقى حقول الهوية الثابتة وبقية فحوص العملية والعزل. التالي 64 حالة متأثرة ثم شاهد Root الحقيقي بلا أدوات التشخيص. مخزن الميثاق وSI9 من الخامسة متبقيان؛ الربط التشغيلي والبوابات والإصدار والنشر والقبول الكامل باقية."
assert path.read_bytes() == before
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
for args in (
    ["git", "add", *ready["source"], "docs/HANDOFF.md"],
    ["git", "commit", "-m", "fix(p6): separate proc-root structure from its volatile link counter"],
    ["git", "push", "origin", "claude/p6-attestd-runkinds"],
):
    subprocess.run(args, cwd=repo, check=True)
print(subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip())
