from pathlib import Path
import ast
import hashlib
import json
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
evidence=root/".cache/p6-full-closure/dependency-integration-20261030"
paths=["src/trader/sys/service/app.py","tests/unit/config/test_defaults.py","tests/unit/config/test_properties.py","docs/HANDOFF.md"]
def git_bytes(*args):
    return subprocess.check_output(["git",*args],cwd=repo)
parents={stage:{name:git_bytes("show",f":{stage}:{name}") for name in paths} for stage in (2,3)}
for stage,files in parents.items():
    for name,data in files.items():
        (evidence/(f"stage{stage}--"+name.replace('/','--'))).write_bytes(data)
def union_conflicts(text,mode):
    lines=text.splitlines(keepends=True)
    out=[]
    i=0
    while i<len(lines):
        if not lines[i].startswith("<<<<<<< "):
            out.append(lines[i]); i+=1; continue
        start=i+1
        divider=next(j for j in range(start,len(lines)) if lines[j].startswith("======="))
        end=next(j for j in range(divider+1,len(lines)) if lines[j].startswith(">>>>>>> "))
        ours=lines[start:divider]
        theirs=lines[divider+1:end]
        if mode=="app":
            out.append("from trader.store import DatabaseSettings, SqliteGradeRecord, core_database_settings\nfrom trader.store.migrate import SchemaFact\nfrom trader.store.runtime import ExecutionStoreRuntime\nfrom trader.sys.service.brain import BrainFactory, BrainService, bind_market, production_brain\n")
        elif mode=="docs" and not out[-1].startswith("--impossible--"):
            # All incoming human/task updates outside these three conflict blocks already
            # auto-merged. Preserve task rows from both before ownership-aware dedup below.
            if any(line.startswith("| ") for line in ours+theirs):
                out.extend(ours+theirs)
            else:
                out.extend(ours)
        else:
            out.extend(ours+theirs)
        i=end+1
    return "".join(out)
for name in paths[:3]:
    path=repo/name
    merged=union_conflicts(path.read_text(encoding="utf-8"),"app" if name.endswith("app.py") else "union")
    assert "<<<<<<<" not in merged
    ast.parse(merged)
    path.write_text(merged,encoding="utf-8",newline="\n")

name="docs/HANDOFF.md"
path=repo/name
lines=union_conflicts(path.read_text(encoding="utf-8"),"docs").splitlines()
theirs=parents[3][name].decode("utf-8").splitlines()
ours=parents[2][name].decode("utf-8").splitlines()
theirs_phase=next(line for line in theirs if line.startswith("- **Phase 6 CURRENT FULL CLOSURE"))
ix=next(i for i,line in enumerate(lines) if line.startswith("- **Phase 6 CURRENT FULL CLOSURE"))
lines[ix]=theirs_phase+" ROOTordinarymainintegrationNOWincludesverifiedP5main d742abe05, inputqualificationUNRUN; notacceptance/mainmerge."
def board_rows(source_lines):
    start=next(i for i,line in enumerate(source_lines) if line.startswith("## Work board"))
    end=next((i for i in range(start+1,len(source_lines)) if source_lines[i].startswith("## ")),len(source_lines))
    return {line.split("|",2)[1].strip():line for line in source_lines[start:end] if line.startswith("| ")}
our_rows,their_rows=board_rows(ours),board_rows(theirs)
start=next(i for i,line in enumerate(lines) if line.startswith("## Work board"))
end=next(i for i in range(start+1,len(lines)) if lines[i].startswith("## "))
seen=set()
board=[]
historical=[]
for line in lines[start+1:end]:
    if not line.startswith("| "):
        board.append(line); continue
    key=line.split("|",2)[1].strip()
    if key=="P6 offline image build context":
        historical.append("Historical superseded claim: "+line)
        continue
    if key in seen:
        continue
    seen.add(key)
    own=key.startswith(("P6 ","Phase 6 ","Phase6 ","Phase 7 ","Phase 8 "))
    board.append((our_rows if own else their_rows).get(key,line))
lines[start+1:end]=board
if historical:
    insert=next(i for i,line in enumerate(lines) if line.startswith("## Historical"))
    lines[insert+2:insert+2]=historical+[""]
ix=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[ix]+=" Ordinarymain d742abe05 integration resolved3sourceconflicts by uniononly: realExecutionStoreRuntime+SchemaFact+trustedjournaltimeout retained withBrainFactory/OwnedExchangeTime/_start_brain; configliteral/default coverage includesbothBrainandP5EXkeys, noassertionremoved. AllClaudeP5incomingcurrentrows/decisionspreserved; duplicateoldcontextclaimmovedhistorical. Static/inputarchitecture/nativequalificationUNRUN; protectedagentWIP2+2notstaged. Samebatchreviewad0fd3a1closedold5+IR06/newIR07MINOROPEN, WindowscontextREDowneractive. Userdependencyreference10-20recordedreadmeanswers; current6then7then8prioritycontinues."
first=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30:"))
lines[first]="- 2026-10-30: دُمجت مصادرالتخزين والتنفيذ المعتمدة فيmainإلى فرع السادسة مع حفظ بدء العقول وتغطية إعدادات المسارين. تعارضات المصدر محددة ومحلولة؛ فحص أثر الدمج هو التالي، والسادسة وقبولها ونشرها مفتوحة."
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")

answers=repo/"docs/spec/readme-answers.md"
text=answers.read_text(encoding="utf-8")
marker="## 2026-10-30: خريطة اعتماد المراحل 10–20"
assert marker not in text
text+="""
## 2026-10-30: خريطة اعتماد المراحل 10–20

قدّم المستخدم خريطة الاعتماد التالية للمتابعة. الأساسات والحسابات المذكورة قابلة للبناء قبل اكتمال الربط؛ قبول المرحلة كاملة يتطلب تبعياتها وفحوصها وتشغيلها. أولوية ROOT الحالية مستمرة: إغلاق 6 بالكامل ثم 7 ثم 8، مع حفظ العمل اللاحق القائم.

| المرحلة | التبعيات المطلوبة للإقفال | الأجزاء الممكن بناؤها الآن |
|---|---|---|
| 10 كشف الفرص | 5: التنفيذ والحماية والتداول التجريبي؛ 9: موافقة العقول؛ 6: تشغيل العقول | الفحص والمؤشرات؛ OP2 في #45 |
| 11 إدارة المراكز | 5: التخزين والتنفيذ والحماية والمطابقة؛ 10؛ مراجعة العقول | منطق الخروج والمراجعة في #28 |
| 12 الاختبار على التاريخ | التخزين ومحاكي المنصة اللذان وصلا main مع #20 | أغلب أدوات المختبر في #28 |
| 13 التداول التجريبي | #41 وبقية محرك التنفيذ من 5 | حسابات المعايرة والقياس |
| 14–16 التعلم والمختبر والبطل والمتحدي | 12 و13 وأجزاء آخر 5 والعقول | الأساسات #44 والحسابات الصافية |
| 17 لوحة التحكم | واجهة الإدارة من 5 وبوابة 6 | نماذج العرض، #26 |
| 18 الأمان | أغلب الربط يحتاج 5 و6 | فاحص تسرب الأسرار #27 |
| 19 الاستعادة بعد الانهيار | المطابقة وتسلسل بدء التشغيل من 5 | نماذج الانقطاع والاستئناف #29 و#33 |
| 20 النشر | المراحل السابقة كلها | نماذج التثبيت والإصدار #30 و#34 |

هذه إحالات تخطيطية كما قدّمها المستخدم، وليست شهادة دمج أو قبول حالي لطلبات الدمج المفتوحة. تظل نتائجها الفعلية وملاكها وحالة القبول في HANDOFF.
"""
answers.write_text(text,encoding="utf-8",newline="\n")
changed=paths+["docs/spec/readme-answers.md"]
metadata={"parents":{str(stage):{p:hashlib.sha256(b).hexdigest() for p,b in files.items()} for stage,files in parents.items()},"resolved":{p:hashlib.sha256((repo/p).read_bytes()).hexdigest() for p in changed},"source_policy":"union additive integration, no limits/guards/assertion waiver", "qualification":"UNRUN", "unstaged_agent_files":["scripts/deploy/build_image_context.py","tests/unit/deploy/test_image_context.py","deploy/router/brain_startup.py","tests/unit/deploy/test_brain_startup.py"]}
(evidence/"resolved-main-pre-static.json").write_text(json.dumps(metadata,indent=2)+"\n",encoding="utf-8",newline="\n")
subprocess.run(["git","add",*changed],cwd=repo,check=True)
checks=[]
for cmd in ([str(root/".venv/Scripts/python.exe"),"-m","ruff","check","--no-cache",*paths[:3]],[str(root/".venv/Scripts/python.exe"),"-m","ruff","format","--check",*paths[:3]],[str(root/".venv/Scripts/python.exe"),"-m","mypy","--cache-dir",str(root/".cache/mypy"),"--follow-imports=silent","--strict",*paths[:3]]):
    done=subprocess.run(cmd,cwd=repo,text=True,encoding="utf-8",capture_output=True,check=False)
    checks.append({"argv":cmd,"exit":done.returncode,"stdout":done.stdout,"stderr":done.stderr})
    (evidence/"resolved-main-static.json").write_text(json.dumps(checks,indent=2)+"\n",encoding="utf-8",newline="\n")
    if done.returncode:
        print(done.stdout,done.stderr)
        raise SystemExit(done.returncode)
print("Resolved source/docs staged; scoped static GREEN; merge commit still pending exact tree and HANDOFF disposition.")
