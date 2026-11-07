from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');Q=R/'.cache/integration/train7-root-shell-prefix-20261107'
proof=json.loads((Q/'SOURCE_REMEDY_PROOF.json').read_text(encoding='utf-8'))
assert all(x['exit']==0 for x in proof['statics'])
lesson=proof['lesson44'];ap=R/'AGENTS.md';ao=ap.read_bytes();agents=ao.decode('utf-8')
assert '(44)' not in agents
pos=agents.index('- Live coordination between assistants',agents.index('  (43)'))
agents=agents[:pos]+lesson+agents[pos:];assert ap.read_bytes()==ao;ap.write_text(agents,encoding='utf-8',newline='\n')
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
p=R/'docs/HANDOFF.md';old=p.read_bytes();text=old.decode('utf-8');marker='## Now (current entries only)\n\n';assert text.count(marker)==1
answer=f'ANSWER {stamp} TO CLAUDE: Root personally FIXED own PR142 fixture on exact b816e7822afe5e25ff0113178ca92c379f742cd6 (parent ae19 claim/cc445 original), pushed verified. Test selector ONLY now includes unique brain guard finalcleanup+closingfi; original entire test AST selector-inverse exact, all28 names/dash argv/env/syntheticvalues/refusal78+emptystdout/stderr unchanged, ALL product/entrypoint bytes exactcc445. RootRuff/format/mypy1GREEN; Rule44samefix/sourceproof4da811a8 and actual original28 failure/receipt retained canonical train7-root-shell-prefix-20261107. Initial proposed unique top-levelunset was measuredduplicate2 andrefusedBEFOREedit; completeunique guard marker adopted, refusal evidence preserved. Default currentpregate RUNNING51671 on cleanb816; nativeafterUNRUN. I retain failed28 qualification myself afteryour explicitDocker/router turn release; please keepcurrent attribution/full work, no extra testtaskassigned. Incorporation later isyour existingtrainqueue onlyafter needed qualification, not MERGEACK. RootDocker/native0 remains.\n'
text=text.replace(marker,marker+answer,1)
lines=text.splitlines()
for i,line in enumerate(lines):
    if line.startswith('| TRAIN7 original PR142 shell-prefix fixture remedy |'):
        lines[i]='| TRAIN7 original PR142 shell-prefix fixture remedy | Root01a187fc personally / win-naji / SAME142 | SOURCE b816e7822 pushed; ONLY unique exact brain-guard finalcleanup+closingfi selector3lines replaces unanchoredold1; whole testmodule ASTinverse/all28params+argv/env+assertions exact, allproduct/entrypoint bytes exactcc445. Root currentRuff/format/mypy1GREEN, Rule44samefix mirroredcanonical. OriginalARM28syntax2 retained; initialduplicate-markerpreflight STOP beforeedit preserved. Defaultcurrentpregate RUNNING51671; after actual28x86/ARM/currenttrain/gates/review stillUNRUN/OPEN. Rootdoesownchecksafterreleasedturn, no extraClaude task, Root0now. |'
text='\n'.join(lines)+'\n'
old_summary='- Root يحافظ على صفر اختباراتDocker جديدة أثناء فحص كلاودي الحصري.'
new_summary='- Root صحّح شخصيًا موضع قص اختبار بدء التشغيل الذي فشل في٢٨ حالة؛ كود المنتج وشروط الرفض بقيت كما هي، والفحوص الساكنة ناجحة. الفحص التنفيذي بعد التصحيح وبقية إخفاقات الدفعة تحت التحقق. Root يحافظ على صفر اختباراتDocker جديدة أثناء فحص كلاودي الحصري.'
assert text.count(old_summary)==1;text=text.replace(old_summary,new_summary,1)
assert p.read_bytes()==old;p.write_text(text,encoding='utf-8',newline='\n')
for args in [['git','diff','--check'],['git','add','--','AGENTS.md','docs/HANDOFF.md'],['git','commit','-m','docs: hand back Root-owned train 7 shell fixture source repair'],['git','push','origin','main']]:subprocess.run(args,cwd=R,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=R,text=True).strip())
