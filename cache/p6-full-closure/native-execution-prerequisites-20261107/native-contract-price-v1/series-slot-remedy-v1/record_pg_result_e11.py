import hashlib
import json
from pathlib import Path
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-contract-price'
Q=Path(__file__).parent
SOURCE='ffdb11a267e0905a844d4bf5b2753cc0ed4ca574'
def git(*args):
    return subprocess.check_output(['git',*args],cwd=W)
receipt_path=Q/'PG_PRICE_SLOT_FFDB_RECEIPT.json'
receipt=json.loads(receipt_path.read_text(encoding='utf-8'))
assert receipt['exit']==0 and receipt['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
assert receipt['before']['head']==receipt['after']['head']==SOURCE
assert git('rev-parse','HEAD').decode().strip()==SOURCE and not git('status','--porcelain')
hf=W/'docs/HANDOFF.md'
lines=hf.read_text(encoding='utf-8').splitlines(keepends=True)
now=[i for i,line in enumerate(lines) if line.startswith('E11 NATIVE CONTRACT PRICE SERIES-SLOT SOURCE FREEZE:')]
row=[i for i,line in enumerate(lines) if line.startswith('| P5 native raw1m contract-price publication |')]
summary=[i for i,line in enumerate(lines) if line.startswith('- E11: مصدر سعر العقد الخام')]
assert len(now)==len(row)==len(summary)==1
lines[now[0]]=lines[now[0]].replace('SERIES-SLOT SOURCE FREEZE:','SERIES-SLOT CURRENT_PG FREEZE:').replace('currentPG NEXT.', 'currentPG_PRICE_SLOT_FFDB actualGREEN171/CLEAN/unchanged tool+plans+source atffdb; all6nativeUNRUN.').replace('NEXT: currentPG then Root ONE integrated source review/new6+actuallyaffected original paths;', 'NEXT: Root ONE integrated source review then new6+actuallyaffected original paths; HF-only resultcarrier/sourceffdb equivalence qualified;')
lines[row[0]]=lines[row[0]].replace('current static8/inverseGREEN/currentPG NEXT;', 'current static8/inverseGREEN/PGffdbGREEN171CLEAN;').replace('checkpoint not native accepted.', 'sourceffdb/HF-only resultcarrier; ALL6nativeUNRUN, not native accepted.')
lines[summary[0]]='- E11: مصدر سعر العقد الخام واختباراته الست مثبتة في مسودةPR167؛ فحوص الملفات الثمانية وفحص ما قبل البوابة على١٧١ مسارًا ناجحة ساكنًا. فحص واصف الحقل قبل القراءة وضابط الخاصية المزروعة أُضيفا؛ مراجعةRoot والتشغيل الفعلي للحالات الست والقبول الكامل ما زالت مفتوحة.\n'
hf.write_text(''.join(lines),encoding='utf-8',newline='')
assert git('diff','--name-only').decode().splitlines()==['docs/HANDOFF.md']
subprocess.run(['git','diff','--check'],cwd=W,check=True)
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','Record native-price descriptor static qualification and review debt'],cwd=W,check=True)
subprocess.run(['git','push'],cwd=W,check=True)
head=git('rev-parse','HEAD').decode().strip()
assert git('diff','--name-only',SOURCE,head).decode().splitlines()==['docs/HANDOFF.md']
assert not git('status','--porcelain')
ready=json.loads((Q/'REVIEW_READY_E11.json').read_text(encoding='utf-8'))
ready.update({'head':head,'source_head':SOURCE,'executed_pregate_head':SOURCE,'carrier_delta':'docs/HANDOFF.md ONLY; ALL other tracked blobs byteexactffdb','current_pregate':'GREEN171/CLEAN STATIC_ONLY','pregate_receipt':str(receipt_path),'pregate_receipt_sha256':hashlib.sha256(receipt_path.read_bytes()).hexdigest(),'printed_affected_command':receipt['printed_affected_command'],'native':'ALL6_UNRUN','review':'Root ONE integrated SOURCE review pending'})
(Q/'CURRENT_REVIEW_READY_E11.json').write_text(json.dumps(ready,indent=2)+'\n',encoding='utf-8')
body=Q/'PR_BODY.md'
text=body.read_text(encoding='utf-8').replace('Current default pregate is running;', 'Current default pregate is GREEN171/CLEAN on exact `ffdb11a267e0905a844d4bf5b2753cc0ed4ca574`; result-only HANDOFF carrier `'+head+'` preserves all other tracked bytes;')
body.write_text(text,encoding='utf-8')
subprocess.run(['C:/Program Files/GitHub CLI/gh.exe','pr','edit','167','--repo','prositesa/crypto','--body-file',str(body)],cwd=W,check=True)
print(json.dumps({'head':head,'source':SOURCE,'ready':str(Q/'CURRENT_REVIEW_READY_E11.json'),'sha256':hashlib.sha256((Q/'CURRENT_REVIEW_READY_E11.json').read_bytes()).hexdigest(),'native':'ALL6_UNRUN'},indent=2))
