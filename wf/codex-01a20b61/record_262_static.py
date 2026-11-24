"""Record original static scope and bounded B6 results without promoting acceptance."""
from pathlib import Path
import hashlib
import json
import subprocess

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-phase-join-01a20b61'
A=C/'.cache/integration/p6-phase-join-01a20b61'
head='262fd99ee312bbc3448419d33d56045c991d8c31'
assert subprocess.check_output(['git','-C',str(R),'rev-parse','HEAD']).decode().strip()==head
result=json.loads((A/'union-static-262fd/process.json').read_bytes())
assert result['exit']==0 and result['terminal'] and result['source_and_tool_held']
raw=(A/'union-static-262fd/stdout.txt').read_bytes()
t=raw.decode('utf-8')
assert 'PREGATE GREEN (static)' in t and 'net_new=0 files_red=0 shim=0' in t
def scope(prefix):
    return json.loads(next(line[len(prefix):] for line in t.splitlines() if line.startswith(prefix)))
data={**result,'selected_B':scope('PREGATE-AFFECTED '),'required_A':scope('PREGATE-LEG-A '),
      'stdout_sha256':hashlib.sha256(raw).hexdigest(),'changed_files':38,'python_files':34,
      'B6_source_review':'cbaa0a8e15f9ca12f3ba1f20aadfea7ec779e2078582cf1795cc7aa0a668ebb5',
      'B6_joined_context_review':'8c04bf27a99e8fbf766235f8303e9a4ec9a77790f736c095d6c15e5228a9c878',
      'B6_DIAG_head':'e191dd12a31089c465ce56c54016e378a58c9b56','B6_DIAG_passed':21,
      'B6_DIAG_archive':'a5ae227256483dae52c245a52b38da890903a9d4cbf647e17abf5565d26dad8f',
      'whole_runtime_native_PAPER_phase_release_deploy':'OPEN'}
out=A/'CURRENT-262FD-PROGRESS.json'
assert not out.exists()
out.write_text(json.dumps(data,indent=2,sort_keys=True)+'\n',encoding='utf-8')
sha=hashlib.sha256(out.read_bytes()).hexdigest()
row=(f'- **P6-CURRENT-262FD-STATIC-AND-B6-COMPONENT-20261125:** Exact262fd full shared static GREEN38files/34Python/fence0/tool15fdb, selected B{len(data["selected_B"])}/A{len(data["required_A"])}; current progress {sha}. '
     'B6 seven returned/adopted with SAME source cbaa0a8e/context8c04bf27 CLOSED0; original x86 e191 controls21PASS/3.9s/archivea5ae2272/source held/owned cleanup. '
     'No whole B/A/native or phase acceptance. HYG/exit-key owner proposals, actual PAPER/durable recovery, current native/default/image and final train/release/deploy remain OPEN.\n\n')
hf=R/'docs/HANDOFF.md'
before=hf.read_bytes()
assert b'P6-CURRENT-262FD-STATIC-AND-B6-COMPONENT-20261125' not in before
hf.write_bytes(row.encode()+before)
(A/'current-262fd-row.txt').write_text(row,encoding='utf-8')
print(json.dumps({'status':'EXACT_STATIC_AND_COMPONENT_RECORDED','B':len(data['selected_B']),
                  'A':len(data['required_A']),'sha256':sha,'docs_only':True}))
