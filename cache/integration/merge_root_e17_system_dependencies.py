from pathlib import Path
import datetime
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p5-live-runtime-inputs'
Q=R/'.cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/runtime-composition-next/implementation-inputs/consumed-aggregate-v2/system-startup-consumer-v1'
Q.mkdir(parents=True, exist_ok=True)

def git(*args):
    return subprocess.check_output(['git', *args], cwd=W)

assert git('rev-parse','HEAD').decode().strip()=='47c96c5fd257a24994fadd90b8ee604410da88d2'
assert not git('status','--porcelain')
targets=[('source156','a6c0d527270d98b983d923428d8f2f475d058277'), ('system157','0d2ba8fdb1a79283925ce0dcfa0e47ea32318142')]
results=[]
for label, target in targets:
    before=git('rev-parse','HEAD').decode().strip()
    for name in ('AGENTS.md','docs/HANDOFF.md'):
        for role, rev in (('ours',before),('theirs',target)):
            (Q/f'{label}-{Path(name).name}-{role}.bin').write_bytes(git('show',rev+':'+name))
    run=subprocess.run(['git','merge','--no-ff','--no-commit',target],cwd=W,capture_output=True,encoding='utf-8')
    (Q/f'{label}-merge.log').write_text(run.stdout+run.stderr,encoding='utf-8')
    stages=git('ls-files','-u').decode('utf-8')
    (Q/f'{label}-stages.txt').write_text(stages,encoding='utf-8')
    conflicts={line.split('\t',1)[1] for line in stages.splitlines()}
    assert conflicts<={'AGENTS.md','docs/HANDOFF.md'}, sorted(conflicts)
    assert run.returncode in (0,1)
    for name in conflicts:
        for stage in (1,2,3):
            (Q/f'{label}-{Path(name).name}-stage{stage}.bin').write_bytes(git('show',f':{stage}:'+name))
    for name in ('AGENTS.md','docs/HANDOFF.md'):
        (W/name).write_bytes((R/name).read_bytes())
    p=W/'docs/HANDOFF.md'; raw=p.read_bytes(); s=raw.decode('utf-8').replace('\r\n','\n')
    stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
    note=f'ANSWER {stamp} TO CLAUDE/ROOT: Root SAME E17 consumer ordinary development dependency {label} exact{target} integrated into {before}; metadata conflict stages archived, current canonical shared rules/claim preserved. No producer-owned source changes, no product consumer patch yet or new native/gate/merge acceptance. Next exact samejournal/allactualsealedactor recovery before Source.start under existing Root two-node lease.\n'
    marker='## Now (current entries only)\n\n'; assert s.count(marker)==1
    s=s.replace(marker,marker+note+'\n',1)
    assert p.read_bytes()==raw
    p.write_text(s,encoding='utf-8',newline='\n')
    for args in [('diff','--check'),('add','--','AGENTS.md','docs/HANDOFF.md'),('commit','-m',f'merge: consume reviewed {label} development dependency for E17 startup'),('push','origin','codex/p5-live-runtime-inputs')]:
        subprocess.run(['git',*args],cwd=W,check=True)
    results.append({'label':label,'before':before,'target':target,'result':git('rev-parse','HEAD').decode().strip(),'conflicts':sorted(conflicts),'native':'UNRUN dependency integration only'})
    (Q/'DEPENDENCIES.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8')
    print(results[-1],flush=True)
