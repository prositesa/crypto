from pathlib import Path
import importlib.util,json
ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');CANON=Path('C:/Users/NSDAA/CRYPTO')
def load(name,path):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
g=load('static_union_result_git',ROOT/'.cache/p5-closure-20261123/checked_git_evidence.py');c=load('static_union_result_commit',CANON/'_wf/codex-01a20b61/checked_commit.py')
head=g.git(ROOT,'rev-parse','HEAD');assert head=='42f4ef4a2380ee73d932efedc0b7679f1ddf64e0' and not g.git(ROOT,'status','--porcelain')
area=CANON/'.cache/integration/p5-continuity-20261124/integrated-p5-current/PG-P5-OBSERVED-RETIRE-42f4ef'
pg=json.loads((area/'result.json').read_text());archive=json.loads((area/'archive.json').read_text());assert pg['head']==head and pg['exit']==0 and json.loads((area/'cleanup.json').read_text())['removed']
assert archive['sha256']=='4c50ca3baa4e65d359208a03c96663ddd98d566c1dfbc93897cbb819b2da8e81'
result='Actual clean ordinary combined42f4ef integrates Store7bca plus Runtimebd1, exact seven-path equation vs984f and all other non-doc bytes held; both author leases returned. Full official frozen static GREEN0/18affectedB/22A, archive4c50ca3b, owned frozen removed. Same integrated review is in progress; current combined causal test, four genuine NEW/reuse/foreign/rollback controls and original delayed-fill x86/test3 with actual load are NEXT, no current runtime result yet. Existing RetainedJob physical reap now precedes original error; full Protection/Source/loan/Store joins and error identity remain. Strict new ledger comes from actual postSync graph; own-FULL guard evaluated once; job cache clears in finally. Pytest Group fixture uses actual group.message contract. Old native6.715357254s before Guard/unchanged5s RED830ecb86, old causal REDb713, standalone7bca controls INFRAfe50/no summary and A66INFRA76c49c6f remain preserved and unqualified. No horizon or phase acceptance claimed. All18/wholeB/A/native/mutations/final review/verified merge/release/deploy OPEN.'
p=ROOT/'docs/HANDOFF.md';raw=p.read_bytes();rows=raw.decode().splitlines(keepends=True)
changes={
'- **P5-FUNCTIONAL-SUBMIT-ACTION-BUDGET-':'- **P5-FUNCTIONAL-SUBMIT-ACTION-BUDGET-20261125:** Separate prepare/submit functional budget fixed; actual PRIMARY ACK/TRADE reached on984f. '+result+'\n',
'- **P5-VERIFIED-SOURCE-UNION-':'- **P5-VERIFIED-SOURCE-UNION-20261125:** '+result+'\n',
'- **P5-PR216-CURRENT-MAIN-DOC-UNION-':'- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** DraftPR216 WIP; previous main merge had documentation conflicts only, raw stages preserved. '+result+'\n',
'- **P5-SYSTEM-SOURCE-REUSE-CURRENT-':'- **P5-SYSTEM-SOURCE-REUSE-CURRENT-20261124:** Earlier three real reuse/race controls and one changed error control GREEN remain valid on their own source; new observed-source lane is distinct. '+result+'\n',
'- **Current P5 source:**':'- **Current P5 source:** '+result+'\n',
'| Phase5 full closure |':'| Phase5 full closure | Root Codex01a20925 / win-naji | '+result+' |\n',
'| P5-FILL-PROTECTION-20261124 |':'| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / win-naji | '+result+' |\n',
'| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |':'| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / win-naji; Core returned | Actual sourcebd1/release3f6 integrated42f4; author static/archive541510de held. '+result+' |\n',
'| P5-JOURNAL-OWN-FULL-LATENCY-CACHE |':'| P5-JOURNAL-OWN-FULL-LATENCY-CACHE | Root Codex01a20925 / win-naji; SourceReuse returned | Actual source7bca/release3732 integrated42f4; author static/archive001bc7bc held. '+result+' |\n'}
for prefix,line in changes.items():
    index,=[i for i,row in enumerate(rows) if row.startswith(prefix)];rows[index]=line
assert p.read_bytes()==raw;p.write_text(''.join(rows),newline='\n')
p=ROOT/'docs/evidence/phase-5/report.md';raw=p.read_bytes();rows=raw.decode().splitlines(keepends=True);index,=[i for i,row in enumerate(rows) if row.startswith('Current checkpoint (2026-11-24):')];rows[index]='Current checkpoint (2026-11-24): Phase5 OPEN/all18 unaccepted. '+result+'\n';assert p.read_bytes()==raw;p.write_text(''.join(rows),newline='\n')
c.pipeline(ROOT,'docs: record current combined P5 static result and changed-control debt',['docs/HANDOFF.md','docs/evidence/phase-5/report.md'],'HEAD:claude/p5-path-merge',g.runner,expected_head=head)
new=g.git(ROOT,'rev-parse','HEAD');assert not g.git(ROOT,'diff','--name-only',head,new,'--','.',':(exclude)docs/**')
p=CANON/'.cache/integration/p5-continuity-20261124/current-v7.json';v=json.loads(p.read_text());v.update(p5_root_head=new,p5_combined_static={'head':head,'exit':0,'affected_B':18,'required_A':22,'archive_sha256':archive['sha256'],'frozen_removed':True},next='Changed combined causal+NEW4 controls, then original delayed-fill x86/test3/load. Whole phase acceptance OPEN.');p.write_text(json.dumps(v,indent=2)+'\n')
print(json.dumps({'root':new,'source':head,'static_exit':0,'phase_acceptance':False}))
