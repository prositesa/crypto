import json,subprocess
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
area=Path(__file__).resolve().parent/'merge-main-f8c6db5d25'
result=[]
for name in ('docs/HANDOFF.md','docs/spec/readme-answers.md'):
    p=root/name
    data=p.read_bytes()
    lines=data.splitlines(keepends=True)
    output=[]
    i=0
    count=0
    while i<len(lines):
        if not lines[i].startswith(b'<<<<<<< '):
            output.append(lines[i]);i+=1;continue
        count+=1
        i+=1;ours=[];theirs=[]
        while not lines[i].startswith(b'======='):
            ours.append(lines[i]);i+=1
        i+=1
        while not lines[i].startswith(b'>>>>>>> '):
            theirs.append(lines[i]);i+=1
        i+=1
        output.extend(theirs)
        output.append(b'\n')
        output.extend(ours)
    merged=b''.join(output)
    assert count==1 and b'<<<<<<< ' not in merged and b'>>>>>>> ' not in merged
    # Both raw sides remain intact; the incoming/current coordination entry comes first.
    assert b''.join(ours) in merged and b''.join(theirs) in merged
    if name.endswith('readme-answers.md'):
        merged+=b'\nAUTO-CONTINUE-ON-SYNC-WAIT-20261125, AUTO-RETRY-APPROVED-OPERATIONS-20261125 and SYNC-LOCK-AUTO-CONTINUE-20261125 record the same user instruction. Their retained texts do not create separate acceptance gates or additional deployment authority.\n'
    assert p.read_bytes()==data
    p.write_bytes(merged)
    result.append({'path':name,'both_conflict_sides_preserved':True,'incoming_current_entry_first':True})
assert subprocess.check_output(['git','diff','--name-only','--diff-filter=U'],cwd=root,text=True).splitlines()==['docs/HANDOFF.md','docs/spec/readme-answers.md']
(area/'RESOLUTION.json').write_text(json.dumps({'files':result,'method':'ordinary merge; both side bytes retained; decision aliases documented'},indent=2)+'\n',encoding='utf-8')
print(json.dumps(result))
