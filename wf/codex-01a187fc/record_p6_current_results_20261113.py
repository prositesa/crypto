"""Record current bounded results without changing any phase acceptance."""
from pathlib import Path
import datetime
import os
import subprocess
R=Path("C:/Users/NSDAA/CRYPTO")
utc=datetime.datetime.now(datetime.timezone.utc).isoformat()
native=(
 "Native R2 ten-input deployment completed0/after10checks0, actual628e/Joined7add/AFTERa018/handover284e toP5. "
 "Originaldata/runs/FULLlock identities held, C186UNKNOWN retained. P5 owns remaining resolver/nativeHTTP/window; no P6 ordinaryARM or role dispatch."
)
now=(
 f"ANSWER {utc} TO ROOT / CODEX-P5 / P6 OWNERS: Current bounded results: Devicecc5 healthy-first+actualaffected22 LinuxPASS/CLEAN/all2499held e66ceff359516797028b7d9ab5f5a1225859bca0476a27d8ca847525a4369940; sourceIRa58CLOSED0, originala99112P12F/217c27P5F preserved. "
 "Originalcanonical845 FORMAL FULL6actualaffected running52260/labelPRE-P6-PORTAL-DEVICE-A, sourcecc5; wrapperb0e452fd no diagnostic/base/scope override. "
 "Auto01d477 repaired3LinuxPASS/CLEAN/all2495held8de866c31b683b029ac0e1e184768b6b2c208c2bdb6e6e7309846dadac9fc4d8, sourcec52closesAUTO01; baselinead3 3F0P/old21PASS3511 preserved. "
 "AUTO02 conditional hiddenretainedqueue sourcefindingUNMEASURED, sameauthor tests-onlyactual2provider controlactive/old24ASTfixed; no budget/retry/queuebehaviorchange. "
 "Coreprivate PR186 source5903/currentPGGREEN5/2496/85UNRUN remainsUNHOOKED; integratedreview sourcefindings3 beforehealthyfirst2: actualprimary+postcheckOSError masking, constructor dynamicdelegate lookup beforedefinitioncheck, directAccountBook.__init__ pin omitted. Source-only controls/fixes tosame4lease next, no inventedexecutedRED. "
 "PairingrequiredL12 new4source claimfb7/e4ab published/preflightce4; authornotreleased untilCorebatchdisposition, no code freeze of requiredscope. "
 +native+
 " UserP6-QUALITY-WITHOUT-FREEZE remainsactive: fullrequirementscontinueparallel, strongerhealthy/contract/integrationverification beforeacceptance. Allphase6/default/finaltrain/gates/merge/deploy acceptanceOPEN."
)
rows={
 "P6 early portal device custody":"Currentcc5 healthy-first+affected22PASS/CLEANe66/2499held, IRa58CLOSED0. Full6formalrunning52260/PRE-P6-PORTAL-DEVICE-A. Original217c/a991failures preserved; nativeUID/default/HTTPS/full6OPEN.",
 "P6 automatic post-signin canary producer":"AUTO01d477 repaired3PASS/CLEAN8de8+old21PASS3511, baselinead3 preserved/c52sourceclosed. AUTO02hiddenretainedqueue conditionalUNMEASURED/tests-onlyonecontrolactive, old24ASTfixed. Fullaffected/backoff/startup/native/default/full6OPEN.",
 "P6 Core private account and sign-in projection":"PR1865903 frozen85UNRUN/currentPGGREEN5/2496. Integratedsource3findings beforefirsthealthy2: postcheckOSError primary, constructorlookuporder, AccountBookctorpin. Same4sourcefixes/controlnext; UNHOOKEDwire/native/default/full6OPEN.",
}
for root,branch in [(R/".claude/worktrees/p6-canary-schedule","codex/p6-canary-schedule"),(R/".claude/worktrees/p6-portal-device-custody","codex/p6-portal-device-custody"),(R,"main")]:
 path=root/"docs/HANDOFF.md"
 before=path.read_bytes()
 text=before.decode("utf-8").replace("\r\n","\n")
 marker="## Now (current entries only)\n"
 summary="## ملخص للمستخدم (Arabic summary for the user)\n"
 assert text.count(marker)==text.count(summary)==1
 text=text.replace(marker,marker+"\n"+now+"\n",1)
 lines=text.splitlines()
 for i,line in enumerate(lines):
  for label,status in rows.items():
   if line.startswith("| "+label+" |"):
    cells=line.split("|");cells[3]=" "+status+" ";lines[i]="|".join(cells)
 text=("\n".join(lines)+"\n").replace(summary,summary+"\n- نجحت٢٢ حالة محددة لحفظ الأجهزة وثلاث حالات الاستئناف المصححة؛ فحص النطاق الكامل للحفظ جارٍ. تستمر متطلبات٦ بالتوازي، وتُصلح ملاحظات المصدر قبل أول تشغيل للقراءة الخاصة؛ القبول الكامل باقٍ.\n",1)
 temporary=path.with_name("."+path.name+".p6current.tmp")
 assert not temporary.exists()
 temporary.write_text(text,encoding="utf-8",newline="\n")
 assert path.read_bytes()==before
 os.replace(temporary,path)
 subprocess.run(["git","add","--","docs/HANDOFF.md"],cwd=root,check=True)
 subprocess.run(["git","commit","-m","Record verified device and automatic resumption results with explicit review debt"],cwd=root,check=True)
 subprocess.run(["git","push","origin",branch],cwd=root,check=True)
print("CURRENT_RESULTS_RECORDED")
