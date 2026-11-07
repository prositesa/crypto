from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO'); WORK=ROOT/'.claude/worktrees/p5-native-channel-scope'
BASE='6b7aafb1259645126573b8119865c440408c4a5a'
def git(*a): return subprocess.check_output(['git',*a],cwd=WORK,encoding='utf-8').strip()
assert git('rev-parse','HEAD')==BASE and not git('status','--porcelain')
q=ROOT/'.cache/p6-full-closure/native-image-channel-profile-20261107'
(q/'SCOPE_CLAIM_HEADER_PREFLIGHT_FAILURE.json').write_text(json.dumps({'status':'FAILED_BEFORE_SOURCE_OR_CLAIM_COMMIT','cause':'Older branch uses E17 restored runtime inputs heading, not current-main heading','created_branch_preserved':True,'source_edits':False,'fix':'Add one explicit companion Now and board row to the existing top Now and table, preserving other owners'},indent=2)+'\n',encoding='utf-8')
claim=('Root01a187fc / win-naji CLAIM BEFORE SOURCE on codex/p5-native-channel-scope, base6b7aafb12; main claim4de9d85d5. '
 'Exclusive ONLY tests/architecture/rules/scope.py and WHOLE tests/architecture/test_tripwires.py. '
 'Exact current sbox_channel896bce80 has two SCOPE-NET findings: imports socket for SO_PEERCRED metadata and fixed open_unix_connection. '
 'P5 AM5 (2160/2181/2182), SI4/SI5 fixed peer matrix and actual PA1 authorize gate.read/stream.attach at /run/trader-sbox/sbox.sock; no write or new destination. '
 'Add only these two exact grants and their closed count/node/endpoint tripwires; scanner and all other grants remain unchanged. No safebox MANIFEST edit, runtime edit, Root API, readiness/slot/consent/GO-LIVE authority. '
 'UID retains runtime source, P6 admission/OMS, E11 IMAGE/census, Claude Store. '
 'Next: exact source companion, meaningful affected architecture check and integrated independent review, then ordinary integration into same PR134 continuation. No new PR/project memory or inherited acceptance.')
p=WORK/'docs/HANDOFF.md'; old=p.read_text(encoding='utf-8'); lines=old.splitlines()
assert not any('P5 native channel scope companion' in l for l in lines)
i=lines.index('## Now'); lines.insert(i+2,'- **P5 native channel scope companion CURRENT:** '+claim)
i=lines.index('| --- | --- | --- |'); lines.insert(i+1,'| P5 native channel scope companion | Root01a187fc / win-naji | '+claim+' |')
i=lines.index('## ملخص للمستخدم (Arabic summary for the user)'); lines.insert(i+2,'- ROOT بدأ تعديل التصريح المعماري المحدد للاتصال المحلي بالخزنة؛ تعديل المصدر لم يبدأ بعد.')
assert p.read_text(encoding='utf-8')==old and git('rev-parse','HEAD')==BASE
p.write_text('\n'.join(lines)+'\n',encoding='utf-8')
subprocess.run(['git','diff','--check'],cwd=WORK,check=True)
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=WORK,check=True)
subprocess.run(['git','commit','-m','docs: claim exact E17 local channel architecture companion'],cwd=WORK,check=True)
branch=git('branch','--show-current'); subprocess.run(['git','push','origin',branch],cwd=WORK,check=True)
head=git('rev-parse','HEAD'); assert git('ls-remote','origin','refs/heads/'+branch).split()[0]==head
(q/'SCOPE_COMPANION_CLAIM.json').write_text(json.dumps({'branch':branch,'worktree':str(WORK),'base':BASE,'claim_head':head,'files':['tests/architecture/rules/scope.py','tests/architecture/test_tripwires.py'],'phase_accepted':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'claim_head':head,'status':'PUSH_VERIFIED'}),flush=True)
