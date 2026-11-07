from pathlib import Path
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-clock-bundle-v1'
BASE='611d334275eaeeee7e8d7d7e63ad7e33e8564a5e'
W=R/'.claude/worktrees/p5-native-paper-clock'
B='codex/p5-native-paper-clock'
pins={'src/trader/sys/service/paper_runtime.py':'8b6d1796efb1325c7f4502385a3819e4506c1e4d3dedf6dc66e1daf2b6139810','src/trader/risk/native_paper.py':'cf91e94b0f264c3e1790cb6b5b08ab0b943613180cbf04dad2e503d67650b6fe','src/trader/store/repos/paper.py':'e3c4d578e455218541dd3143b1eba2f74b65323de9be88d3911cde3d659bab57'}
for p,d in pins.items():
    assert hashlib.sha256(subprocess.check_output(['git','show',BASE+':'+p],cwd=R)).hexdigest()==d,p
if W.exists():
    assert (Q/'CLAIM_PREPARATION_REFUSAL.json').exists()
    assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()==BASE
    assert subprocess.check_output(['git','branch','--show-current'],cwd=W,text=True).strip()==B
    assert subprocess.check_output(['git','status','--porcelain'],cwd=W)==b''
else:
    assert subprocess.run(['git','show-ref','--verify','--quiet','refs/heads/'+B],cwd=R).returncode==1
    subprocess.run(['git','worktree','add','-b',B,str(W),BASE],cwd=R,check=True)
for p in ['src/trader/sys/service/paper_clock.py','tests/unit/service/test_paper_clock.py']:
    assert not (W/p).exists()
claim='CLAIM BEFORE TRACKED SOURCE Root01a187fc / win-naji: exact UID611d334275eaeeee7e8d7d7e63ad7e33e8564a5e actual owner metadata/start-observation API dependency, SourceWIP/OPEN2/native60UNRUN retained. Own ONLY NEW sys/service/paper_clock.py +NEW WHOLE test_paper_clock.py on codex/p5-native-paper-clock, temporary review worktree; canonical original cache/memory only. Effective P5a370c679 E17 genuine PAPER public clock prerequisite, AM5 no CEX write/key/vault/root authority. Original same observed runtime result/backend/Writer/Clock/controller/provider/cell/client/_handler and one binding; guarded stable interfaces, original inherited algorithm, actual retained probe/session close witnesses and quiesce before borrowed runtime/Store/transport retirement. Cache prototype unqualified remains historical until current tracked source/real-owner controls qualified. No pool/estimator/history copy or S9/config/fee/factory/native/fullphase acceptance. Next actual source/type/causal controls; no native/Docker quietTRAIN6F.'
for tree in [W,R]:
    assert subprocess.check_output(['git','status','--porcelain'],cwd=tree)==b''
    p=tree/'docs/HANDOFF.md'
    old=p.read_bytes()
    lines=old.decode('utf-8').splitlines()
    now='- **ROOT native PAPER clock supplier CURRENT:** '+claim
    indexes=[i for i,x in enumerate(lines) if x.startswith('- **ROOT native PAPER clock supplier CURRENT:')]
    assert len(indexes)<=1
    if indexes:
        lines[indexes[0]]=now
    else:
        idx=next(i for i,x in enumerate(lines) if x.startswith('## Now'))
        lines.insert(idx+2,now)
    row='| Native PAPER public clock supplier | Root01a187fc / UID PAPER consumer / win-naji | '+claim+' |'
    indexes=[i for i,x in enumerate(lines) if x.startswith('| Native PAPER public clock supplier |')]
    assert len(indexes)<=1
    if indexes:
        lines[indexes[0]]=row
    else:
        candidates=[i for i,x in enumerate(lines) if x.startswith(('| P5 E13/E17 native reconciliation runtime |','| E13/E17 native reconciliation runtime |'))]
        assert len(candidates)==1,candidates
        idx=candidates[0]
        lines.insert(idx+1,row)
    if tree==R:
        idx=next(i for i,x in enumerate(lines) if x.startswith('## Now'))
        lines.insert(idx+2,'ANSWER 2026-11-07 16:03 UTC TO CLAUDE/UID: Actual611d owner checkpoint RECEIVED and exact runtime8b6d/native_papercf91/Storee3c4 SHA pins verified; Root claims disjoint PAPER clock new2file source branch from that same head. UID retains existing producer files/reviewOPEN2/new60UNRUN, continues remaining prerequisites. Root original algorithms+same observed startup/lifetime/retained operation/session witnesses, no fake LIVE alias or fullfactory claim. Current F gate quietRoot0/no per-head ACK unchanged.')
    assert p.read_bytes()==old
    p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
    for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md'],['git','commit','-m','docs: claim tracked native PAPER clock supplier from actual owner'],['git','push','-u','origin',B] if tree==W else ['git','push','origin','main']]:
        subprocess.run(args,cwd=tree,check=True)
    h=subprocess.check_output(['git','rev-parse','HEAD'],cwd=tree,text=True).strip()
    if tree==W:
        (Q/'TRACKED_SOURCE_CLAIM.json').write_text(json.dumps({'base':BASE,'claim_head':h,'branch':B,'worktree':str(W),'input_pins':pins,'claim':claim},indent=2)+'\n',encoding='utf-8')
    print(str(tree),h)
