"""Independent narrow read of two residual fixes; no test/project execution."""
from pathlib import Path
import ast
import hashlib
import json

BASE=Path('C:/Users/NSDAA/CRYPTO')
HERE=Path(__file__).resolve().parent
R2=HERE.parent/'api-r2/source'
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
read=lambda path:json.loads(path.read_bytes())
assert sha(HERE/'receipt.json')=='35abe63d8b6f047bb767325d7107f63874deb9602faa05640190cf91bf319edb'
receipt=read(HERE/'receipt.json')
archive=Path(receipt['source_archive'])
source=archive/'source'
assert sha(archive/'manifest.json')==receipt['source_manifest_sha256']
assert sha(archive/'source.zip')==receipt['archive_sha256']
manifest=read(archive/'manifest.json')
assert manifest['head']==receipt['source_head']=='68e37884d9298a434243b7830e1d3ba1d82850c2'
assert len(manifest['files'])==receipt['full_source_files']==1260
assert len(receipt['pins'])==13
assert all(sha(source/path)==digest==manifest['files'][path] for path,digest in receipt['pins'].items())


def defs(path):
    found={}
    def walk(body,prefix=''):
        for node in body:
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
                found[prefix+node.name]=node
            elif isinstance(node,ast.ClassDef):
                walk(node.body,prefix+node.name+'.')
    walk(ast.parse(path.read_text()).body)
    return found


changes={}
for relative in ['src/trader/risk/inputs.py','src/trader/risk/settlement.py']:
    before=defs(R2/relative)
    after=defs(source/relative)
    assert set(before)==set(after)
    changed=[name for name in after if ast.dump(before[name],include_attributes=False)!=ast.dump(after[name],include_attributes=False)]
    changes[relative]={'r2_sha256':sha(R2/relative),'r3_sha256':sha(source/relative),
       'changed_methods':{name:after[name].lineno for name in changed},'all_other_method_ASTs_identical':True}
assert set(changes['src/trader/risk/inputs.py']['changed_methods'])=={'RiskCollector._collect','RiskCollector.collect_book','RiskCollector._read'}
assert set(changes['src/trader/risk/settlement.py']['changed_methods'])=={'SettlementDriver.__init__','SettlementDriver._observation','SettlementDriver._notices','SettlementDriver.observe'}
log=HERE.parent/'peer-isolation-green/run.log'
result=HERE.parent/'peer-isolation-green/result.json'
saved=read(result)
assert saved['exit']==0 and saved['log_sha256']==sha(log)
assert '7 passed' in log.read_text(encoding='utf-8')
report={
 'status':'INDEPENDENT_NARROW_R3_TWO_RESIDUAL_SOURCE_FIXES_CLOSED_NO_NEW_CODE_BLOCKER',
 'receipt_sha256':sha(HERE/'receipt.json'),'source_head':receipt['source_head'],
 'archive_sha256':receipt['archive_sha256'],'manifest_sha256':receipt['source_manifest_sha256'],
 'manifest_file_count':1260,'owned13_receipt_pins_verified':True,'scoped_method_changes':changes,
 'missing_account_fix':{'source_correct':True,
  'expected_scope':'Constructor captures original connected native collector ports; observe unions those venues with stored native venue-state scopes before transitions.',
  'effect':'If any expected original account is absent, aggregate valuation is explicitly estimated; observation is unreconciled. Existing R8 estimated rule suppresses actual total-loss/flatten. No missing equity/account is fabricated.',
  'notice':'FX-only unknown block email requires not estimated, so missing-account uncertainty is not falsely reported as a proven FX-only threshold crossing.',
  'present_account_math':'Flow amounts, component conversion, signed negative trip sum and fixed booked R are unchanged from r2.',
  'test_read':'test_missing_other_connected_account_is_estimated_and_never_proves_total_loss removes real FakeAccountReader account mapping, drives native collector/repository/driver, and asserts estimated/noTOTAL_LOSS/noFLATTEN/no email.',
  'strength_boundary':'That r3 test has Binance both configured and stored, so it does not independently kill removal of either union operand. Author is adding decisive separated-world composition controls; no invented coverage credit.'},
 'irrelevant_FX_fix':{'source_correct':True,
  'effect':'Both entry collection and collect_book pass their already-read original account tuple into _read. Only an actual Kraken USD pool causes the ordinary FX port read/validation; no-USD collection keeps original dependencies and packet/hash behavior.',
  'no_key_observer':'Explicit SettlementDriver._fx_inputs still reads settlement_view for his no-key FX notices, without adding those facts to ordinary old no-USD packets.',
  'test_read':'Parametrized raising/malformed FX port records calls and asserts zero calls plus original whole-packet equality and exact input JSON. This is a dependency-isolation witness, not a donated financial answer.'},
 'retained_evidence':{'peer_isolation_green_result_sha256':sha(result),'log_sha256':sha(log),'passed':7,
  'runtime_kind':'Historical focused Windows run on its printed module pins; no reviewer rerun and no final Linux/full-source execution acceptance inferred.'},
 'separate_open_boundaries':['Author is preparing two stronger composition controls; only exact frozen r3 source was reviewed here.',
  'Legitimate Kraken activation/removal and native venue-state-slot authority remain separate integration work. _transitions updates existing native slots; this review does not claim missing slot creation is implemented.',
  'Final source/native focused selection, original14 causal mutations and full task/phase gate acceptance remain open.'],
 'issues':[],'tests_project_imports_mutants_Docker_source_Git_writes_by_reviewer':0,'phase_acceptance':False}
out=HERE/'mv14-delta-review.json'
out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'path':str(out),'sha256':sha(out),'two_source_fixes':'CLOSED','new_code_blockers':0,'test_strength_and_activation':'SEPARATE_OPEN_BOUNDARIES'}))
