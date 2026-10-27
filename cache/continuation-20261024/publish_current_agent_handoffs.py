"""ROOT-only current HANDOFF pointers copied from immutable task commits."""
from pathlib import Path
import hashlib
import json
import subprocess
ROOT=Path("C:/Users/NSDAA/CRYPTO")
STATE=ROOT/".cache/continuation-20261024/parallel-phases-7-10"
SOURCES=[
 (ROOT/".claude/worktrees/codex-p5-e2-order-state",[("P5 E4","P5 E4"),("P5 E5","P5 E5"),("P5 E6","P5 E6"),("P5 E7","P5 E7"),("P5 E8","P5 E8"),("P5 E11 execution store runtime","P5 E11 execution store runtime")],["- الخامسة:"]),
 (Path("C:/Users/NSDAA/.codex/worktrees/p6-safebox-vault-recovery/CRYPTO"),[("P6 SI3 separate vault recovery claim","Linux SAFE BOX foundation (existing SI3/SI7)")],["- السادسة:"]),
 (Path("C:/Users/NSDAA/.codex/worktrees/p6-si4-signing-keys/CRYPTO"),[("P6 SI4 venue signing and key custody","P6 SI4 venue signing and key custody")],[]),
 (Path("C:/Users/NSDAA/.codex/worktrees/p6-si2-allowlist-recovery/CRYPTO"),[("P6 SI2 retained allowlist recovery claim","P6 SI2 retained allowlist recovery")],[]),
 (Path("C:/Users/NSDAA/.codex/worktrees/p9-ensemble/CRYPTO"),[("Phases 6-10","Phases 6-10")],[]),
 (Path("C:/Users/NSDAA/.codex/worktrees/p11-position-management/CRYPTO"),[("Phases 11-16","Phases 11-16")],[]),
]
path=ROOT/"docs/HANDOFF.md"; before=path.read_bytes(); lines=before.decode("utf-8").splitlines(); receipt=[]
assert not subprocess.check_output(["git","diff","--cached","--name-only"],cwd=ROOT),"foreign staged edits"
def copyline(committed,prefix,kind):
 values=[x for x in committed if x.startswith(prefix)]; assert len(values)==1,(prefix,len(values))
 indices=[i for i,x in enumerate(lines) if x.startswith(prefix)]; assert len(indices)<=1,(prefix,indices)
 if indices: lines[indices[0]]=values[0]
 elif kind=="now":
  i=next(i for i,x in enumerate(lines) if x.startswith("## Now (single current state;")); lines.insert(i+2,values[0])
 elif kind=="row":
  i=lines.index("| Task | Machine | State |"); lines.insert(i+2,values[0])
 else: raise AssertionError("missing summary "+prefix)
for tree,groups,summaries in SOURCES:
 head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=tree,text=True).strip()
 committed=subprocess.check_output(["git","show",head+":docs/HANDOFF.md"],cwd=tree).decode("utf-8").splitlines(); prefixes=[]
 for now,row in groups:
  for prefix,kind in [("- **"+now,"now"),("| "+row,"row")]: copyline(committed,prefix,kind); prefixes.append(prefix)
 for prefix in summaries: copyline(committed,prefix,"summary"); prefixes.append(prefix)
 receipt.append({"tree":str(tree),"head":head,"prefixes":prefixes})
for i,line in enumerate(lines):
 if line.startswith("- السابعة إلى العاشرة:"):
  lines[i]="- السابعة إلى العاشرة: PR31 محفوظ؛ تجميع التوقعات مؤهل58حالة مميزة مع تثبيت سياسة الدورة في السجل الدائم. تحوّل مالك المهمة لمفاتيح وتوقيع SI4 لإتمام الخامسة والسادسة؛ الربط والقبول والتشغيل الكامل للمراحل لم يكتمل."
 if line.startswith("- الحادية عشرة إلى السادسة عشرة:"):
  lines[i]="- الحادية عشرة إلى السادسة عشرة: PR28 محفوظ؛ BT7 مؤهل58حالة مميزة وBT9 مؤهل40 وBT6 مؤهل27 دون إعادة الحزم السابقة. تحوّل مالك المهمة لاسترجاع SI2 لإتمام الخامسة والسادسة؛ مورّدات البيانات والربط والقبول والنشر الكامل مفتوحة."
assert path.read_bytes()==before,"concurrent canonical HANDOFF change"
path.write_bytes(("\n".join(lines)+"\n").encode("utf-8"))
current=STATE/"latest-agent-handoff-pointers.json"
if current.exists():
 old=current.read_bytes(); history=STATE/"pointer-history"; history.mkdir(exist_ok=True)
 saved=history/(hashlib.sha256(old).hexdigest()[:16]+".json")
 if not saved.exists(): saved.write_bytes(old)
current.write_text(json.dumps({"sources":receipt,"current_state_only":True,"no_task_branch_mutations":True},indent=2)+"\n",encoding="utf-8")
subprocess.run(["git","add","--","docs/HANDOFF.md"],cwd=ROOT,check=True)
changed=subprocess.run(["git","diff","--cached","--quiet"],cwd=ROOT)
if changed.returncode==1: subprocess.run(["git","commit","-m","Publish current closure priority, SI2/SI3/SI4 and actual store binding outcomes"],cwd=ROOT,check=True)
else: assert changed.returncode==0
print(json.dumps(receipt,indent=2))
