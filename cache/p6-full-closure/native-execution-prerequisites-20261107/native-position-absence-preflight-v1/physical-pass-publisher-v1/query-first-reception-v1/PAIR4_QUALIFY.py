import ast
import hashlib
import json
import subprocess
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=Path(__file__).parent
head=subprocess.check_output(['git','-C',str(WT),'rev-parse','HEAD']).decode().strip()
prior=json.loads((Q/'NEXT_INPUTS.json').read_text(encoding='utf-8'))
scope=json.loads((Q/'NATIVE_SCOPE.json').read_text(encoding='utf-8'))
assert prior['head']==scope['head']=='d8628f1846e575566f3770a601e36cfd61bbf7f0'
assert not prior['source29_attribute_or_dict_shadow_writes'] and not prior['source29_class_or_bound_operation_wrappers']
assert all(hashlib.sha256((WT/p).read_bytes()).hexdigest()==v for p,v in prior['input_file_sha256'].items())
assert scope['test_sha256']==hashlib.sha256((WT/'tests/unit/service/test_native_recon_adoption.py').read_bytes()).hexdigest()
for selector in scope['literal_selectors_in_order']:
    path,name=selector.split('::');name=name.split('[')[0]
    module=ast.parse((WT/path).read_text(encoding='utf-8'))
    node=next(n for n in module.body if getattr(n,'name',None)==name)
    for dec in node.decorator_list:
        if isinstance(dec,ast.Call)and isinstance(dec.func,ast.Attribute)and dec.func.attr=='parametrize':
            assert 'request' not in ast.literal_eval(dec.args[0]).replace(' ','').split(',')
protected=['src/trader/sys/service/recon_runtime.py','src/trader/store/repos/recon_runtime.py','src/trader/execution/oms.py','src/trader/execution/protection.py']
held={}
for p in protected:
    actual=(WT/p).read_bytes()
    assert actual==subprocess.check_output(['git','-C',str(WT),'show',scope['head']+':'+p])
    held[p]=hashlib.sha256(actual).hexdigest()
result={'grade':'STATIC_SELECTED_PAIR_REQUALIFICATION_NO_NATIVE_YET','head':head,
 'literal_selectors_in_order':scope['literal_selectors_in_order'],
 'prior_input_packet_sha256':hashlib.sha256((Q/'NEXT_INPUTS.json').read_bytes()).hexdigest(),
 'reachable_test_helper_definitions_unchanged':prior['definition_count'],
 'all_input_file_sha256':prior['input_file_sha256'],'no_source29_shadow_or_wrapper':True,
 'original_products_held':held,'supplier_change':'Only Rootreleased execution.py QUERY nativeconsumer and measuredscalar/list codec fix, proofs dcea/e315/7416. No first-reception/Source/OMS/effect changes.',
 'launch_prerequisite':'Current clean defaultPG plus actual all28 supplier nativePASS BEFORE thispair; Root one-slot priorrelease. First actualadoptionpositive mustPASS before actualearliest causal can be interpreted.'}
(Q/'PAIR4_INPUTS.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(hashlib.sha256((Q/'PAIR4_INPUTS.json').read_bytes()).hexdigest(),prior['definition_count'])
