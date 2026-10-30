from pathlib import Path
import subprocess

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
path=repo/"docs/HANDOFF.md"
lines=path.read_text(encoding="utf-8").splitlines()
ix=next(i for i,line in enumerate(lines) if line.startswith("- **P6 integrated startup CURRENT CLAIM"))
lines[ix]+=" BEFORECODE signedownerlease ONLY src/trader_harness/supervisor/link.py + tests/unit/brain/test_link_client.py forstatic-confirmedidle/frameasymmetry: CoreBrainServer._next_frameawaitsfirstbyteoutside5sframedeadline; runner_read_framecurrentlystartstimerbeforefirstbyteandreceiveispendingafterHELLO, so900scadencecanloseidlelink. FIRSTTESTS-ONLYnewcausalrealUnixidlethenframepositiveandboundedHELLO/partialframe/idlecancelcontrols, no timerinflation/planbudget/wire/role/rate/custody changes. ProductionlinkREADONLYuntilROOTnativeproof/explicitrepairrelease; originalclienttests/fixturefacts/assertionsASTheld. Connectalreadyownsoneoutertimeoutcoveringconnect+HELLO+ACK; minimalfuturefixcanawaitfirstbyteoutsideinnerframetimerWHILEpreservingthatouterHELLOdeadlineandoneprefix+bodydeadline, no new publicflag/schema. EffectiveBrain5.3/no5sidlelimit, SI5idle300belongsseparatechannel. Newsource/tests/Git/nativeownedROOT/SAMEbatchreview, no helper/credentials/provider/paidcalls."
first=next(i for i,line in enumerate(lines) if line.startswith("- 2026-10-30:"))
lines[first]="- 2026-10-30: فحص إصلاح تحديث الملف وسياق الصورة المحدّث جارٍ. التدقيق كشف أن عميلالعقول يحتسب مهلة الإطار أثناء الخمول؛ يبدأ شاهد سببي قبل تعديل المصدر، مع حفظ مهلةHELLOوالإطار الجزئي والإلغاء. إقفال السادسة الكامل ما زال مفتوحًا."
row="| P6 Core link idle and frame deadline semantics | ROOT01a187fc / win-naji; signedowner test-first | CLAIMlink.py+test_link_client.pyONLY; firststageDIAGNOSTICtestchanges/prodread-only. Corewaitfirstbyteoutsideframewhileclientdoesnot; needrealUnixidlethenframepositive/HELLOdeadline/partialdeadline/cancelguards. No timeoutraise/wire/custody/rate/budgetchange; actualnativeUNRUN. |"
assert not any(line.startswith("| P6 Core link idle and frame deadline semantics |") for line in lines)
ix=next(i for i,line in enumerate(lines) if line.startswith("| P6 runner and IMAGE startup observation |"))
lines.insert(ix+1,row)
path.write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n")
for argv in (["git","add","docs/HANDOFF.md"],["git","commit","-m","docs(p6): claim causal Core link idle deadline qualification"],["git","push","origin","claude/p6-attestd-runkinds"]):
    subprocess.run(argv,cwd=repo,check=True)
