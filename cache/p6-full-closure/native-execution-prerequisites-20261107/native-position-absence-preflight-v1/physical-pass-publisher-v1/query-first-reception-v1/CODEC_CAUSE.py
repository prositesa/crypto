import ast
import hashlib
import json
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=Path(__file__).parent
run=Q/'SUP_ACTUAL.json'
actual=json.loads(run.read_text(encoding='utf-8'))
assert actual['exit_code']==1 and actual['clean_unchanged']
assert actual['receipt']['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
raw=WT/'.cache/linux-gate/SOURCE-QUERY-SUP28-12b5/run-0001/pytest-A.log'
text=raw.read_text(encoding='utf-8')
assert '1 failed in 9.34s' in text and 'plain_object(fill.qty)' in text and 'expected a JSON object' in text
def source(path,name):
    body=(WT/path).read_text(encoding='utf-8')
    node=next(n for n in ast.parse(body).body if getattr(n,'name',None)==name)
    return {'path':path,'line':node.lineno,'source':ast.get_source_segment(body,node),'ast_sha256':hashlib.sha256(ast.dump(node,include_attributes=False).encode()).hexdigest()}
result={'grade':'ACTUAL_NATIVE_MEASURED_SUPPLIER_SCALAR_CODEC_CAUSE_SOURCE_SECOND_SHAPE',
 'head':actual['before']['head'],'native':'RED1FAIL0PASS9.34s firstpartial; other27UNRUN/no adoption or earliest causal result',
 'raw_path':str(raw),'raw_sha256':hashlib.sha256(raw.read_bytes()).hexdigest(),
 'official_receipt':actual['receipt_path'],'actual_packet_sha256':hashlib.sha256(run.read_bytes()).hexdigest(),
 'actual_failure':'new validator plain_object(fill.qty Decimal0.00025) requiresdict but actual plain yieldscanonicalDecimaltext',
 'known_same_new_helper_fault':'plain_object(effects tuple) also requiresdict; OrderEffect is frozen dataclass so plain(effects) alone is not a valid replacement',
 'originals':[source('src/trader_domain/risk_records.py','plain'),source('src/trader_domain/risk_records.py','plain_object'),source('src/trader/execution/oms.py','_effects_data'),source('src/trader_domain/exec_machine.py','OrderEffect')],
 'precise_remedy':'Import originalplain; scalarqty usesplain(fill.qty); outcomeeffectssameoriginalproducerclosedlist expression kind.value+plain(quantity). No order object codecs, shape/equality/cause/oldnodes/tests changed.',
 'after':'UNRUN. Source first-reception algorithm untouched; original4healthy required first, then other24, then adoptionpositive before earliestcausal.'}
(Q/'CODEC_CAUSE.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(hashlib.sha256((Q/'CODEC_CAUSE.json').read_bytes()).hexdigest())
