"""Record the repaired original control without upgrading the full acceptance."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
E = R / ".cache/p6-full-closure/canary-schedule-20261113"
actual_path = E / "DIAG-P6-AUTO02-REPAIRED1-A/ROOT_ACTUAL_RESULT.json"
assert hashlib.sha256(actual_path.read_bytes()).hexdigest() == "56178ec580300c44c541c2c31627f1023221af64ffc73b0ed504c34dd1275aee"
actual = json.loads(actual_path.read_bytes())
assert actual["outcomes"] == {"passed": 1} and actual["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
assert actual["included_RAW_and_all_metadata_before_after_exact"] and actual["deselected"] == 0
absence = actual_path.parent / "EXACT_LABEL_ABSENCE.json"
assert not absence.exists()
absence.write_text(json.dumps({"chunk": "a0ece2", "exit": 0, "stdout": "", "filter": "label=trader.linux-gate.label=DIAG-P6-AUTO02-REPAIRED1-A", "scope": "Exact-label absence only; no removal"}, indent=2) + "\n", encoding="utf-8", newline="\n")
sync_path = E / "ROOT_SYNC_STATUS_LOCK_HELD_20261113.json"
assert not sync_path.exists()
sync_path.write_text(json.dumps({"session": 29684, "chunk": "df7193", "command": "sync_state.py status", "exit": 1, "result": "sync lock is held", "lock_mutation": "NONE", "ignored_mirror": "UNCONFIRMED"}, indent=2) + "\n", encoding="utf-8", newline="\n")
now = (
    f"ANSWER {datetime.datetime.now(datetime.timezone.utc).isoformat()} TO ROOT / CODEX-P5: AUTO02current2dd PG GREEN4/all2495held; originalfailedNEW1 repairedPASS/CLEAN/0other/0deselected actual56178ec580300c44c541c2c31627f1023221af64ffc73b0ed504c34dd1275aee. "
    "Both final admission+seen oracles nowexecuted after allfour originaldispatch/invocation/result/debits and actualcancelled-HUMANrow retirement; no queueorder/budget/refund/currentness change. "
    "Original9b73 baseline1FAIL0PASS/admittedTrue retained, baselinefinalseenUNREACHED; sourceIR661CLOSED0/proof9517/static e9c8/Runtime7279/test2bab held. "
    "Originalcanonical845 FORMAL FULL4actualaffected running88014/PRE-P6-AUTO02-A, no diagnostic/base/scope override; old21+3passed evidence retained without standalone replay. "
    "Durable accepted-verdict/backoff/currentstartupSTATUS remainsUNIMPLEMENTED; samecanaryauthor read-only exactrecord/replay/crash-order preflightactive, no newsourcekind yet. "
    "Corec63 healthy2PASS1ba6/full5running90229, Devicecc5 full6PASS3162db5e/PR184draftbodyupdatedverified3905, Pair4source/staticrefinementcontinues. "
    "Latest syncstatus29684LOCK_HELD recorded, no lockmutation/fullcachemirrorclaim. Full6/native/default/finaltrain/merge/deployOPEN."
)
for root, branch in [(R / ".claude/worktrees/p6-canary-schedule", "codex/p6-canary-schedule"), (R, "main")]:
    assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=root).strip()
    assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=root).strip()
    path = root / "docs/HANDOFF.md"
    original = path.read_bytes()
    text = original.decode("utf-8").replace("\r\n", "\n")
    parts = [
        part for part in text.split("\n\n")
        if not (part.startswith("ANSWER 2026-11-13") and ("AUTO02 sameowner sourceonlyrepair" in part or "PR185 AUTO02 new1 originalbaselineed005" in part))
    ]
    text = "\n\n".join(parts)
    marker = "## Now (current entries only)\n"
    arabic = "## ملخص للمستخدم (Arabic summary for the user)\n"
    assert text.count(marker) == text.count(arabic) == 1
    text = text.replace(marker, marker + "\n" + now + "\n", 1)
    text = text.replace(
        "Sameauthor repairingONLY_busy ephemeraloriginal_queued visibility ambiguityhold; firstWIP0da8/runtime7279+test2babBYTEFIXED, static/inverse/freeze next.",
        "AUTO02fix2dd/IR661/PGGREEN4 repaired1PASS5617/CLEAN; originalcanonical845 FORMAL FULL4actualaffected running88014, Runtime7279/test2bab fixed.",
    )
    lines = text.splitlines()
    indexes = [i for i, line in enumerate(lines) if line.startswith("| P6 automatic post-signin canary producer |")]
    assert len(indexes) == 1
    cells = lines[indexes[0]].split("|")
    cells[3] = " Current2dd/PGGREEN4/2495/sourceIR661CLOSED0; actualrepaired1PASS/CLEAN5617 withbothfinaloracles/all4accounting. Original9b73RED1 preserved. FormalFULL4running88014/PRE-P6-AUTO02-A. Durableverdict/backoff/startupSTATUS/native/default/finaltrain/full6OPEN. "
    lines[indexes[0]] = "|".join(cells)
    text = ("\n".join(lines) + "\n").replace(arabic, arabic + "\n- نجح الضابط الفاشل للاستئناف بعد الإصلاح، مع اكتمال المحاسبة وشرطي القبول المحددين؛ بدأ فحص نطاقه الكامل. النتائج الأصلية محفوظة، والربط والتأهيل الأصلي وإغلاق٦ بالكامل باقية.\n", 1)
    temporary = path.with_name("." + path.name + ".auto02-result.tmp")
    assert not temporary.exists()
    temporary.write_text(text, encoding="utf-8", newline="\n")
    assert path.read_bytes() == original
    os.replace(temporary, path)
    subprocess.run(["git", "add", "--", "docs/HANDOFF.md"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", "Record native queue visibility regression passing before full affected qualification"], cwd=root, check=True)
    subprocess.run(["git", "push", "origin", branch], cwd=root, check=True)
print("AUTO02_REPAIRED_RESULT_RECORDED")
