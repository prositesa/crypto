import hashlib
import json
import re
import subprocess
from pathlib import Path

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-paper-system-settings'
Q=Path(__file__).parent/'merge-de8-v1'
Q.mkdir(exist_ok=True)
OURS='9828eec22e3939559e7d4ac0903113632c1ce6e9'
THEIRS='de8a73af029c571272c15284d920489d0baa5f68'
def run(*args):
    return subprocess.run(args,cwd=W,capture_output=True,check=True).stdout
assert run('git','rev-parse','HEAD').decode().strip()==OURS
assert run('git','rev-parse','MERGE_HEAD').decode().strip()==THEIRS
archive=json.loads((Q/'THREE_STAGES.json').read_text(encoding='utf-8'))
for entry in archive:
    assert hashlib.sha256(Path(entry['path']).read_bytes()).hexdigest()==entry['sha256']
p=W/'docs/HANDOFF.md'
text=p.read_text(encoding='utf-8')
pattern=re.compile(r'<<<<<<< HEAD\n(.*?)=======\n(.*?)>>>>>>> '+THEIRS+r'\n',re.S)
matches=list(pattern.finditer(text))
assert len(matches) in (0,1)
if matches:
    ours,theirs=matches[0].groups()
    uid=theirs.split('\n\nE11 NATIVE PAPER SYSTEM SOURCE WIP:')[0]
    text=pattern.sub(uid+'\n\n'+ours,text)
text=text.replace('UID Store de8 source all4phases typed prepGREEN awaits ordinary union;',
                  'UID Store de8 source all4phases typed prepGREEN now ordinary-integrated with incoming3/ownsource byte identities qualified;')
text=text.replace('NEXT send completion exports then ordinarymerge exact UID supplier and continue actualcoordinator.prepare',
                  'Completion exports delivered to UID for authenticated H5 consumption; NEXT actualcoordinator.prepare')
text=text.replace('UIDde8 all4Storephases prepGREEN incoming ordinaryunion.',
                  'UIDde8 all4Storephases prepGREEN ordinary-integrated exact; completion consumer followup pending.')
assert not re.search(r'^(<<<<<<<|=======|>>>>>>>)',text,re.M)
p.write_text(text,encoding='utf-8',newline='\n')
proof={'grade':'ORDINARY_SYSTEM_STORE_DEVELOPMENT_UNION_NOT_READY','parents':[OURS,THEIRS],
       'conflict_stages':archive,'incoming_exact':{},'own_exact':{},'native':0}
incoming=['src/trader/store/repos/paper.py','src/trader/store/repos/paper_risk.py',
          'tests/unit/service/test_native_paper_system_journal.py']
for rel in incoming:
    raw=(W/rel).read_bytes()
    assert raw==run('git','show',f'{THEIRS}:{rel}'),rel
    proof['incoming_exact'][rel]=hashlib.sha256(raw).hexdigest()
changed=run('git','diff','--name-only',OURS,'--','src','tests').decode().splitlines()
assert set(changed)==set(incoming),changed
proof['own_exact']={'method':'git byte diff entire tracked src/tests against own immutable parent',
                    'only_changed_paths':changed,'all_other_tracked_source_and_tests_byte_exact':True}
run('git','add','docs/HANDOFF.md')
run('git','diff','--check','--cached')
run('git','commit','-m','Merge actual no-order SYSTEM ledger supplier into producer work')
proof['head']=run('git','rev-parse','HEAD').decode().strip()
run('git','push','origin','codex/p5-native-paper-system-settings')
assert not run('git','status','--porcelain')
raw=(json.dumps(proof,indent=2)+'\n').encode('utf-8')
(Q/'ORDINARY_UNION_PROOF.json').write_bytes(raw)
print(json.dumps({'head':proof['head'],'incoming_exact':len(proof['incoming_exact']),
                  'own_exact':len(proof['own_exact']),'proof_sha256':hashlib.sha256(raw).hexdigest()}))
