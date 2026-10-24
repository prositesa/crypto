from pathlib import Path
from dataclasses import asdict
import hashlib
import json
import platform
import subprocess
import sys

root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/codex-phase4-integration'
base=root/'.cache/continuation-20261024'
archive=base/'linux-archives/P4-CLOSE-97E'
out=base/'phase4-acceptance-97e'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def pinned(p,digest):
 assert sha(p)==digest,str(p)
 return json.loads(p.read_text(encoding='utf-8'))
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree,text=True,encoding='utf-8').strip()
manifest=pinned(archive/'manifest.json','5992d00f3390c82410b767a27d87c12caa97ed539e61d645153915de0b85afe3')
tested='97e636807182ccfc19058232b848c98509e4faf6'
assert manifest['head']==tested and len(manifest['files'])==1279
peer_path=base/'final-integrated-batch-review/97e6368071/mv14-final-eligibility-review.json'
peer_sha='7e77004bd95498263ed779804771a6ea80372c1805c2ed463a975ee3b2de90a7'
peer=pinned(peer_path,peer_sha)
assert peer.get('findings',peer.get('issues'))==[]
candidate_sha='d7dde517f5e104ff52868cb0a7dd2dc2ae9cc87fd3a8bf3c6924499ee942b535'
assert candidate_sha in json.dumps(peer)
proofs={
 'gate_pair':(archive/'sequential-final-pair/pair-verified.json','2fa786ca9f3937752c969ff1bebc5480aad7214720e9735dc86b8f375f7f14c4'),
 'properties40':(base/'thorough-A70-diagnosis/thorough40-final-evidence.json','2cafb852a5756aa98a5ba38eae93f69d740f89b8876670087435187a47ccf48f'),
 'H4_source_binding':(base/'h4-execution/acceptance/source-bound-obligations-final-97e.json','7a64518b99e48d14aadf35b97f63f62a1729914cb3883802af428122a4d96814'),
 'ARM_applicability':(base/'final-integrated-batch-review/dddaf3b505/arm64-applicability-97e/review.json','5a239c4c84240fe2f470d50e5fc09c7007a9f2ae5aa5f46d2673a78b024c91c0'),
 'independent_evidence_batch':(base/'final-integrated-batch-review/97e6368071/handoff-evidence-review.json','5f1a624c00a95595eb1ca71050c6493a9cce0ac3af6ff7a8485618b766ac10e2'),
}
for p,digest in proofs.values():pinned(p,digest)
assert git('branch','--show-current')=='codex/phase4-integration'
assert git('rev-parse','HEAD')=='3bc1572ba05ef020090270cdf0a56e8a3e15bf76'
assert git('rev-parse','MERGE_HEAD')=='ad9cf22be8dd7f9da2bd3b99d78d613756e2eb49'
assert not git('diff','--name-only','--diff-filter=U')
allowed={'docs/HANDOFF.md','docs/spec/readme-answers.md','docs/evidence/phase-4/report.md'}
assert set(git('ls-files').splitlines())==set(manifest['files'])
for name,digest in manifest['files'].items():
 if name not in allowed:assert sha(tree/name)==digest,name
report=tree/'docs/evidence/phase-4/report.md'
assert sha(report)==candidate_sha
for label,digest in [('P4-CLOSE-V1','f5a687e0710bd6422819ed6aa5cd0a1f05b0041e04e3a791d2707bf3ea9d0a1c'),('P4-CLOSE-V2','56b6f71b97352c9503b2b9f268ebf8eca802849ec15e6a4493684ca050591433')]:
 result=json.loads((archive/f'gate-{label}-result.json').read_text(encoding='utf-8'))
 assert result['exit']==0 and result['source_unchanged'] is True and result['head']==tested
 assert result['log_sha256']==sha(archive/f'gate-{label}.log')==digest
 summary=json.loads((archive/f'source/.cache/linux-gate/{label}/run-0001/summary.json').read_text(encoding='utf-8'))
 assert summary['verdict']=='GREEN' and summary['findings']==[]
 assert summary['counts']=={leg:{'collect':3,'failed':5,'passed':33493,'skipped':115} for leg in ['pytest-A','pytest-B']}
assert 'responsible assistant merges' in (tree/'AGENTS.md').read_text(encoding='utf-8')
# The literal published API is evaluated only after all saved proof/review conditions above.
# The global laptop Python lacks project pydantic; that attempt reached no API evaluation.
# Use the same locked native Linux runtime, without another test/gate execution.
failure=out/'initial-host-api-import-failure.json'
if not failure.exists():
 with failure.open('x',encoding='utf-8') as f:json.dump({'tool_chunk':'73ada9','exit':1,'observed_error':'ModuleNotFoundError: No module named pydantic','api_evaluated':False,'phase_acceptance':False,'raw_transcript_not_copied':True},f,indent=2)
script='''import json, platform
from dataclasses import asdict
from trader.config.phase_gate import evaluate_phase_exit, exit_names
inputs={name:True for name in ('invariants_green','property_cases','regression_green','docs_updated','user_approval')}
assert tuple(inputs)==exit_names(4) and all(type(value) is bool for value in inputs.values())
verdict=asdict(evaluate_phase_exit(4,inputs))
assert verdict=={'phase':4,'passed':True,'missing':(),'failed':(),'unexpected':()}
print('PHASE4_EXIT_RESULT '+json.dumps({'inputs':inputs,'verdict':verdict,'runtime':{'python':platform.python_version(),'system':platform.system(),'machine':platform.machine()}}),flush=True)
'''
command=[sys.executable,'-I',str(archive/'source/scripts/linux_gate.py'),'run','--','python','-c',script]
native=subprocess.run(command,cwd=archive/'source',stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
log=out/'api-native-run.log'
with log.open('xb') as f:f.write(native.stdout)
assert native.returncode==0,native.stdout.decode('utf-8',errors='replace')[-3000:]
rows=[line.removeprefix('PHASE4_EXIT_RESULT ') for line in native.stdout.decode('utf-8').splitlines() if line.startswith('PHASE4_EXIT_RESULT ')]
assert len(rows)==1,native.stdout.decode('utf-8')[-3000:]
observed=json.loads(rows[0]);inputs=observed['inputs'];verdict=observed['verdict']
assert verdict=={'phase':4,'passed':True,'missing':[],'failed':[],'unexpected':[]}
assert observed['runtime']['system']=='Linux' and observed['runtime']['python']=='3.14.8'
for name,digest in manifest['files'].items():assert sha(archive/'source'/name)==digest,name
record={
 'tested_head':tested,'native_archive_sha256':manifest['archive_sha256'],
 'api':'trader.config.phase_gate.evaluate_phase_exit(4, results)',
 'actual_inputs':inputs,'actual_verdict':verdict,
 'pure_api_runtime':observed['runtime'],'literal_api_log_sha256':sha(log),
 'candidate_report_sha256':candidate_sha,'final_report_review_sha256':peer_sha,
 'evidence':{name:{'path':str(p),'sha256':digest} for name,(p,digest) in proofs.items()},
 'user_approval_basis':'Existing explicit phase4 close/publish instruction and responsible-agent merge authorization, recorded in AGENTS PR workflow and existing readme-answers.',
 'recorded_decision_sha256':sha(tree/'docs/spec/readme-answers.md'),
 'native_known_debt_per_leg':{'failed':5,'collect':3,'skipped':115,'new_findings':0},
 'new_test_runs_by_publication':0,'new_mutation_credit':0,
 'runtime_database_written':False,'LIVE_unlock':False,
}
api=out/'phase-exit.json'
with api.open('x',encoding='utf-8') as f:json.dump(record,f,indent=2)
assert json.loads(api.read_text(encoding='utf-8'))['actual_verdict']['passed'] is True
# Approved metadata-only transition, performed AFTER the actual saved API verdict.
before=report.read_text(encoding='utf-8')
old='**Required native verification is complete; formal acceptance awaits the final evidence review.**'
new='**Phase 4 is CLOSED: required native verification and final evidence review passed.**'
assert before.count(old)==1
after=before.replace(old,new,1).replace('This candidate does not turn a pending review into acceptance.','The actual passing pure phase-exit verdict is saved with the final acceptance evidence.',1)
assert report.read_text(encoding='utf-8')==before
report.write_text(after,encoding='utf-8',newline='\n')
p=tree/'docs/HANDOFF.md';before=p.read_text(encoding='utf-8')
block=f'''
- 2026-10-24, Codex01a16a93 ROOT / win-naji: Phase4 FORMAL EXIT PASSED on tested97e.
  Independent final evidence5f1a624c and report/source eligibility7e77004b CLOSED findings[].
  Literal evaluate_phase_exit(4, results) executed after completepair/40stats/qualifiedH4/ARM/
  report: actual5nativeboolsTRUE, passedTRUE, missing/failed/unexpected empty. SavedactualAPI
  .cache/continuation-20261024/phase4-acceptance-97e/phase-exit.json SHA{sha(api)}.
  Approved mechanical report/Now transition performed onlyAFTER that saved verdict. No product/
  tests/locks/gates changed;1276otherentries exact97e, no replays/newkillcredit/runtimeDB/LIVEunlock.
  Publication commit/push and expectedHEAD ready+agentmergePR9 are NEXT underexistinguserauth;
  then syncmain and SAMEPR10 acceptedmainintegration/finalcombinedgate. PR13/14/15 are separate
  Phases5/6prep and remain genuinelyOPEN; no laterphase acceptance from thisPhase4verdict.
'''
marker=next(x for x in before.splitlines() if x.startswith('## Now ('))+'\n'
after=before.replace(marker,marker+block,1)
first=next(x for x in after.splitlines() if x.startswith('- 2026-10-24'))
after=after.replace(first,'- 2026-10-24، سُجل قبول المرحلة الرابعة PASS بعد البوابتين والخصائص40 والمراجعتين المستقلتين؛ التقرير مغلق، ونشره ودمجPR9 يجريان الآن بالتفويض الموجود. الخامسة والسادسة مستمرتان، ولا إعادة للأدلة المقبولة.',1)
prefix='| Coherent phase4/venue integration review |'
oldrow=next(x for x in after.splitlines() if x.startswith(prefix))
after=after.replace(oldrow,'| Coherent phase4/venue integration review | win-naji; Codex01a16a93 ROOT; PR9 | Phase4 formalEXIT PASS; both97e gates GREEN,40properties complete, finaltwopeers clean. Publication/expectedHEAD agentmerge executing next; no laterphase/LIVE claim. |',1)
assert p.read_text(encoding='utf-8')==before
p.write_text(after,encoding='utf-8',newline='\n')
subprocess.run(['git','-c','core.fsmonitor=false','add','--',*sorted(allowed)],cwd=tree,check=True)
assert set(git('diff','--cached','--name-only').splitlines())==allowed
subprocess.run(['git','-c','core.fsmonitor=false','diff','--cached','--check'],cwd=tree,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: close phase 4 with source-bound native acceptance'],cwd=tree,check=True)
head=git('rev-parse','HEAD')
assert set(git('diff','--name-only',tested,head).splitlines())==allowed
for name,digest in manifest['files'].items():
 if name not in allowed:assert sha(tree/name)==digest,name
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','codex/phase4-integration'],cwd=tree,check=True)
publication={'accepted_PR_head':head,'phase_exit_sha256':sha(api),'report_sha256':sha(report),'docs_only_delta':sorted(allowed),'other1276_entries_exact97e':True,'merge_to_main':'NEXT_NOT_YET','actual_verdict':verdict}
with (out/'publication-commit.json').open('x',encoding='utf-8') as f:json.dump(publication,f,indent=2)
print(json.dumps(publication),flush=True)
