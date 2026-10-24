"""Seal the completed four-selector native repair run; no new execution."""
import hashlib
import json
from pathlib import Path

ROOT=Path('C:/Users/NSDAA/CRYPTO')
CACHE=ROOT/'.cache/continuation-20261024'
HERE=Path(__file__).parent
ARCHIVE=CACHE/'linux-archives/P4-REPAIR13-6D8'
RUN=ARCHIVE/'P4-PACKAGE13-NATIVE-R2'
FIRST=ARCHIVE/'P4-PACKAGE13-NATIVE'
def load(path): return json.loads(path.read_text(encoding='utf-8'))
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
ready=load(HERE/'repair-ready.json')
result=load(RUN/'result.json')
initial=load(FIRST/'result.json')
raw=(RUN/'run.log').read_text(encoding='utf-8')
native=json.loads(next(l.removeprefix('LINUX-GATE-RESULT ') for l in raw.splitlines() if l.startswith('LINUX-GATE-RESULT ')))
report=native['steps']['pytest-B']['report']
selection=load(RUN/'selection.json')
assert selection['command'][-4:]==ready['native_selection']['selectors']
assert report=={'exit_status':0,'outcomes':{'passed':4},'deselected':0,'failures':[],'skips':{}}
assert result['exit']==0 and result['source_unchanged'] is True
assert result['head']=='6d8ed76a85e13ef929e2555a122c38b305b0094e'
assert result['log_sha256']==sha(RUN/'run.log')=='a77fff6c54a8d6fecd43af324b0259cd64cc13943e3c3652fcd07f3c8a9bbbbd'
assert native['steps']['snapshot']['files']==1279 and native['steps']['snapshot']['skipped']==0
assert native['machine']=='x86_64' and native['python']=='3.14.8'
assert initial['exit']==1 and initial['source_unchanged'] is True
assert sha(FIRST/'run.log')==initial['log_sha256']=='8e5650eb31c6f7f409bb128fd0dd9f134680bcc84b2469c35bace9e35c7152f7'
assert 'PermissionError' in (FIRST/'run.log').read_text(encoding='utf-8')
assert all(sha(ARCHIVE/'source'/p)==h for p,h in ready['owned_pins'].items())
outcome={
 'status':'FOCUSED_NATIVE_FOUR_GREEN_TWO_A70_CAUSES_REPAIRED',
 'source_head':result['head'],'source_files':1279,'source_unchanged':True,
 'owned_source_pins':ready['owned_pins'],
 'repair_source_static_receipt':{'path':str(HERE/'repair-ready.json'),'sha256':sha(HERE/'repair-ready.json')},
 'native_run':{'label':'P4-PACKAGE13-NATIVE-R2','exit':0,'passed':4,'failed':0,'skipped':0,'deselected':0,
   'pytest_reported_seconds':1.68,'Python':native['python'],'machine':native['machine'],
   'selectors':ready['native_selection']['selectors'],
   'raw_log':{'path':str(RUN/'run.log'),'sha256':sha(RUN/'run.log')},
   'result':{'path':str(RUN/'result.json'),'sha256':sha(RUN/'result.json')},
   'native_report':report},
 'preserved_initial_attempt':{'label':'P4-PACKAGE13-NATIVE','exit':1,'kind':'SANDBOX_INFRA_BEFORE_NATIVE_TEST_EXECUTION',
   'reason':'linux_gate.ensure_image could not write its sandbox AppData Temp Dockerfile; no pytest or native image build occurred.',
   'actual_tests':0,'source_unchanged':True,'raw_log_sha256':initial['log_sha256'],'original_result_unchanged':True},
 'interpretation':'The2 original A70 newfailures are repaired by exact raw input type registration and inert package marker/manifest append. Allfinancial producer/independent verifier calculation code and original frozen oracles unchanged. Four actual affected nativecases pass; no broader acceptance or newmutation credit.',
 'separate_replay_source_review':'No concrete source defect found at risk_replaya2af76d7: V1 singlecaptureguard/other19definitions exact, optionalNone excludes preservelegacybytes, V2 restoration precedes actualevaluate/verify. This4-case run does NOT execute/accept the separate53 replay selections.',
 'origin_proof_limit':'Actual immutable fullsource manifest validation, native snapshot/editable install/cwd and preserved raw log; no fabricated explicit sys.modules trace.',
 'execution_scope':{'actual_changed_focused_test_cases':4,'extra_tests':0,'old1005campaign_replays':0,'Git_or_index_or_docs_actions':0},
 'phase_acceptance':False,'whole_gate_acceptance':False}
out=HERE/'native-four-verification.json'
out.write_text(json.dumps(outcome,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'path':str(out),'sha256':sha(out),'passed':4,'source_unchanged':True}))
