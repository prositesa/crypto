from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';out=base/'handoff-policy-main-receipt'
main='0d8f68d6e628ebb01eb3db890d1b0097cbca88b6'
docs={'AGENTS.md','docs/HANDOFF.md','docs/spec/readme-answers.md'}
jobs=[('kimi-p6-chatgpt','7083411d10ebddb87d3f0c1284237104bc56bdb0'),('codex-p5-e0-guardrails','1b1de34cb33b1271c7e53dedfa0841cb99e93599'),('codex-kr6-public-foundation','b3dd4a80aba49f4da64a8138f1d7149b4fb779fa'),('codex-p5-e1-vocabulary','3be56eda54c62cc3a90812a30c26febeeb8900ca')]
def run(tree,*args,check=True):return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=tree,check=check,capture_output=True)
def git(tree,*args):return run(tree,*args).stdout.decode('utf-8').strip()
def treepins(tree,ref):
    entries={}
    for row in run(tree,'ls-tree','-rz',ref).stdout.split(b'\0'):
        if row:
            metadata,name=row.split(b'\t',1);entries[name.decode('utf-8')]=metadata.decode('ascii')
    return entries
assert not out.exists();out.mkdir()
assert git(root,'rev-parse','origin/main')==main
current=run(root,'show',main+':docs/HANDOFF.md').stdout
allreceipts=[]
for name,expected in jobs:
    tree=root/'.claude/worktrees'/name;folder=out/name;folder.mkdir()
    before=git(tree,'rev-parse','HEAD');assert before==expected,(name,before)
    assert not git(tree,'status','--porcelain'),name
    pins=treepins(tree,'HEAD')
    hand=tree/'docs/HANDOFF.md';(folder/'HANDOFF.before.md').write_bytes(hand.read_bytes())
    branch=git(tree,'branch','--show-current')
    done=run(tree,'merge','--no-edit',main,check=False)
    (folder/'merge.log').write_bytes(done.stdout+done.stderr)
    if done.returncode:
        conflicts=set(git(tree,'diff','--name-only','--diff-filter=U').splitlines())
        assert conflicts=={'docs/HANDOFF.md'},(name,conflicts)
        (folder/'HANDOFF.conflicted.md').write_bytes(hand.read_bytes())
        hand.write_bytes(current)
        run(tree,'add','--','docs/HANDOFF.md')
        run(tree,'commit','--no-edit')
    after=git(tree,'rev-parse','HEAD');post=treepins(tree,'HEAD')
    non_docs_before={k:v for k,v in pins.items() if k not in docs}
    non_docs_after={k:v for k,v in post.items() if k not in docs}
    assert non_docs_before==non_docs_after,(name,'source tree changed')
    assert (tree/'AGENTS.md').read_bytes()==run(root,'show',main+':AGENTS.md').stdout
    assert (tree/'docs/spec/readme-answers.md').read_bytes()==run(root,'show',main+':docs/spec/readme-answers.md').stdout
    run(tree,'push','origin',branch)
    receipt={'branch':branch,'before':before,'after':after,'policy_main':main,'non_doc_entries_unchanged':len(non_docs_before),'prior_Handoff_saved_in_Git_parent_and_cache':True,'native_replays':0}
    (folder/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n');allreceipts.append(receipt)
    print(json.dumps(receipt),flush=True)
(out/'receipt.json').write_text(json.dumps(allreceipts,indent=2),encoding='utf-8',newline='\n')
