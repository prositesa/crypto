from pathlib import Path
import re
import subprocess
import json

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-async-publication'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/async-publication-seam-v1/dependency-516f'
p=W/'docs/HANDOFF.md'; prior=p.read_bytes(); text=prior.decode('utf-8')
pattern=r'^<<<<<<< HEAD\n(.*?)^=======\n(.*?)^>>>>>>> 516f62fc7\n'
def merge(m):
    ours=[x for x in m.group(1).splitlines() if not x.startswith('- **P5 control source integration:**')]
    theirs=m.group(2).splitlines()
    return '\n'.join(ours+[x for x in theirs if x not in ours])+'\n'
text,n=re.subn(pattern,merge,text,flags=re.M|re.S); assert n==2
text=text.replace('NEXT ordinary integrate516f dependency, qualify all inherited target catalogue rows/inputs, finish scoped recovery hook', 'Ordinary exact516f dependency integrated with HANDOFF-only conflict stages preserved; NEXT qualify all inherited target catalogue rows/inputs, finish scoped recovery hook')
assert not any(marker in text for marker in ('<<<<<<<','=======\n','>>>>>>>'))
assert p.read_bytes()==prior; p.write_text(text,encoding='utf-8',newline='\n')
args=['git','diff','--name-only','--diff-filter=U']
assert subprocess.check_output(args,cwd=W,text=True).strip()=='docs/HANDOFF.md'
target='516f62fc7'
cat='tests/hardening/h5/rows/protect.json'
expected=subprocess.check_output(['git','show',target+':'+cat],cwd=W)
assert (W/cat).read_bytes()==expected
data={'dependency':target,'before':'d420b37f91a633c06e7760700a2dbef32f5068fd','conflict':'HANDOFF_ONLY_THREE_STAGES_RETAINED','target_protect_rows':len(json.loads(expected)),'status':'DEVELOPMENT_INTEGRATION_NOT_NATIVE_ACCEPTANCE'}
(Q/'UNION.json').write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
for args in [['git','add','--','docs/HANDOFF.md'],['git','diff','--cached','--check'],['git','commit','-m','Merge reviewed control and exact hardening remedy into async publication work'],['git','push','origin','HEAD']]: subprocess.run(args,cwd=W,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip())
