import difflib
import hashlib
import json
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
old=root/'.claude/worktrees/project-status-remaining-dd262f/.cache/claude-85437152/hard'
out=root/'.cache/continuation-20261024/hardening-recovery/shared'
out.mkdir(parents=True,exist_ok=True)
for label in ('H1','H2'):
    sections=[]
    record={}
    for name in ('risk_evaluate.py','risk_verify.py'):
        relative='src/trader_domain/'+name
        left=(old/'base'/relative).read_bytes()
        right=(old/label/'tree'/relative).read_bytes()
        record[relative]={'base_sha256':hashlib.sha256(left).hexdigest(),'candidate_sha256':hashlib.sha256(right).hexdigest()}
        sections.extend(difflib.unified_diff(left.decode('utf-8').splitlines(keepends=True),right.decode('utf-8').splitlines(keepends=True),fromfile='a/'+relative,tofile='b/'+relative))
    patch=''.join(sections).encode('utf-8')
    path=out/f'{label}-shared.patch'
    assert not path.exists()
    path.write_bytes(patch)
    (out/f'{label}-shared.json').write_text(json.dumps({'donor':str(old/label/'tree'),'files':record,'patch_sha256':hashlib.sha256(patch).hexdigest(),'applied':False},indent=2),encoding='utf-8')
    print(label,len(patch),'bytes; READONLY candidate patch prepared, not applied.')
