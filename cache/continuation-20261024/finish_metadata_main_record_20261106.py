from pathlib import Path
import subprocess,json
R=Path('C:/Users/NSDAA/CRYPTO');P=R/'docs/HANDOFF.md'
def c(*a):return subprocess.check_output(a,cwd=R,encoding='utf-8').strip()
assert c('git','diff','--name-only')=='docs/HANDOFF.md'
old=P.read_bytes();s=old.decode('utf-8');lines=s.splitlines();changed=[]
for i,x in enumerate(lines):
 if x.startswith('- **P6 governed native Root control CURRENT'):
  assert x.endswith(' ');lines[i]=x.rstrip();changed.append(i)
assert len(changed)==1 and P.read_bytes()==old
P.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
c('git','diff','--check');subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True);subprocess.run(['git','commit','-m','docs: qualify metadata remedy and claim exact current tools repairs'],cwd=R,check=True);subprocess.run(['git','push','origin','main'],cwd=R,check=True)
head=c('git','rev-parse','HEAD');assert c('git','ls-remote','origin','refs/heads/main').split()[0]==head
E=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer/claimed-unknown-notstarted-preflight-20261106/actual-integration-20261106'
result={'source':'5e96797b1ebc02912d6a80b5c8ed3fa198845530','branch_result':'580b163f8ad3a955d667a9855fd3ac12f7b8d71c','main_result':head,'pr':'https://github.com/prositesa/crypto/pull/129','coordination_note':'Precommit diffcheck stopped on one own trailing space; corrected beforecommit. No dependent source work started before claim.'}
(E/'RESULT_RECORD_POINTERS.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps(result))
