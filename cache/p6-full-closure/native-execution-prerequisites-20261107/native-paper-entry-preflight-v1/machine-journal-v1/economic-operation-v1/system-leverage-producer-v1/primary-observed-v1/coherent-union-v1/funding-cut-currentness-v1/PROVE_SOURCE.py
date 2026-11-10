from pathlib import Path
import ast, copy, hashlib, json
q=Path('\\\\?\\C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1/funding-cut-currentness-v1')
path=Path('src/trader/sys/service/paper_funding.py');test=Path('tests/unit/service/test_paper_funding_cut_currentness.py')
a_text=(q/'ORIGINAL_paper_funding.py').read_text(encoding='utf-8');b_text=path.read_text(encoding='utf-8')
a,b=ast.parse(a_text),ast.parse(b_text)
def fns(tree):
 result={}
 def visit(body,prefix=''):
  for n in body:
   if isinstance(n,ast.ClassDef):visit(n.body,prefix+n.name+'.')
   elif isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):
    result[prefix+n.name]=n;visit(n.body,prefix+n.name+'.')
 visit(tree.body);return result
old,new=fns(a),fns(b);exact=[]
assert [name for name in new if name in old]==list(old)
for name,node in old.items():
 if name in ('NativePaperFunding.capture','NativePaperFunding.validate'):continue
 assert ast.dump(node,include_attributes=False)==ast.dump(new[name],include_attributes=False),name
 assert ast.get_source_segment(a_text,node)==ast.get_source_segment(b_text,new[name]),name
 exact.append(name)
c=copy.deepcopy(new['NativePaperFunding.capture'])
c.body=[n for n in c.body if not (isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id=='_pair_classes_current') and not (isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='pairs' for t in n.targets))]
assign=next(n for n in c.body if isinstance(n,ast.Assign) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id=='_Issued');assert len(assign.value.args)==4;assign.value.args.pop()
assert ast.dump(c,include_attributes=False)==ast.dump(old['NativePaperFunding.capture'],include_attributes=False)
v=copy.deepcopy(new['NativePaperFunding.validate'])
v.body=[n for n in v.body if not (isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id=='_pair_classes_current') and not (isinstance(n,ast.If) and any(isinstance(x,ast.Name) and x.id=='_history_current' for x in ast.walk(n.test)))]
first=next(n for n in v.body if isinstance(n,ast.If));first.test.values=[n for n in first.test.values if not any(isinstance(x,ast.Attribute) and x.attr=='pairs' for x in ast.walk(n))]
prior=[n for n in old['NativePaperFunding.validate'].body if isinstance(n,ast.If)][-1]
last=[n for n in v.body if isinstance(n,ast.If)][-1];last.test.values[-1]=copy.deepcopy(prior.test.values[-1])
assert ast.dump(v,include_attributes=False)==ast.dump(old['NativePaperFunding.validate'],include_attributes=False)
issued0=next(n for n in a.body if isinstance(n,ast.ClassDef) and n.name=='_Issued');issued1=copy.deepcopy(next(n for n in b.body if isinstance(n,ast.ClassDef) and n.name=='_Issued'))
issued1.body=[n for n in issued1.body if not (isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='pairs')]
assert ast.dump(issued0,include_attributes=False)==ast.dump(issued1,include_attributes=False)
manifest=[]
for n in ast.parse(test.read_text(encoding='utf-8')).body:
 if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) or not n.name.startswith('test_'):continue
 count=1
 for d in n.decorator_list:
  if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
   names=ast.literal_eval(d.args[0]);names=names.split(',') if isinstance(names,str) else names
   assert 'request' not in [x.strip() for x in names]
   count*=len(ast.literal_eval(d.args[1]))
 manifest.append({'selector':str(test).replace('\\','/')+'::'+n.name,'cases':count})
assert sum(x['cases'] for x in manifest)==22
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
out={'old_functions':len(old),'exact_function_names':exact,'exact_function_count':len(exact),'old_function_relative_order_exact':True,'capture_declared_inverse_exact':True,'validate_declared_inverse_exact':True,'Issued_added_pairs_only_inverse_exact':True,'forecast12_BODY_AND_BYTES_EXACT':True,'manifest':manifest,'new_literal_functions':len(manifest),'whole_new_cases':22,'reserved_request_absent':True,'product_sha256':sha(path),'test_sha256':sha(test),'status':'ALL22_NATIVE_UNRUN_NO_PG_SOURCE_ONLY'}
p=q/'SOURCE_INVERSE_AND_SCOPE.json';p.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
(q/'INPUT_product.py').write_bytes(path.read_bytes());(q/'INPUT_test.py').write_bytes(test.read_bytes())
print('INVERSE',sha(p),'15old/13wholeAST+literalexact/2inverse/22cases')
