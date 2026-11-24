"""Claim the two prepared diagnostic baselines before launching either."""
from datetime import datetime, timezone
from pathlib import Path
import importlib.util,json
root=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');canon=Path('C:/Users/NSDAA/CRYPTO');coord=root/'.cache/market-data-recorder-20261124'
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value
guard=module('g',root/'.cache/p5-closure-20261123/checked_git_evidence.py');commit=module('c',canon/'_wf/codex-01a20b61/checked_commit.py')
base=guard.git(root,'rev-parse','HEAD');assert base=='d047ca69b4e35ca24fcdf8cd7e97eae08fb8cde8' and not guard.git(root,'status','--porcelain')
note=('- **P5-COST-BASELINE-X86-AND-ROUTER-20261124 / ROOT CLAIM:** Core clean released0a22/sourcebf87cae027d3209c3768a11c4f2ee5c2f62f1763/test765c5c38; only diagnostic observer changes, product/src/scripts still905a. Actual fullofficial staticdelta GREEN0/B1/Aempty/archivecfc85f7d and SAME integrated source review CLOSED0/e92f3758. Test lease returned toRoot; no Core/reviewer runtime. Root has prepared two clean detached exactbf87 snapshots/configs: DIAG-P5-COST-bf87ca-B on x86 and DIAG-P5-COST-bf87ca-NB on ONLY P5test3/.5. ROOT TECHNICAL ACK: run the SAME original consumer as unqualified current-product performance baselines, including actual concurrent router load BEFORE any performance source repair, per user20-item requirement. Existingconsumer is knownRED, so neither diagnostic implies phase/native acceptance; full authoritative gates remain required. Routerload observer is read-only trader@production/proc/cgroup metadata, no tests/files/RouterOS changes there; global load is not causal attribution and production cgroup is not whole-router CPU. Fixed6/max4 performance spans inclusive/nonadditive, original5s/6s/calls/asserts held; overhead NOT_ISOLATED. Native runner owns P5test3 resources/cleanup; no otherphase target borrowing or waiting. X86 host-observation180s after actualpytest marker predeclared before run; expiry preserves exactownedlogs and uses frozenofficialGate._kill only ownCID, INFRA/unqualified. Native timeout/retirement stays officialGate. No product repair until actual cost/result.\n\n')
row='| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / win-naji | Coreobserver released0a22/sourcebf87/test765c; fullPG0 B1/Aempty/cfc85 +SAMEC0/e92f. Two exactclean frozen DIAGbaselines prepared: x86B and P5test3NB with readonly router-load observations, before any sourceperformancefix. Originalconsumer knownRED905a/8695; actualcost UNKNOWN until runs. No5s/6s change or phasecredit; normalcover/emergency/FULLmoney/fullgates/all18OPEN. |'
def update(repo):
 p=repo/'docs/HANDOFF.md';raw=p.read_bytes();text=raw.decode('utf-8');assert '**P5-COST-BASELINE-X86-AND-ROUTER-20261124 /' not in text
 text=text.replace('# HANDOFF: current work\n\n','# HANDOFF: current work\n\n'+note,1)
 lines=text.splitlines(keepends=True);ids=[i for i,line in enumerate(lines) if line.startswith('| P5-FILL-PROTECTION-20261124 |')];assert len(ids)==1;lines[ids[0]]=row+'\n'
 assert p.read_bytes()==raw;p.write_text(''.join(lines),encoding='utf-8',newline='\n')
update(root);commit.pipeline(root,'docs: claim exact x86 and router protection cost baselines',['docs/HANDOFF.md'],'HEAD:claude/p5-path-merge',guard.runner,expected_head=base);root_head=guard.git(root,'rev-parse','HEAD')
assert not guard.git(coord,'status','--porcelain');guard.git(coord,'fetch','origin','main');guard.git(coord,'merge','--ff-only','origin/main');base=guard.git(coord,'rev-parse','HEAD')
update(coord);commit.pipeline(coord,'docs: share dedicated P5 cost baseline reservation',['docs/HANDOFF.md'],'HEAD:main',guard.runner,expected_head=base);main_head=guard.git(coord,'rev-parse','HEAD')
p=canon/'.cache/integration/p5-continuity-20261124/current-v7.json';state=json.loads(p.read_text(encoding='utf-8'))
state.update(p5_root_head=root_head,main_pointer_head=main_head,p5_cost_candidate='Core0a22/sourcebf87/test765c; actualPG0 B1/Aempty/cfc85 +SAMEC0e92f; leaseRoot, no sourceperfrepair',
 p5_financial_review='SAME integrated bf87 C0_SOURCE_ONLY/e92f3758; product/source905a unchanged; no runtime/phasecredit',
 root_cost_baselines={'head':'bf87cae027d3209c3768a11c4f2ee5c2f62f1763','x86_label':'DIAG-P5-COST-bf87ca-B','native_label':'DIAG-P5-COST-bf87ca-NB','native_target':'test3','state':'PREPARED_NOT_LAUNCHED','config_dir':str(canon/'.cache/integration/p5-continuity-20261124/writer-cost-baseline-configs'),'qualification':False},
 next='Run exactbf87 scalar cost diagnostics x86B and own native test3B with actual router load; archive/ownedcleanup, fix ONLY measured real cause; fullphasegates/review/merge/release/deploy/all18 OPEN',
 updated_utc=datetime.now(timezone.utc).isoformat(),phase_acceptance=False)
p.write_text(json.dumps(state,indent=2)+'\n',encoding='utf-8')
for name in ('claim_writer_cost_baselines_20261124.py','workflow_protection_cost_baseline.py','observe_router_load_for_measurement.py'):
 (canon/'.cache/p5-closure-20261123'/name).write_bytes((root/'.cache/p5-closure-20261123'/name).read_bytes())
print(json.dumps({'root_head':root_head,'main_pointer':main_head,'baseline_state':'PREPARED_NOT_LAUNCHED'}))
