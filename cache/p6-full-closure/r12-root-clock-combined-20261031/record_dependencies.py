from pathlib import Path
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WORK=ROOT/'.claude/worktrees/wf_9d669769-6a3-9'
HERE=Path(__file__).resolve().parent
gh='C:/Program Files/GitHub CLI/gh.exe'
expected={49:'58f5bcec0fd67a0c96463b803474e097c99f2a01',66:'95b03f5cbd99db2883ce0072d067ad10f093d7c8',73:'55d5f5d4d0d71521c6d18aab4344348c596677e7'}
rows=[]
for number,merge in expected.items():
    raw=subprocess.check_output([gh,'pr','view',str(number),'--repo','prositesa/crypto','--json','number,state,isDraft,headRefOid,mergeCommit,mergedAt,url'],cwd=ROOT,encoding='utf-8')
    row=json.loads(raw)
    assert row['state']=='MERGED' and row['mergeCommit']['oid']==merge
    subprocess.run(['git','merge-base','--is-ancestor',merge,'HEAD'],cwd=WORK,check=True)
    rows.append(row)
receipt=dict(format='p6.phase5-current-dependency-credit.v3',verified_utc='2026-10-31T16:49Z',owner='ROOT01a187fc/win-naji',actual_GitHub_merges=rows,all_merge_ancestors_of_PR48=True,source_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=WORK,encoding='utf-8').strip(),qualification='Code imported and bounded source checks credited; no fullphase5/fullphase6 or actual SI7/SI9 deployment acceptance.',remaining='Actual crossphase operational approved charter/permission/export/DB sequence composition, including SI9 confirmedexport under Phase5 owner; actual factory/router acceptance. No SI5 or SI7 PR waiting claim.')
(HERE/'PHASE5-DEPENDENCIES.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
p=WORK/'docs/HANDOFF.md';before=p.read_bytes();lines=before.decode('utf-8').splitlines()
prefix='| P6 Phase5 authority producer dependencies |'
at=[i for i,x in enumerate(lines) if x.startswith(prefix)];assert len(at)==1
lines[at[0]]='| P6 Phase5 authority producer dependencies | ROOT integration / Claude85437152 Phase5 owner / win-naji | CREDITEDactualGitHubSI5PR49MERGED58f5/head4ea, SI7PR66MERGED95b03f5/head0b78, latestPR73MERGED55d5/head89e23; allthreeactualancestors ofPR48/75466a87d verified. SI7charter/permissionstore/mail/ledger code imported; originalRoot2126native2488 includedaffectedcharter/ledger/consent scopes. No stalePR66OPEN/DRAFT waitingclaim. StillOPEN actualcrossphaseoperationalcharter/permission/export/DBsequencecomposition+SI9confirmedexport andfactory/routeracceptance underPhase5owner; code merge orfocuspass isnotfull5/6acceptance. Keeporiginalfailures/receipts historical; no Phase5takeover/Gateedits. Evidence .cache/p6-full-closure/r12-root-clock-combined-20261031/PHASE5-DEPENDENCIES.json. |'
assert p.read_bytes()==before;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for argv in (['git','add','docs/HANDOFF.md'],['git','commit','-m','docs(p6): credit verified Phase5 dependency merges'],['git','push','origin','claude/p6-attestd-runkinds']):
    subprocess.run(argv,cwd=WORK,check=True)
print('Current SI5/SI7 merge credit recorded; operational dependency remains explicit.',flush=True)
