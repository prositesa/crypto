import hashlib
import json
from pathlib import Path
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-contract-price'
Q=Path(__file__).parent
source='7496a219d2d4f35ed4262c749dfb1e3142a56f2a'
receipt_path=Q/'PG_PRICE_7496_RECEIPT.json'
receipt=json.loads(receipt_path.read_text(encoding='utf-8'))
assert receipt['exit']==0 and receipt['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
assert receipt['before']['head']==receipt['after']['head']==source
def git(*args):
    return subprocess.check_output(['git',*args],cwd=W)
assert git('rev-parse','HEAD').decode().strip()==source
assert not git('status','--porcelain')
hf=W/'docs/HANDOFF.md'
lines=hf.read_text(encoding='utf-8').splitlines(keepends=True)
nows=[i for i,line in enumerate(lines) if line.startswith('E11 NATIVE CONTRACT PRICE SOURCE+TEST FREEZE:')]
rows=[i for i,line in enumerate(lines) if line.startswith('| P5 native raw1m contract-price publication |')]
summary=[i for i,line in enumerate(lines) if line.startswith('- E11: مصدر سعر العقد الخام')]
assert len(nows)==len(rows)==len(summary)==1
lines[nows[0]]=lines[nows[0]].replace('SOURCE+TEST FREEZE:','SOURCE+TEST CURRENT_PG FREEZE:').replace('Current defaultPG+Root ONE integrated review/native+whole5/6 OPEN.', 'Current defaultPG_PRICE_7496 actualGREEN171/CLEAN/unchanged tool+plans+source at7496; cumulative510files/490py affected command retained, client nonwhole-pin notes explicit. Root ONE integrated review/new6native+actuallyaffected original checks/whole5/6 OPEN. PR167 DRAFT https://github.com/prositesa/crypto/pull/167; no ready/merge/phaseclaim.').replace('NEXT: frozen currentPG, Root review+new6/actuallyaffected original paths;', 'NEXT: Root ONE source review+new6/actuallyaffected original paths on frozen source7496;')
lines[rows[0]]=lines[rows[0]].replace('currentPG/Root integratedreview/native/whole acceptance OPEN.', 'CurrentPG7496GREEN171/CLEAN; Root integratedreview/native/whole acceptance OPEN. PR167DRAFT/source7496, HF-only resultcarrier qualified.')
lines[summary[0]]=lines[summary[0]].replace('الحالات الست الجديدة لم تعمل بعد؛ المراجعة والبوابة والقبول الفعلي باقية.', 'الفحص السابق للبوابة ناجح ساكنًا على١٧١ مسارًا متأثرًا؛ الحالات الست الجديدة لم تعمل بعد والمراجعة والقبول الفعلي باقيان. PR167 مسودة.')
hf.write_text(''.join(lines),encoding='utf-8',newline='')
assert git('diff','--name-only').decode().splitlines()==['docs/HANDOFF.md']
subprocess.run(['git','diff','--check'],cwd=W,check=True)
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','Record raw-price static pregate and draft review debt'],cwd=W,check=True)
subprocess.run(['git','push'],cwd=W,check=True)
carrier=git('rev-parse','HEAD').decode().strip()
assert git('diff','--name-only',source,carrier).decode().splitlines()==['docs/HANDOFF.md']
assert not git('status','--porcelain')
ready=json.loads((Q/'FROZEN_SOURCE_AND_TEST_E11.json').read_text(encoding='utf-8'))
for relative, expected in ready['files'].items():
    assert hashlib.sha256((W/relative).read_bytes()).hexdigest()==expected
    assert git('show',source+':'+relative)==git('show',carrier+':'+relative)
ready.update({'head':carrier,'executed_pregate_head':source,'source_head':source,'carrier_delta':'docs/HANDOFF.md ONLY; ALL other tracked blobs byteexact7496','current_pregate':'GREEN171/CLEAN STATIC_ONLY','pregate_receipt':str(receipt_path),'pregate_receipt_sha256':hashlib.sha256(receipt_path.read_bytes()).hexdigest(),'printed_affected_command':receipt['printed_affected_command'],'pr':'https://github.com/prositesa/crypto/pull/167','native':'ALL6_UNRUN','review':'Root ONE integrated SOURCE review pending'})
(Q/'CURRENT_REVIEW_READY_E11.json').write_text(json.dumps(ready,indent=2)+'\n',encoding='utf-8')
body=Q/'PR_BODY.md'
text=body.read_text(encoding='utf-8').replace('Current pregate and Root\'s integrated source review are pending.', 'Current default pregate is GREEN171/CLEAN on that exact source (cumulative inherited dependency scope; all native runs remain pending). Root\'s integrated source review is pending. Result-only HANDOFF carrier `'+carrier+'` preserves every source and test byte.')
body.write_text(text,encoding='utf-8')
subprocess.run(['C:/Program Files/GitHub CLI/gh.exe','pr','edit','167','--repo','prositesa/crypto','--body-file',str(body)],cwd=W,check=True)
print(json.dumps({'carrier':carrier,'source':source,'proof':str(Q/'CURRENT_REVIEW_READY_E11.json'),'sha256':hashlib.sha256((Q/'CURRENT_REVIEW_READY_E11.json').read_bytes()).hexdigest(),'pr':ready['pr'],'native':'ALL6_UNRUN'},indent=2))
