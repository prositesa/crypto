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
v.body=[n for n in v.body if not (isinstance(n,ast.For) and any(isinstance(x,ast.Name) and x.id=='_selected_record_body' for x in ast.walk(n))) and not (isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id=='_pair_classes_current') and not (isinstance(n,ast.If) and any(isinstance(x,ast.Name) and x.id=='_history_current' for x in ast.walk(n.test)))]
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
assert sum(x['cases'] for x in manifest)==40
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
out={'old_functions':len(old),'exact_function_names':exact,'exact_function_count':len(exact),'old_function_relative_order_exact':True,'capture_declared_inverse_exact':True,'validate_declared_inverse_exact':True,'Issued_added_pairs_only_inverse_exact':True,'forecast12_BODY_AND_BYTES_EXACT':True,'manifest':manifest,'new_literal_functions':len(manifest),'whole_new_cases':40,'reserved_request_absent':True,'product_sha256':sha(path),'test_sha256':sha(test),'status':'ALL40_NATIVE_UNRUN_NO_PG_SOURCE_ONLY'}
p=q/'COUNTERPART_SOURCE_INVERSE_AND_SCOPE.json';p.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
(q/'COUNTERPART_INPUT_product.py').write_bytes(path.read_bytes());(q/'COUNTERPART_INPUT_test.py').write_bytes(test.read_bytes())
print('INVERSE',sha(p),'15old/13wholeAST+literalexact/2inverse/40cases')

import subprocess,textwrap
base_text=subprocess.check_output(['git','show','6b180acbbf3cd7111f43de333a9be4ffd46d9b51:'+path.as_posix()],text=True,encoding='utf-8')
base=ast.parse(base_text);oldseal=fns(base);exactseal=[]
allowed={'_pair_material','_complete_pair_data_classes','_complete_pair_data_classes.current','NativePaperFunding.validate'}
for name,node in oldseal.items():
 if name in allowed:continue
 assert ast.dump(node,include_attributes=False)==ast.dump(new[name],include_attributes=False),name
 assert ast.get_source_segment(base_text,node)==ast.get_source_segment(b_text,new[name]),name
 exactseal.append(name)
test0=subprocess.check_output(['git','show','6b180acbbf3cd7111f43de333a9be4ffd46d9b51:'+test.as_posix()],text=True,encoding='utf-8')
test1=test.read_text(encoding='utf-8');test0tree=ast.parse(test0);test1tree=ast.parse(test1)
oldtestfns=fns(test0tree);newtestfns=fns(test1tree)
for name,node in oldtestfns.items():
 assert ast.dump(node,include_attributes=False)==ast.dump(newtestfns[name],include_attributes=False),name
 assert ast.get_source_segment(test0,node)==ast.get_source_segment(test1,newtestfns[name]),name
oldnames={n.name for n in test0tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
filtered=[]
for n in test1tree.body:
 if isinstance(n,ast.Import) and n.names[0].name in {'os','signal','subprocess','sys'}:continue
 if isinstance(n,ast.ImportFrom) and n.module in {'pathlib','textwrap','tests.unit.scaffold.test_hypothesis'}:continue
 if isinstance(n,ast.ImportFrom) and n.module=='typing':
  n.names=[x for x in n.names if x.name!='cast']
 if isinstance(n,ast.ImportFrom) and n.module=='decimal':
  n.names=[x for x in n.names if x.name!='DecimalTuple']
 if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='_COLD_RECORD_SERIALIZER' for x in n.targets):continue
 if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.name not in oldnames:continue
 filtered.append(n)
assert ast.dump(ast.Module(body=filtered,type_ignores=[]),include_attributes=False)==ast.dump(test0tree,include_attributes=False)
cold=next(n for n in ast.parse(test1).body if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='_COLD_RECORD_SERIALIZER' for x in n.targets))
ast.parse(textwrap.dedent(ast.literal_eval(cold.value.args[0])))
record=new['_record_body']
assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in {'str','repr','getattr','_RECORD_JSON'} for n in ast.walk(record))
assert not any(isinstance(n,ast.Attribute) and n.attr in {'model_dump','model_dump_json','model_validate','model_fields'} for n in ast.walk(record))
out.update({'frozen6b_seal_functions_exact':exactseal,'frozen6b_declared_changed':sorted(allowed),'old22_test_whole_module_inverse_exact':True,'old22_all_function_AST_and_literal_bytes_exact':len(oldtestfns),'cold_child_script_syntax_valid':True,'new_record_no_serializer_converter_or_dynamic_schema':True,'appended_native_cases':18,'native':'ALL40_UNRUN','PG':'NOT_RUN'})
p.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
print('RAW20',sha(p),len(exactseal),'6b-seal-functions exact;',len(oldtestfns),'old test functions literal exact')

d160='d1609659648ba9fb01902f9ad09b96ebe49d6927'
prev_text=subprocess.check_output(['git','show',d160+':'+path.as_posix()],text=True,encoding='utf-8')
prev=fns(ast.parse(prev_text));changed={'_selected_record_body','_complete_pair_data_classes','_complete_pair_data_classes.current'}
held=[]
for name,node in prev.items():
 if name in changed:continue
 assert ast.dump(node,include_attributes=False)==ast.dump(new[name],include_attributes=False),name
 assert ast.get_source_segment(prev_text,node)==ast.get_source_segment(b_text,new[name]),name
 held.append(name)
prev_test_text=subprocess.check_output(['git','show',d160+':'+test.as_posix()],text=True,encoding='utf-8')
prev_test_tree=ast.parse(prev_test_text);prev_test=fns(prev_test_tree);now_test=fns(ast.parse(test.read_text(encoding='utf-8')))
wrapper='test_cold_contract_record_serializer_is_not_executed_by_native_material'
testheld=[]
for name,node in prev_test.items():
 if name==wrapper:continue
 assert ast.dump(node,include_attributes=False)==ast.dump(now_test[name],include_attributes=False),name
 assert ast.get_source_segment(prev_test_text,node)==ast.get_source_segment(test.read_text(encoding='utf-8'),now_test[name]),name
 testheld.append(name)
oldwrapper=prev_test[wrapper];newwrapper=copy.deepcopy(now_test[wrapper])
assert isinstance(oldwrapper.body[1],ast.Assign) and oldwrapper.body[1].value.func.attr=='Popen'
assert isinstance(newwrapper.body[1],ast.Assign) and newwrapper.body[1].value.func.id=='run_bounded'
assert ast.dump(oldwrapper.body[1].value.args[0],include_attributes=False)==ast.dump(newwrapper.body[1].value.args[0],include_attributes=False)
assert ast.dump(oldwrapper.body[1].value.keywords[0].value,include_attributes=False)==ast.dump(newwrapper.body[1].value.keywords[0].value,include_attributes=False)
assert any(k.arg=='timeout_s' and ast.literal_eval(k.value)==180 for k in newwrapper.body[1].value.keywords)
assert len(newwrapper.body)==6
newwrapper.body[1:4]=copy.deepcopy(oldwrapper.body[1:3])
assert ast.dump(newwrapper,include_attributes=False)==ast.dump(oldwrapper,include_attributes=False)
def coldconstant(tree):
 return next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_COLD_RECORD_SERIALIZER' for t in n.targets))
assert ast.dump(coldconstant(prev_test_tree),include_attributes=False)==ast.dump(coldconstant(ast.parse(test.read_text(encoding='utf-8'))),include_attributes=False)
out.update({'d160_product_functions_whole_AST_literal_exact':held,'d160_only_changed_old_new_helpers':sorted(changed),'d160_test_functions_whole_AST_literal_exact_except_wrapper':testheld,'cold_wrapper_exact_inverse':True,'cold_command_payload_cwd_and_timeout180_preserved':True,'cold_child_script_AST_exact':True,'existing_run_bounded_source_sha256':sha(Path('tests/unit/scaffold/test_hypothesis.py')),'new_hub_only_cases':3,'prior37_payloads_oracles_held':True,'native':'ALL40_UNRUN','PG':'NOT_RUN'})
p.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
print('COUNTERPART_FINAL',sha(p),len(held),'d160 product functions held;',len(testheld),'test functions held;40UNRUN')
