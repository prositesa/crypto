from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
B=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1'
P=B/'current-default-pregate-0ea-2584';N=B/'current-0ea-controls';assert not N.exists();N.mkdir()
sha=lambda b:hashlib.sha256(b).hexdigest()
pg=json.loads((P/'RESULT.json').read_text(encoding='utf-8'));assert pg['exit']==0 and pg['included_RAW_and_all_metadata_before_after_exact']
assert pg['head']=='0ea636689eaad8a26fc6a57eca8d7cab006243fe' and pg['git_metadata_count']==2584
selectors=[
'tests/unit/service/test_native_paper_financial_source.py::test_actual_unstarted_public_facts_cannot_become_financial_genesis',
'tests/unit/service/test_native_paper_financial_source.py::test_original_factory_refuses_replaced_constructor_before_donated_callback',
'tests/unit/service/test_native_paper_fresh_bootstrap.py::test_genuine_wire_fresh_flat_gr1_precedes_original_risk_and_seeds_one_pool',
'tests/unit/service/test_native_paper_economic_operation.py::test_defining_dispatch_metadata_refuses_replacement_before_consumer_import',
'tests/unit/service/test_native_paper_protection.py::test_protection_defining_declarations_complete_from_actual_cold_import',
'tests/unit/store/test_paper_protection_history.py::test_model_protect_fill_observation_decodes_without_pending_or_completion_data',
'tests/unit/store/test_paper_protection_history.py::test_historical_observation_rejects_one_wrong_coordinate_or_absent_fill_obligation',
'tests/hardening/h3/test_tripwire_mutations.py::test_m04_code_plus_its_grant_silences_the_scope_test_but_not_the_pin'
]
rows=[];total=0
for s in selectors:
    f,name=s.split('::');raw=(W/f).read_bytes();node=next(n for n in ast.parse(raw.decode('utf-8')).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name)
    count=1
    for dec in node.decorator_list:
        if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=='parametrize':
            assert ast.literal_eval(dec.args[0])!='request';count*=len(ast.literal_eval(dec.args[1]))
    total+=count;rows.append({'selector':s,'cases':count,'source_sha256':sha(raw),'ast_sha256':sha(ast.dump(node,include_attributes=False).encode())})
assert total==21,total
select=N/'NATIVE21_SELECTORS.json';select.write_text(json.dumps(selectors,indent=2)+'\n',encoding='utf-8')
proof={'head':pg['head'],'tree':pg['tree'],'pg_result_sha256':sha((P/'RESULT.json').read_bytes()),'selectors':rows,'cases':total,'excluded':'Unreached genuine history/prefix controls remain held for measured upstream HTTP/Hub fix; no4S0b/native5/39/20/fullH replay','status':'RELEASED_FIRST_CHANGED_FAILED_CONTROLS_ONLY','source_scope':'DIAGNOSTIC_NOT_FULL_PHASE_ACCEPTANCE','outer_sha256':'c50fae5415ba25ca38d6413ff3de7d04f50d4415c46e47a238fb89d5faac71be'}
(N/'NATIVE21_PREPARATION.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
h=R/'docs/HANDOFF.md';raw=h.read_bytes();txt=raw.decode('utf-8').replace('\r\n','\n');stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
note=f'ANSWER {stamp} TO ROOT: Current PRIMARY0ea defaultPG GREEN0/207 on exact2584metadata/2583public, result{proof["pg_result_sha256"]}; original failed2583count preflight retained, no PG/test ran in that failed attempt. Cause exact new historicalR5 test file; corrected count-only capturecf392/outerc50f source inverse verified, original3da9/845 unchanged. RELEASE ONE first changed/failed native21 via original845/router-pytest A on immutable0ea: ordered allocator4, original dispatch provenance5, cold imports5, new pure historical6, original failedH3one. All selectors literalAST/count validated; genuine history7th and prefix remain held on known HTTP/Hub failure, no repeatknownpasses. Temporary .3 only until original physical removal/sourceCLEAN, then RouteB HOLD restored. SoleRoot, no image/maintenance/RouterOS/.2/.4/.5 action.'
anchor='## Now (current entries only)\n';assert txt.count(anchor)==1;txt=txt.replace(anchor,anchor+'\n'+note+'\n',1);assert h.read_bytes()==raw;h.write_bytes(txt.encode('utf-8'))
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args):return subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=R,env=env,check=True,capture_output=True).stdout
assert not git('diff','--cached','--name-only');git('diff','--check','--','docs/HANDOFF.md');git('add','--','docs/HANDOFF.md');git('commit','-m','Release only current primary failed and new native controls');head=git('rev-parse','HEAD').decode().strip();git('push','origin','main');assert git('ls-remote','origin','refs/heads/main').decode().split()[0]==head
print(json.dumps({'main':head,'selectors':str(select),'cases':total,'pg_result_sha256':proof['pg_result_sha256']}))
