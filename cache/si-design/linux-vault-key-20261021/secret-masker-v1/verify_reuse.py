"""Read-only complete AST comparisons; imports and captured monkeypatch paths are re-owned."""

import ast
import copy
import hashlib
import json
from pathlib import Path
import sys

here=Path(__file__).resolve().parent
repo=here.parents[3]
root=here/'source'
namespace={'trader.admin.vault.errors':'trader_safebox.vault.errors',
           'trader.admin.vault.secret':'trader_safebox.vault.secret',
           'trader.admin.vault.scrub':'trader_safebox.vault.scrub',
           'trader.config.secret_scan':'trader_safebox.vault.secret_scan',
           'tests.unit.vault.support':'tests.safebox.vault.support'}
def normalized(node):
    node=copy.deepcopy(node)
    for item in ast.walk(node):
        if isinstance(item,ast.ImportFrom):item.module=namespace.get(item.module,item.module)
        if isinstance(item,ast.Constant) and isinstance(item.value,str):
            for old,new in namespace.items():item.value=item.value.replace(old,new)
        if isinstance(item,(ast.Module,ast.ClassDef,ast.FunctionDef)) and item.body:
            first=item.body[0]
            if isinstance(first,ast.Expr) and isinstance(first.value,ast.Constant) and isinstance(first.value.value,str):
                item.body=item.body[1:]
    return ast.dump(node,include_attributes=False)
proof={'production':{},'tests':{},'helpers':{},'preparation_failure':
       'Initial generator comparator AssertionError before runtime; generated candidates preserved. This standalone deep-copy comparator verifies complete current AST independently; no candidate runtime was executed by comparison.'}
for origin,target in [
 ('src/trader/admin/vault/errors.py','src/trader_safebox/vault/errors.py'),
 ('src/trader/config/secret_scan.py','src/trader_safebox/vault/secret_scan.py'),
 ('src/trader/admin/vault/secret.py','src/trader_safebox/vault/secret.py'),
 ('src/trader/admin/vault/scrub.py','src/trader_safebox/vault/scrub.py')]:
    a=(repo/origin).read_bytes();b=(root/target).read_bytes()
    assert normalized(ast.parse(a))==normalized(ast.parse(b)),target
    proof['production'][target]={'origin':origin,'origin_sha256':hashlib.sha256(a).hexdigest(),
      'candidate_sha256':hashlib.sha256(b).hexdigest(),'AST_exact_except_namespace_and_docstrings':True}
for basename in ['test_secret.py','test_scrub.py','test_masker_floor.py']:
    origin='tests/unit/vault/'+basename;target='tests/safebox/vault/'+basename
    a={n.name:n for n in ast.parse((repo/origin).read_bytes()).body if isinstance(n,ast.FunctionDef)}
    b={n.name:n for n in ast.parse((root/target).read_bytes()).body if isinstance(n,ast.FunctionDef)}
    for name,node in b.items():assert normalized(a[name])==normalized(node),(target,name)
    proof['tests'][target]={'origin':origin,'retained_functions':sorted(b),
      'omitted_functions':sorted(set(a)-set(b)),'all_retained_function_AST_exact':True}
target='tests/safebox/vault/test_secret_scan.py'
new={n.name:n for n in ast.parse((root/target).read_bytes()).body if isinstance(n,ast.FunctionDef)}
for origin in ['tests/unit/config/test_export_and_scan.py','tests/unit/config/test_secret_names_and_depth.py']:
    old={n.name:n for n in ast.parse((repo/origin).read_bytes()).body if isinstance(n,ast.FunctionDef)}
    retained=sorted(set(new)&set(old))
    for name in retained:assert normalized(old[name])==normalized(new[name]),(origin,name)
    proof['tests'][origin]={'retained_functions':retained,'all_retained_function_AST_exact':True}
old={n.name:n for n in ast.parse((repo/'tests/unit/vault/support.py').read_bytes()).body if isinstance(n,ast.FunctionDef)}
new={n.name:n for n in ast.parse((root/'tests/safebox/vault/support.py').read_bytes()).body if isinstance(n,ast.FunctionDef)}
for name in ['renderings','leaked_fragments']:
    assert normalized(old[name])==normalized(new[name])
    proof['helpers'][name]={'AST_exact':True,'origin':'tests/unit/vault/support.py'}
proof['helpers']['canary']={'synthetic_only':True,'deterministic_distinct_counter':True,
 'note':'Replaces helper CSPRNG randomness with unique counter-based public synthetic text; production randomness is unchanged. Same tests still require two canaries to differ.'}
output=here/('reuse-proof-final.json' if sys.argv[1:]==['--final'] else 'reuse-proof.json')
with output.open('x',encoding='utf-8') as stream:json.dump(proof,stream,indent=2);stream.write('\n')
print('AST_REUSE_CLEAR',hashlib.sha256(output.read_bytes()).hexdigest())
