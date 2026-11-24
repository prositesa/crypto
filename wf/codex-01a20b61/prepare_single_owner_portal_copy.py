"""Propose the one-line library ownership correction; never modify tracked source."""
from pathlib import Path
import ast,difflib,hashlib,json,subprocess
C=Path('C:/Users/NSDAA/CRYPTO');R=C/'.claude/worktrees/p6-scaffold-reconcile-01a20b61';O=C/'.cache/integration/p6-scaffold-reconcile-01a20b61/portal-single-owner-v1';H='094bb59116130a7d53c606bc67415e689aac84be';P='scripts/linux_default_ca_control.py'
sha=lambda b:hashlib.sha256(b).hexdigest()
old=subprocess.check_output(['git','-C',str(R),'show',H+':'+P]);s=old.decode();line='            ("portal_tls.py", "deploy/router/portal_tls.py"),\n';assert s.count(line)==1
candidate=s.replace(line,'',1);new=candidate.encode();assert candidate.replace('        for name, source_name in (\n','        for name, source_name in (\n'+line,1)==s
t=ast.parse(old);u=ast.parse(new)
def create(tree):return next(n for c in tree.body if isinstance(c,ast.ClassDef) and c.name=='NativeDefaultLayout' for n in c.body if isinstance(n,ast.FunctionDef) and n.name=='create')
f=create(t);loop=next(n for n in f.body if isinstance(n,ast.For) and isinstance(n.target,ast.Tuple) and [getattr(x,'id',None) for x in n.target.elts]==['name','source_name']);assert isinstance(loop.iter,ast.Tuple) and ast.literal_eval(loop.iter.elts[0])==('portal_tls.py','deploy/router/portal_tls.py');loop.iter.elts=loop.iter.elts[1:];assert ast.dump(t)==ast.dump(u)
assert not O.exists();O.mkdir(parents=True);p=O/'source'/P;p.parent.mkdir(parents=True);p.write_bytes(new);(O/'before.py').write_bytes(old)
patch=''.join(difflib.unified_diff(s.splitlines(True),candidate.splitlines(True),fromfile='a/'+P,tofile='b/'+P)).encode();(O/'PORTAL_SINGLE_OWNER.patch').write_bytes(patch)
record={'status':'CACHE_MINIMAL_ONE_ROW_REMOVAL_RUNTIME_UNRUN','source_head':H,'path':P,'before_sha256':sha(old),'after_sha256':sha(new),'patch_sha256':sha(patch),'actual_failure':'SAME reviewactualP2: revisedROLE_LIBRARY_MODESoriginal_copy_cohort ownsportal_tls.py; manualsecondO_CREAT|O_EXCLwrite wouldraiseFileExistsError','source_delta':'Removeoneportal tuple from manualextra loop; keepnative_default_ca.py and allremainingASTexact','all_original_AST_held_except_redundant_row':True,'Root_caps_authority_test_or_native_claim':False,'tracked_source_writes':False}
(O/'PROPOSAL.json').write_bytes((json.dumps(record,indent=2,sort_keys=True)+'\n').encode());print(json.dumps(record))
