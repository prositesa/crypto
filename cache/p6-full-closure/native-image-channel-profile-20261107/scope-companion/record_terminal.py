from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO'); Q=Path(__file__).resolve().parent; WORK=ROOT/'.claude/worktrees/p5-native-channel-scope'
r=json.loads((Q/'RESULT.json').read_text(encoding='utf-8'))
assert r['qualified'] is True and r['actual_report']['outcomes']=={'passed':4} and r['after']==[] and r['own_remaining_containers']==[]
review=Q/'INDEPENDENT_SCOPE_COMPANION_REVIEW_E11.json'; assert hashlib.sha256(review.read_bytes()).hexdigest()=='7ebe25f947092b412ccd6d8788e534e88067aa9522cca3a506a4d6fc9f620317'
assert r['raw_log_sha256']=='6093ab8506fc1925d73212b6f1d84d79b323893c17ab6f5de8fb141a918d6dcb'
status=('Exact two E17 SCOPE-NET companion findings are DELIVERED for actual socket peer metadata and fixed /run/trader-sbox/sbox.sock read/stream opener. '
 'Source688551d9d on codex/p5-native-channel-scope changes ONLY scope.py and whole test_tripwires.py plus HANDOFF; scanner and other tables/functions remain exact. '
 'Ruff/format/strict mypy two files GREEN. Actual original Linux B affected architecture4 is strict4 PASS/no skip/deselection/failure, raw6093ab8506fc1925d73212b6f1d84d79b323893c17ab6f5de8fb141a918d6dcb, full2206/ZIP76918ed9. '
 'HEAD/index/all physical/frozen files/ZIP/image/caller held and own observed Docker container retired, no label remains. Original MAX6 allocator waited normally; no cap or gate waiver. '
 'E11 independent whole two-file component review CLOSED0, receipt7ebe25f947092b412ccd6d8788e534e88067aa9522cca3a506a4d6fc9f620317. '
 'Original server three grants/document assertions retained, exact new two rows plus actual fixed opener/metadata-only/immutable endpoint context closed. No runtime/MANIFEST/remote/write/secret/process/slot/GO-LIVE change. '
 'Evidence: .cache/p6-full-closure/native-image-channel-profile-20261107/scope-companion/RESULT.json and independent review. '
 'Source lease is RELEASED TO UID for ordinary integration into same PR134 continuation, followed by affected current input qualification/full authoritative gates and integrated runtime review. No new PR/memory and no full E17/5/6 acceptance inferred.')
spec=importlib.util.spec_from_file_location('record',ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=WORK,text=True).strip()
branchhead=mod.update(WORK,head,'docs: record native scope pass and closed peer review before integration handback',[
 ('- **P5 native channel scope companion CURRENT:','- **P5 native channel scope companion CURRENT:** '+status),
 ('| P5 native channel scope companion |','| P5 native channel scope companion | Root01a187fc / win-naji | '+status+' |')],
 '- ROOT تصريح الاتصال المحلي اجتاز الفحوص الأربع على Linux، وأُغلقت مراجعته المستقلة. سُلّم تصحيحه لصاحب ربط التنفيذ للدمج في حزمته؛ لا قبول كامل للمرحلتين بعد.',True)
p=ROOT/'docs/HANDOFF.md'; old=p.read_text(encoding='utf-8'); lines=old.splitlines()
assert not any(l.startswith('- **P5 native channel scope companion CURRENT:') or l.startswith('| P5 native channel scope companion |') for l in lines)
i=next(i for i,l in enumerate(lines) if l.startswith('## Now')); lines.insert(i+2,'- **P5 native channel scope companion CURRENT:** '+status+' Branch result '+branchhead+'.')
i=next(i for i,l in enumerate(lines) if l.startswith('| ---') or l.startswith('|---')); lines.insert(i+1,'| P5 native channel scope companion | Root01a187fc / win-naji | '+status+' Branch result '+branchhead+'. |')
for i,line in enumerate(lines):
    if line.startswith('- **P5 E17 restored execution inputs CURRENT') and ' ROOT COMPANION CLAIM BEFORE SOURCE:' in line:
        lines[i]=line.split(' ROOT COMPANION CLAIM BEFORE SOURCE:')[0]+' The exact two-file scope companion is now delivered on '+branchhead+' with actual4 PASS and independent review CLOSED0; source lease released to UID for ordinary integration, no full runtime acceptance.'
i=lines.index('## ملخص للمستخدم (Arabic summary for the user)'); end=next(j for j in range(i+1,len(lines)) if lines[j].startswith('## ')); lines[i+1:end]=[l for l in lines[i+1:end] if not l.startswith('- ROOT ')]; lines.insert(i+2,'- ROOT تصريح الاتصال المحلي اجتاز الفحوص الأربع على Linux، وأُغلقت مراجعته المستقلة. سُلّم التصحيح للدمج في حزمة التنفيذ؛ فحص حصر العمليات على الراوتر هو التالي.')
assert p.read_text(encoding='utf-8')==old
assert not subprocess.check_output(['git','status','--porcelain'],cwd=ROOT)
p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
for args in (['git','diff','--check'],['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: release native channel scope companion after strict checks and peer review'],['git','push','origin','main']): subprocess.run(args,cwd=ROOT,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
assert subprocess.check_output(['git','ls-remote','origin','refs/heads/main'],cwd=ROOT,text=True).split()[0]==head
(Q/'INTEGRATION_HANDBACK.json').write_text(json.dumps({'source_head':'688551d9d660cd3e423a9e6c5fb2378e7126cfac','branch_result_head':branchhead,'main_record':head,'lease_released_to':'UID for ordinary same PR134 integration','phase_accepted':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'branch_result':branchhead,'main_record':head,'status':'HAND_BACK_PUSH_VERIFIED'}),flush=True)
