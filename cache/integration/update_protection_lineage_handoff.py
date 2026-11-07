from pathlib import Path
import json
import subprocess
import sys

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WORK=ROOT/'.claude/worktrees/p5-native-protection-adjustment-lineage'
packet=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
label='P5 native protection adjustment lineage'
path=WORK/'docs/HANDOFF.md'; prior=path.read_bytes(); text=prior.decode('utf-8')
body=packet['body']; summary=packet['summary']
lines=text.splitlines(); now=[i for i,s in enumerate(lines) if s.startswith('- **'+label+' CURRENT:')]
row=[i for i,s in enumerate(lines) if s.startswith('| '+label+' |')]
summ=[i for i,s in enumerate(lines) if s.startswith('- Protection adjustment producer:')]
assert len(now)<=1 and len(row)<=1 and len(summ)<=1
if now: lines[now[0]]='- **'+label+' CURRENT:** '+body
if row: lines[row[0]]='| '+label+' | Root01a187fc source / P6 native consumer / win-naji | '+body+' |'
if summ: lines[summ[0]]='- Protection adjustment producer: '+summary
text='\n'.join(lines)+'\n'
if not now:
    assert text.count('## Now\n\n')==1
    text=text.replace('## Now\n\n','## Now\n\n- **'+label+' CURRENT:** '+body+'\n\n',1)
if not row:
    anchor='| Task | Owner | Current status |\n| --- | --- | --- |\n'
    assert text.count(anchor)==1
    text=text.replace(anchor,anchor+'| '+label+' | Root01a187fc source / P6 native consumer / win-naji | '+body+' |\n',1)
if not summ:
    assert text.count('## Summary for the user\n\n')==1
    text=text.replace('## Summary for the user\n\n','## Summary for the user\n\n- Protection adjustment producer: '+summary+'\n',1)
assert path.read_bytes()==prior
path.write_text(text,encoding='utf-8',newline='\n')
subprocess.run(['git','diff','--check'],cwd=WORK,check=True)
print('updated owned Now/row/summary')
