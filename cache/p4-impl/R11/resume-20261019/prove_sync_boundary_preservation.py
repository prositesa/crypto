import ast, hashlib, json
from pathlib import Path
root=Path(__file__).resolve().parents[4]
here=Path(__file__).resolve().parent
rows=[]
for name in ('scripts/sync_state.py','tests/unit/scaffold/test_sync_state.py'):
 old=(here/'sync-boundary-root-baseline'/name.replace('/','--')).read_bytes()
 new=(root/name).read_bytes()
 a,b=ast.parse(old),ast.parse(new)
 def target(node):
  if isinstance(node,ast.AnnAssign) and isinstance(node.target,ast.Name): return node.target.id
  if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name): return node.targets[0].id
  return None
 added={'RISK_INSTRUMENT_PACKET','RISK_INSTRUMENT_SCHEMA'}
 old_names={n.name for n in a.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
 if name.startswith('tests/'):
  new_funcs={n.name for n in b.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}-old_names
  assert len(new_funcs)==8
  b.body=[n for n in b.body if target(n) not in added and not (isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in new_funcs)]
 else:
  replacements={target(n):n for n in a.body if target(n) in {'FILTER_VERSION','SECRET_PATTERNS'}}
  b.body=[replacements.get(target(n),n) for n in b.body]
 assert ast.dump(a)==ast.dump(b), name
 def functions(raw):
  lines=raw.splitlines(keepends=True)
  result={}
  counts={}
  for n in ast.walk(ast.parse(raw)):
   if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):
    index=counts.get(n.name,0)
    counts[n.name]=index+1
    result[f'{n.name}#{index}']=b''.join(lines[n.lineno-1:n.end_lineno])
  return result
 of,nf=functions(old),functions(new)
 changed=[n for n in of if of[n]!=nf[n]]
 assert not changed, (name,changed)
 rows.append({'path':name,'old_sha256':hashlib.sha256(old).hexdigest(),'new_sha256':hashlib.sha256(new).hexdigest(),'normalized_old_ast_exact':True,'all_old_function_bytes_exact':True,'old_function_count':len(of)})
result={'scope':'Only declared FILTER_VERSION/OpenAI pattern and8newtests+2constants; all other old AST/function bytes exact. No source execution.','files':rows}
(here/'sync-boundary-preservation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result))
