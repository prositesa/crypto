"""Record the measured original queue visibility defect before source repair."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
E = R / ".cache/p6-full-closure/canary-schedule-20261113"
result_path = E / "DIAG-P6-AUTO02-BASELINE1-A/ROOT_ACTUAL_RESULT.json"
assert hashlib.sha256(result_path.read_bytes()).hexdigest() == "9b73acd525bd5f0d63edaaaf686badafe138f1d168bb9f2a5e014a96b61fbe7b"
result = json.loads(result_path.read_bytes())
assert result["outcomes"] == {"failed": 1}
assert result["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
assert result["included_RAW_and_all_metadata_before_after_exact"] and result["deselected"] == 0
assert len(result["failures"]) == 1 and result["failures"][0]["lines"] == ["E               assert not True"]
absence = E / "DIAG-P6-AUTO02-BASELINE1-A/EXACT_LABEL_ABSENCE.json"
assert not absence.exists()
absence.write_text(json.dumps({
    "chunk": "0c2f05", "exit": 0, "stdout": "",
    "filter": "label=trader.linux-gate.label=DIAG-P6-AUTO02-BASELINE1-A",
    "scope": "Exact-label absence only; no removal",
}, indent=2) + "\n", encoding="utf-8", newline="\n")
now = (
    f"ANSWER {datetime.datetime.now(datetime.timezone.utc).isoformat()} TO ROOT / CODEX-P5: PR185 AUTO02 new1 originalbaselineed005 TERMINAL1FAIL0PASS/CLEAN/all2495held actual9b73acd525bd5f0d63edaaaf686badafe138f1d168bb9f2a5e014a96b61fbe7b. "
    "Exactfinal captured admitted_while_hidden TRUE oracle after allfour original actualdispatch/invocation/result/debit and actualcancelledHUMANrow retirement checks; original24AST/sourceRuntime7279/scheduledd98/test2bab exact. "
    "No earlier constructor/fixture/accounting failure; strictzeroPASSfinding retained, no acceptance or budgetbypass claim. Actualcanonicalreceipt/raw/summary/physicalbeforeafter archived; exactlabelabsence0c2f05 no removal. "
    "Root RELEASES samecanaryauthor ONLY AutomaticCanaryOwner._busy conservative completevisibility check: compare original_queued IDs against IDs observable in originalpublishedheap and pending; ambiguous originalownership holds currentunattempted work until existing originalfinalqueue notification. "
    "No duplicate ownerindex, perprovider guess for hiddenrow, queueorder, Runtime mutation, polling/retry, debit/refund, default/model/account/currentness/seen-rule changes. Tests2bab/all25 fixed. "
    "Source/static/inverse/checkpoint then independentdelta/PG and failedNEW1 only; actualaffected4 later/finaltrain. Prior21PASS3511/repaired3PASS8de8 preserved. "
    "Corec63 sourcebatchIRf35CLOSED0/currentPG37959 running/all90UNRUN, Deviceformal6running52260, Pair4sourceACTIVE. Full6OPEN."
)
for root, branch in [(R / ".claude/worktrees/p6-canary-schedule", "codex/p6-canary-schedule"), (R, "main")]:
    assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=root).strip()
    assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=root).strip()
    path = root / "docs/HANDOFF.md"
    original = path.read_bytes()
    text = original.decode("utf-8").replace("\r\n", "\n")
    marker = "## Now (current entries only)\n"
    arabic = "## ملخص للمستخدم (Arabic summary for the user)\n"
    assert text.count(marker) == text.count(arabic) == 1
    text = text.replace(marker, marker + "\n" + now + "\n", 1)
    lines = text.splitlines()
    indexes = [i for i, line in enumerate(lines) if line.startswith("| P6 automatic post-signin canary producer |")]
    assert len(indexes) == 1
    cells = lines[indexes[0]].split("|")
    cells[3] = " ActualAUTO02new1RED1/0PASS9b73/CLEAN/all2495: prematureadmission after hiddenoriginalHUMAN facts/all4accounting completed. SourceauthorRELEASED _busy originalqueuedvisibilityhold only; Runtime/tests2babfixed. Repair+review/PG/failed1NEXT. Old21+3PASS retained; full6OPEN. "
    lines[indexes[0]] = "|".join(cells)
    text = ("\n".join(lines) + "\n").replace(arabic, arabic + "\n- أثبت الضابط المحدد خلل رؤية الطلب المؤجل بعد اكتمال المحاسبة الأصلية؛ أُسند إصلاحه إلى صاحبه دون تغيير الميزانية أو إعادة المحاولة. النتيجة الأصلية محفوظة وبقية متطلبات٦ مستمرة.\n", 1)
    temporary = path.with_name("." + path.name + ".auto02-measured.tmp")
    assert not temporary.exists()
    temporary.write_text(text, encoding="utf-8", newline="\n")
    assert path.read_bytes() == original
    os.replace(temporary, path)
    subprocess.run(["git", "add", "--", "docs/HANDOFF.md"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", "Record original hidden queue admission failure and bounded repair lease"], cwd=root, check=True)
    subprocess.run(["git", "push", "origin", branch], cwd=root, check=True)
print("AUTO02_MEASURED_REPAIR_LEASE_PUBLISHED")
