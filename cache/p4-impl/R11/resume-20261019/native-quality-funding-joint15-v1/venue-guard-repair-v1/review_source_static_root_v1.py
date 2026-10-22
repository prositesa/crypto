"""Independently conserve the complete modules and original scanner, then close cache statics."""
import ast
import copy
import hashlib
import json
from pathlib import Path

root=Path('C:/Users/NSDAA/CRYPTO'); here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
load=lambda p:json.loads(p.read_bytes())
dump=lambda n:ast.dump(n,include_attributes=False)
packet=here/'packet.json'; assert sha(packet)=='f9eb9110cb077b1c36ff8b6e19c3ba53a0be8132a249b4bd475b4647f5965a6f'
p=load(packet)
manifest=here/p['evidence']['path']; assert sha(manifest)==p['evidence']['sha256']
evidence=load(manifest); assert len(evidence)==110 and all(sha(here/n)==d for n,d in evidence.items())
for n,d in p['candidate_pins'].items(): assert sha(here/'candidate'/n)==sha(here/p['frozen_candidate']/n)==d
for n,d in p['preimage_pins'].items(): assert sha(root/n)==sha(here/'preimages'/n)==d
domain='src/trader_domain/funding_history.py'; venue='tests/architecture/test_venue_static.py'; tests='tests/unit/domain/test_funding_history.py'
trees={n:[ast.parse((here/folder/n).read_bytes()) for folder in ['preimages','candidate']] for n in p['candidate_pins']}
old,new=trees[domain]; restored=copy.deepcopy(new)
restored.body=[n for n in restored.body if not isinstance(n,ast.ImportFrom) or n.module!='trader_domain.venues']
oldfun=next(n for n in old.body if isinstance(n,ast.FunctionDef) and n.name=='_instrument')
for i,n in enumerate(restored.body):
    if isinstance(n,ast.FunctionDef) and n.name=='_instrument': restored.body[i]=oldfun
assert dump(restored)==dump(old)
instrument=next(n for n in new.body if isinstance(n,ast.FunctionDef) and n.name=='_instrument')
assert isinstance(instrument.body[1],ast.If) and isinstance(instrument.body[2],ast.Try) and isinstance(instrument.body[3],ast.If)
guard=instrument.body[2].body[0].value
assert dump(guard)==dump(ast.parse('require_binance_segment(venue)',mode='eval').body)
old,new=trees[venue]; restored=copy.deepcopy(new)
for n in restored.body:
    if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name):
        if n.target.id=='GUARDED_BRANCHES':
            elts=n.value.args[0].elts
            matches=[v for v in elts if isinstance(v,ast.Tuple) and [getattr(x,'value',None) for x in v.elts]==['src/trader_domain/funding_history.py','_instrument']]
            assert len(matches)==1 and len(elts)==15
            elts.remove(matches[0]); assert len(elts)==14
        if n.target.id in {'VIOLATING','CLEAN'}:
            amount=2 if n.target.id=='VIOLATING' else 1
            assert len(n.value.elts)>=amount
            assert all('funding-history' in v.elts[0].value for v in n.value.elts[:amount])
            n.value.elts=n.value.elts[amount:]
    if isinstance(n,ast.FunctionDef) and n.name=='test_every_listed_branch_still_exists_so_that_no_row_can_hide_a_new_one':
        target=n.body[-1].test
        assert isinstance(target,ast.Compare) and target.comparators[0].value==15
        target.comparators[0].value=14
assert dump(restored)==dump(old)
old,new=trees[tests]; restored=copy.deepcopy(new)
function=next(n for n in restored.body if isinstance(n,ast.FunctionDef) and n.name=='test_only_the_explicit_native_coin_m_venue_is_accepted')
values=function.decorator_list[0].args[1].elts
assert [dump(n) for n in values[1:3]]==[dump(ast.parse('ContractVenue.'+name,mode='eval').body) for name in ['BYBIT_LINEAR','OKX_SWAP']]
del values[1:3]
assert dump(restored)==dump(old)
statics_path=here/p['final_statics']['path']; assert sha(statics_path)==p['final_statics']['sha256']
statics=load(statics_path); raw=(statics_path.parent/'stdout.txt').read_bytes()
assert sha(statics_path.parent/'stdout.txt')==statics['stdout_sha256']
assert sha(statics_path.parent/'stderr.txt')==statics['stderr_sha256']
embedded=[json.loads(line.split(b' ',1)[1]) for line in raw.splitlines() if line.startswith(b'VENUE_REPAIR_STATIC_RESULT ')]
assert embedded==[statics['proof']]
assert statics['exit']==0 and statics['functional_runs_collection_or_product_imports']==0
assert statics['proof']['original_HYG_scope_findings']==[] and statics['proof']['waivers']==[]
assert len(statics['proof']['tools'])==3 and all(row['exit']==0 for row in statics['proof']['tools'])
assert statics['candidate_pins']==p['candidate_pins']
peer=here/'source-static-completed-independent-peer-r11-v1.json'
assert sha(peer)=='b0c4135edd51ca06e13a273b86394aed00898a672f06042f8394fc6995ae0106'
out=here/'source-static-completed-root-review-v1.json'; assert not out.exists()
out.write_text(json.dumps({'status':'ROOT_CLOSED_CACHE3_SOURCE_STATIC_REVIEW','packet_sha256':sha(packet),'peer_sha256':sha(peer),'candidate_pins':p['candidate_pins'],'preimages':p['preimage_pins'],'whole_module_AST_inverse_exact':True,'original_scanner_functions_all_exact':True,'only_old_assert_edit':'Explicit guarded-site inventory14 becomes15 for original14 plus1 named new site; no generic exemption.','old_domain_asserts_exact_new_foreign_cases':2,'new_scanner_negative_cases':2,'new_scanner_clean_cases':1,'source_statics_three_exit0':True,'functional_runs_or_imports':0,'no_ledger_limits_guard_algorithm_changes':True,'next':'Root may adopt exact3 under published d98efcac claim; focused normal actual Linux then dual audit before any further actual edits.'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'receipt':str(out),'sha256':sha(out)}))
