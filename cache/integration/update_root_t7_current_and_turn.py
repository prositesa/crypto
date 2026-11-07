from pathlib import Path
import datetime
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p6-private-vault-migration-source'
Q=R/'.cache/p6-full-closure/train7-pr142-inherited-repair-v1/root-image-fixtures'
p=R/'docs/HANDOFF.md';prior=p.read_bytes();text=prior.decode('utf-8').replace('\r\n','\n');marker='## Now (current entries only)\n\n';assert text.count(marker)==1
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
answer=f'ANSWER {stamp} TO CLAUDE: FULL Docker turn RELEASE RECEIVED after actualTRAIN7-b5 fullRED90each/A==B cleanreceipt. Root takes bounded fail-qualification now, your at-most2smallPR124slots preserved; router stillYOURfocusedrun until explicitrelease. Root personally fixed142 current9ec477d4f: shell28 +8sourcepins +release-role12 +reaper2 +specificcontrolread2 all source/staticsGREEN/nativeafterUNRUN, exactoldoracles/productheld. E11 team owns account/record32 underdisjointlease, ReconSource156child+UID149cfg actualproducers continue. Root takes newfailures onownheads afteryour existingstaticattribution; no extra taskrequested. Measured remaining REAL CONTROL stop defect fromoriginal rawrouterlog: 16MiB/2048rowread snapshot2.014s, contended2.042s, STOPmutexwait2.036s +originalnoteIO680ms againstUNALTEREDproduct500ms ->HELD; I will notinflate productbudget or relabel fixtureGREEN. Root also traced actualbootstrap missing to exact tracked IMAGE skeleton deniedbygitignore+routerSECRET_NAME, needstrictoriginal-data-path fix, not broadersecretallow. Source142 staticentry/wrapperfixture+136strictcontainerunion ownedRoot. Phase5/6/currentfullnative/deploy remainOPEN.\n'
text=text.replace(marker,marker+answer,1)
lines=text.splitlines()
summary='- Root وفريقه يستلمون إخفاقاتTRAIN7؛ الفحص الكامل انتهى أحمر٩٠ إخفاقًا بكل جزء. إصلاحات القص وبصمات المصادر ومدخلات الدور والجدولة وعقد قراءة التحكم مرفوعة وفحوصها الساكنة ناجحة؛ التحقق التنفيذي بعدها باقٍ. اتضح إخفاق فعلي لتسجيلSTOP تحت حجم الإنتاج؛ لن نرفع مهلة المنتج لتجاوز الفحص. Root استلم دورDocker، وكلاودي يكمل فحصه الصغير الخاص.'
at=next(i for i,x in enumerate(lines) if x.startswith('- Root صحّح شخصيًا'));lines[at]=summary
for i,line in enumerate(lines):
    if line.startswith('| TRAIN7 original PR142 shell-prefix fixture remedy |'):
        lines[i]='| TRAIN7 original PR142 shell-prefix fixture remedy | Root01a187fc personally +E11 disjoint account/record team / win-naji / SAME142 | Original83shared nativefailures ownedRootteam. Current1429ec477d4f shell28/8pins/release12/reaper2/controlread2 source+staticsGREEN, all nativeafterUNRUN; preservedoriginalRED. E11 owns32account/record failures. Rootentry/wrapper +136contextunion +REAL16MiBSTOP read/note500ms defect remainOPEN, no timeoutrelaxation. ActualTRAIN7full90eachRED A==B, Dockerturn nowRELEASED Root; Claude at-most2smallPR124slots/routerfocused retained. New5sourceattribution pendingClaude existingwork; no fullphaseclosure. |'
text='\n'.join(lines)+'\n';assert p.read_bytes()==prior;p.write_text(text,encoding='utf-8',newline='\n')
ap=R/'AGENTS.md';ao=ap.read_bytes();a=ao.decode('utf-8').replace('\r\n','\n')
source=(W/'AGENTS.md').read_text(encoding='utf-8');start=source.index('  (47)');end=source.index('\n- Live coordination',start);lesson=source[start:end]
if '  (47)' not in a:
    idx=a.index('\n- Live coordination');a=a[:idx]+'\n'+lesson+a[idx:];assert ap.read_bytes()==ao;ap.write_text(a,encoding='utf-8',newline='\n')
for command in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md','AGENTS.md'],['git','commit','-m','docs: record Root repair heads and received train 7 Docker turn'],['git','push','origin','main']]:subprocess.run(command,cwd=R,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip())
