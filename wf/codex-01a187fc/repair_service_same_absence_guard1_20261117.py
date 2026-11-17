from pathlib import Path
import ast,hashlib,json,subprocess,difflib,copy,base64
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113';sha=lambda b:hashlib.sha256(b).hexdigest();n='src/trader/sys/service/paper_service.py';assert sha((TA/'P5_FACTORY_ACTUAL_CORE_ABSENCE_SERVICE1_CACHE_LEASE_20261117.json').read_bytes())=='eb0a79820cbeb12a260ccc4bd556d1678bc65ee390d5cb11f394225dd0f6c6f6'
before=(W/n).read_bytes();assert sha(before)=='c079eeef11c2869b4de438930b70bcb3cbdc9221b1cc1ad33bb2a6be1ab817ea';a=b'or any(input_home.get(name) is not value for name, value in core_primitives)';z=b'or any(input_home.get(name, absent) is not value for name, value in core_primitives)';assert before.count(a)==1;new=before.replace(a,z);D=R/'.cache/p5-factory-core-absence-guard1-r18';assert not D.exists();D.mkdir();p=D/'paper_service.py';p.write_bytes(new);py=R/'.venv/Scripts/python.exe'
q=subprocess.run([str(py),'-I','-B','-m','ruff','format','--config','pyproject.toml','--stdin-filename',n,'-'],cwd=W,input=new,capture_output=True);assert q.returncode==0,q.stderr;assert ast.dump(ast.parse(q.stdout.decode('utf-8')))==ast.dump(ast.parse(new.decode('utf-8')));p.write_bytes(q.stdout);new=p.read_bytes()
q=subprocess.run([str(py),'-I','-B','-m','ruff','check','--no-cache','--config','pyproject.toml','--stdin-filename',n,'-'],cwd=W,input=new,capture_output=True);assert q.returncode==0,q.stdout.decode('utf-8')+q.stderr.decode('utf-8')
old_ast=ast.parse(before.decode('utf-8'));new_ast=ast.parse(new.decode('utf-8'));normalized=copy.deepcopy(new_ast);matches=[]
for node in ast.walk(normalized):
 if isinstance(node,ast.GeneratorExp) and len(node.generators)==1 and isinstance(node.generators[0].iter,ast.Name) and node.generators[0].iter.id=='core_primitives':
  assert isinstance(node.elt,ast.Compare) and isinstance(node.elt.left,ast.Call);call=node.elt.left
  assert ast.unparse(call.func)=='input_home.get' and [ast.unparse(v) for v in call.args]==['name','absent'];call.args.pop();matches.append(call)
assert len(matches)==1 and ast.dump(normalized,include_attributes=False)==ast.dump(old_ast,include_attributes=False)
old_lines=before.decode('utf-8').splitlines(keepends=True);new_lines=new.decode('utf-8').splitlines(keepends=True);ops=difflib.SequenceMatcher(a=old_lines,b=new_lines).get_opcodes();inverse=[];changes=[]
for tag,i,j,k,l in ops:
 inverse.extend(new_lines[k:l] if tag=='equal' else old_lines[i:j])
 if tag!='equal':changes.append({'tag':tag,'before_utf8_base64':base64.b64encode(''.join(old_lines[i:j]).encode('utf-8')).decode('ascii'),'after_utf8_base64':base64.b64encode(''.join(new_lines[k:l]).encode('utf-8')).decode('ascii')})
assert ''.join(inverse).encode('utf-8')==before
patch=''.join(difflib.unified_diff(old_lines,new_lines,fromfile='a/'+n,tofile='b/'+n));(D/'ONLY_SAME_ABSENCE_GUARD.patch').write_bytes(patch.encode('utf-8'))
v={'status':'CACHE_SOURCE_ONE_DEFAULT_OPERAND_STATIC_PASS_TYPE_RUNTIME_PENDING','path':n,'source_path':str(p),'before_sha256':sha(before),'after_sha256':sha(new),'bytes':len(new),'lease':'eb0a79820cbeb12a260ccc4bd556d1678bc65ee390d5cb11f394225dd0f6c6f6','whole_module_AST_exact_after_normalizing_ONLY_one_get_default':True,'ordinary_RAW_inverse_exact':True,'raw_changes':changes,'patch_sha256':sha((D/'ONLY_SAME_ABSENCE_GUARD.patch').read_bytes()),'scope':'Sameoriginalabsent sentinel inmatchingvalidation; all13names/explicitNone/foreignshadowrefusal/errorcode/order/ABI preserved; no new primitive fallback/adoption/permission. Existing actualfailed16 healthy+donationcontrols are causal regression.','static':{'ruff_exit':0,'stdout':q.stdout.decode('utf-8'),'format_AST_preserved':True},'phase5':'OPEN'}
p=D/'SOURCE_FREEZE_SERVICE1_R18.json';p.write_bytes(json.dumps(v,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'));print('FREEZE',sha(p.read_bytes()),'SOURCE',v['after_sha256'],flush=True)
