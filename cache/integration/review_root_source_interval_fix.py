from pathlib import Path
import ast
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-reconciliation-runtime';Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/algo-prepared-receiver-v1/cross-full-causal-v1/audit-api-v1'
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
head='ecb37b90aced5073879c9e0363824428fd0643e0';base='71bf4e20ebc824eb096efe385b617094c4818561';path='src/trader/store/repos/recon_runtime.py'
assert git('rev-parse','HEAD')==head and not git('status','--porcelain')
tree=ast.parse((W/path).read_text(encoding='utf-8'));cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='NativeReconRepository');fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_algo_pending_owned');read=next(n for n in fn.body if isinstance(n,ast.FunctionDef) and n.name=='read')
found=[]
for n in ast.walk(read):
    for _,value in ast.iter_fields(n):
        if isinstance(value,list):
            for i,node in enumerate(value):
                if isinstance(node,ast.If) and 'RECON_ALGO_CHAIN_SOURCE_INTERVAL_CHANGED' in ast.unparse(node):found.append((value,i,node))
assert len(found)==1;items,index,guard=found[0]
assert isinstance(guard.test,ast.BoolOp) and ast.unparse(guard.test.values[0])=='type(data) is NativeAlgoChainCheckpoint'
assert 'ORDER BY seq LIMIT 1' in ast.unparse(guard.test) and 'data.source_read_sequence' in ast.unparse(guard.test)
assert isinstance(guard.test.values[1],ast.Compare) and ast.unparse(guard.test.values[1].comparators[0])=='markers'
items.pop(index);assert ast.dump(tree)==ast.dump(ast.parse(git('show',base+':'+path)))
assert not git('diff',base,head,'--','tests')
review={'status':'CLOSED0_FIXED_DELTA_SOURCE_ONLY','reviewer':'Root01a187fc nonauthor Reconfix','source':head,'base':base,'findings':[],'independent_whole_product_module_inverse_exact':True,'all_tests_exact':True,'conclusion':'For ChainCheckpoint only, compare bounded exact original firstFULL after source-read against alreadyvalidated firstFULL afterchain. Both existing independently validated source marker and finalmarker fields/owner/financial remain original. Crossinterval33vs36 refuses beforependingappend; sameinterval equality retains truepositive. No helper/reducer/codec/nonchain/Clock/debtclear change.','native_after':'UNRUN; exact currentPG then originalpositive+crosscausal required; all87/actualSource/full/default/ARM/phase stillOPEN.'}
(Q/'INDEPENDENT_ROOT_INTERVAL_FIX_REVIEW.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8');print(json.dumps(review))
