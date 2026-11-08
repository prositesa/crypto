from __future__ import annotations
import ast,hashlib,json
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
raw=W/'.cache/linux-gate/ROOT-RECON-PHYSICAL-SCHEMA13-ARM/run-0001/router-pytest-A.log'
payload=raw.read_bytes()
lines=payload.decode('utf-8').splitlines()
report=json.loads(next(line.split('LINUX-GATE-RESULT ',1)[1] for line in reversed(lines) if line.startswith('LINUX-GATE-RESULT ')))
assert report['complete'] is True
assert report['steps']['pytest-A']['report']['outcomes']=={'failed':2,'passed':11}
assert 'tests/unit/service/test_native_system_query_receiver.py:1577: AssertionError' in lines
assert any('RuntimeError: declared B2 physical rollback' in line for line in lines)
assert any('AuditWriteError: native FULL reconciliation Store did not commit' in line for line in lines)
nodes=[]
for path,names in (
    ('src/trader/risk/durable_repository.py',{'publish'}),
    ('src/trader_domain/risk_ports.py',{'AuditWriteError'}),
    ('src/trader/sys/service/recon_runtime.py',{'retire_pass','_complete_native_algo_publication','publish_pass','quiesce','_check'}),
    ('src/trader/sys/service/runtime_inputs.py',{'_quiesce'}),
):
    text=(W/path).read_text(encoding='utf-8')
    tree=ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and node.name in names:
            if path.endswith('durable_repository.py') and node.name=='publish' and node.lineno!=507: continue
            nodes.append({'path':path,'node':node.name,'line':node.lineno,'AST_sha256':hashlib.sha256(ast.dump(node,include_attributes=False).encode('utf-8')).hexdigest()})
packet={'grade':'ACTUAL_NATIVE13_CLEAN_RED2_SCHEMA11PASS_CAUSAL_SOURCE_TRACE_TEST_REMEDY_PROPOSAL','carrier':'9c8975dc40210aeaac87cf1b3709fd6758f63dd1','product':'7f08ec0b009b7b2c4f02d80a7cce7e3b94af3beb','raw_path':str(raw),'raw_sha256':hashlib.sha256(payload).hexdigest(),'outcomes':{'failed':2,'passed':11},'actual_seconds':207.36,'nodes':nodes,'rollback':{'first_fault':'actual monitored original _trade_fill_close_checkpoint_pending enters; RuntimeError declared B2 physical rollback test1487','existing_original_wrapper':'NativeReconOutcomeStore.publish catches Exception and wraps AuditWriteError from that exact original cause; AuditWriteError inherits Exception, not RuntimeError','invalid_test_oracle':'test1500 expects RuntimeError+raw sentinel message, so actual outer AuditWriteError escapes; original postfault SQL/financial/Cover rollback assertions were unexecuted','cleanup':'Source.quiesce1530/1555 rethrows actual retained completion error; RuntimeInputs1819 reports exactly that retained error in ExceptionGroup. Current finally fails to authenticate this expected debt, masking original raises mismatch. No retained failure may be cleared.'},'postcommit_cancel':{'actual_progress_before_failure':'real separate Writer observed COMMIT while original Coverlock held; observer cancelled, SAME shielded completion finishes; original CLOSED/quantity/first/deadline/pending B2 reference assertions passed before1577','invalid_test_oracle':'test1577 expects source._physical_pass None after logical observer already retired before the retained worker was released','existing_original_lifetime':'retire_pass4126 intentionally clears logical refs and only clears physical lease if finalized+installed+completiondone+jobscollected ALREADY true; cancellation invokes it while held completion pending. Completion later installs/retires real Cover+lock but never erases _observation_failed/retained lease. _check733 refuses READ_UNCONFIRMED. Physical quiescence is distinct from erasing observer debt.'},'TEST_ONLY_exact_delta':{'node':'test_actual_source_system_trade_fill_close_physical_custody whole existing test only; required imports/one same-fix lesson/HF','rollback':'retain original sentinel exception identity before callback; raises AuditWriteError exact wrapper message and __cause__ is sentinel; all existing SQL/financial/no-CLOSED/reduced0/observation_failed assertions unchanged. In finally authenticate exact retained ExceptionGroup message and sole leaf identity==observed AuditWriteError while preserving original owner/reap/close finally','cancel':'capture actual source._physical_pass identity at real postCOMMIT hold; after SAME completion assert lease unchanged, actual receipt/finalized/installed and installed.task==completion; completiondone/notcancelled and sticky READ_UNCONFIRMED. Keep common SQL/economic/lock/registry/jobs oracles; keep original NONE path physical_pass None','not_allowed':'no Source/Store/RuntimeInputs/Domain/retirement change, no debtclear/broad exception acceptance/no NONE or schema11 replay'},'native':'Only failed2 next after source/static/currentPG qualification/Root resource; schema11 and NONE1 current actualPASS retained. Historical preflight paused.'}
(Q/'PHYSICAL2_CAUSE_PROPOSAL.json').write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'artifact':'PHYSICAL2_CAUSE_PROPOSAL.json','sha256':hashlib.sha256((Q/'PHYSICAL2_CAUSE_PROPOSAL.json').read_bytes()).hexdigest(),'outcomes':packet['outcomes'],'native_original_raw_sha256':packet['raw_sha256'],'product_edits':False},indent=2))
