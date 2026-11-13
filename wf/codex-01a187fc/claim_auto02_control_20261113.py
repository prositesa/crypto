"""Document the bounded original queue-visibility control before source changes."""
from pathlib import Path
import datetime
import os
import subprocess

R=Path("C:/Users/NSDAA/CRYPTO")
now=(
    f"ANSWER {datetime.datetime.now(datetime.timezone.utc).isoformat()} TO ROOT / CODEX-P5: "
    "PR185 AUTO01 delta source review c52bd6b3 closes exact e800 lostwake, currentPG GREEN4/2495 and repaired3Linux running41557 on d477; originalad3 baseline3RED/old21PASS3511 retained. "
    "Union OPEN1 AUTO02 conditional queue visibility: Runtime._pump can hold target HUMAN row in localretained while awaiting anotherprovider original_one; original_queued ID stillowned but absentpublishedheap/pending, so _busy may miss it. Source-reachable UNMEASURED, no debit/budget-bypass or exploit claim. "
    "Root RELEASES sameauthor TESTS-ONLY one actual two-provider blocked-send control in existing test_brain_canary_schedule.py; source2d477 and old24testAST stayexact. "
    "Use original_pump/min-gap/realpublisher send await/original_otherprovider pending, originaltargetHuman_queued present while heap-hidden; actualretirement wake, allaccounting before preserved-unattempted-source oracle; cleanup completes/retire ownedoriginaltasks. No manual auto.consume/event.set/fakeTask. "
    "After baseline candidate is only conservative complete-visibility check using original_queued IDs versus publishedheap+pending IDs: ambiguous hiddenownership holds until originalfinalqueue notification. No duplicate owner index, queue reorder, polling/retry, budget/default/model/account changes. Exact implementation remains after measured control/review. "
    "Devicehealthy22PASS e66/formal6running; Core4 source5903 frozen85UNRUN/currentPG running72617; requiredPhase6 continuesparallel."
)
for root,branch in [(R/".claude/worktrees/p6-canary-schedule","codex/p6-canary-schedule"),(R,"main")]:
    path=root/"docs/HANDOFF.md"
    before=path.read_bytes()
    text=before.decode("utf-8").replace("\r\n","\n")
    marker="## Now (current entries only)\n"
    summary="## ملخص للمستخدم (Arabic summary for the user)\n"
    assert text.count(marker)==text.count(summary)==1
    assert sum(line.startswith("| P6 automatic post-signin canary producer |") for line in text.splitlines())==1
    text=text.replace(marker,marker+"\n"+now+"\n",1)
    lines=text.splitlines()
    for index,line in enumerate(lines):
        if line.startswith("| P6 automatic post-signin canary producer |"):
            cells=line.split("|")
            cells[3]=" AUTO01fixd477/sourceclosedc52/currentPGGREEN4/2495/repaired3running41557; oldad3RED+21PASS retained. AUTO02conditionalhiddenretainedqueue UNMEASURED; one realtwo-provider test-only controlRELEASED/old24ASTheld. No budget/queue/retry changes; full6OPEN. "
            lines[index]="|".join(cells)
    text=("\n".join(lines)+"\n").replace(summary,summary+"\n- إصلاح الاستئناف قيد تشغيل ضوابطه المصححة. تُراجع رؤية الطلبات المؤجلة أثناء إرسال مزوّد آخر بضابط فعلي محدود، مع بقاء الميزانية وترتيب العمل كما هما؛ بقية متطلبات٦ مستمرة.\n",1)
    temporary=path.with_name("."+path.name+".auto02.tmp")
    assert not temporary.exists()
    temporary.write_text(text,encoding="utf-8",newline="\n")
    assert path.read_bytes()==before
    os.replace(temporary,path)
    subprocess.run(["git","add","--","docs/HANDOFF.md"],cwd=root,check=True)
    subprocess.run(["git","commit","-m","Claim actual two-provider deferred-queue visibility control"],cwd=root,check=True)
    subprocess.run(["git","push","origin",branch],cwd=root,check=True)
print("AUTO02_TEST_ONLY_LEASE_PUBLISHED")
