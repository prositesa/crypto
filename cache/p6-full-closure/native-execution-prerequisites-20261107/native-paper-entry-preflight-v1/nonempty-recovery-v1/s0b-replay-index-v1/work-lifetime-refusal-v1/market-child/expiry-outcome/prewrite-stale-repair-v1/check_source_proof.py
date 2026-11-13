from pathlib import Path
import ast,copy,difflib,hashlib,json,datetime
E=Path(__file__).parent
w=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1')
files={'native_paper':'src/trader/risk/native_paper.py','paper':'src/trader/store/repos/paper.py','paper_runtime':'src/trader/sys/service/paper_runtime.py','primary_effect_receiver':'tests/unit/service/test_native_paper_primary_effect_receiver.py'}
texts={key:tuple((E/f'{tag}_{key}.py').read_text(encoding='utf-8') for tag in ('original','candidate'))for key in files}
trees={key:tuple(ast.parse(s)for s in pair)for key,pair in texts.items()}
def dump(x):return ast.dump(x,include_attributes=False)
def node(t,*names):
 for name in names:t=next(v for v in t.body if getattr(v,'name',None)==name)
 return t
proof={};o,n=trees['native_paper']
old=copy.deepcopy(node(o,'NativePaperWork','check'));new=copy.deepcopy(node(n,'NativePaperWork','_check_lifetime'))
condition=next(v.test for v in old.body if isinstance(v,ast.If)and any(isinstance(x,ast.NamedExpr)for x in ast.walk(v.test)))
root=next(v for v in condition.values if any(isinstance(x,ast.NamedExpr)for x in ast.walk(v)))
condition.values.remove(root)
new.body=new.body[1:-1]
assert ast.unparse(new.body[0])=='NativePaperWork._issued(self)'
new.body[0]=old.body[0]
proof['original_lifetime_Task_deadlines_and_postFULL_clock_market_checks_preserved']=all(dump(a)==dump(b)for a,b in zip(old.body,new.body,strict=True))
assert proof['original_lifetime_Task_deadlines_and_postFULL_clock_market_checks_preserved']
root=copy.deepcopy(root)
assert isinstance(root.values[0].left,ast.NamedExpr)
root.values[0].left=ast.Name(id='current',ctx=ast.Load())
strict=node(n,'NativePaperWork','check');test=next(v.test for v in strict.body if isinstance(v,ast.If))
proof['original_strict_Root_predicate_preserved']=dump(root)==dump(test)
assert proof['original_strict_Root_predicate_preserved']
proof['strict_check_has_no_Return']=not any(isinstance(x,ast.Return)for x in ast.walk(strict))
assert proof['strict_check_has_no_Return']
proof['original_physical_and_calculation_nodes_unchanged']={}
for cls,names in [('',('prepare_native_paper_decision','prepare_native_paper_expiry','prepare_native_paper_states','prepare_native_paper_entry')),('NativePaperRiskRepository',('_account_physical','_account_journal_physical','_retire_accounted_work','expire_due_async'))]:
 for name in names:
  path=(cls,name)if cls else(name,)
  same=dump(node(o,*path))==dump(node(n,*path));assert same
  proof['original_physical_and_calculation_nodes_unchanged']['.'.join(path)]=same
po,pn=trees['paper'];proof['original_Store_custody_receipt_retirement_nodes_unchanged']={}
for name in ('_current_native_work','_verify_native_commit','_retire_native_commit','_publish_native_journal','_publish_native_system','_capture_native_work'):
 same=dump(node(po,'PaperRepository',name))==dump(node(pn,'PaperRepository',name));assert same
 proof['original_Store_custody_receipt_retirement_nodes_unchanged'][name]=same
oldpub=node(po,'PaperRepository','_publish_native_decision','publish')
newpub=node(pn,'PaperRepository','_publish_native_decision','publish')
def txns(p):return[v for v in ast.walk(p)if isinstance(v,ast.With)and any(ast.unparse(i.context_expr)=='writer.transaction()'for i in v.items)]
proof['original_Writer_FULL_body_and_transaction_write_guard_unchanged']=[dump(x)for x in txns(oldpub)]==[dump(x)for x in txns(newpub)]
assert proof['original_Writer_FULL_body_and_transaction_write_guard_unchanged']
ret=node(n,'NativePaperWork','check_returned')
auth=next(x.lineno for x in ast.walk(ret)if isinstance(x,ast.Call)and ast.unparse(x.func)=='self._backend._returned')
getters=[x.lineno for x in ast.walk(ret)if isinstance(x,ast.Attribute)and isinstance(x.value,ast.Name)and x.value.id=='result']
proof['actual_return_registry_before_result_field_getters']=auth<min(getters)
assert proof['actual_return_registry_before_result_field_getters']
proof['pregetter_original_issued_before_new_helpers']={}
for name in ('check','check_prewrite','stale_decision','check_returned'):
 f=node(n,'NativePaperWork',name);calls=[x for x in ast.walk(f)if isinstance(x,ast.Call)]
 issued=next(x.lineno for x in calls if ast.unparse(x.func)=='NativePaperWork._issued')
 borrow=[x.lineno for x in calls if ast.unparse(x.func)in('NativePaperWork._check_lifetime','NativePaperWork.check','NativePaperWork._metadata_stale')]
 same=issued<min(borrow);assert same
 proof['pregetter_original_issued_before_new_helpers'][name]=same
to,tn=trees['primary_effect_receiver']
oldnodes={v.name:v for v in to.body if isinstance(v,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
newnodes={v.name:v for v in tn.body if isinstance(v,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
changed=[name for name,v in oldnodes.items()if dump(v)!=dump(newnodes[name])]
assert changed==['_observe_original_lifetime_refusal']
obs=copy.deepcopy(oldnodes[changed[0]])
for x in ast.walk(obs):
 if isinstance(x,ast.Assign)and ast.unparse(x.targets[0])=='(work, owner)':
  assert ast.unparse(x.value)=="(local['self'], local['owner'])"
  x.value=ast.parse('local["self"], local["self"]._owner',mode='eval').body
assert dump(obs)==dump(newnodes[changed[0]])
proof['old_test_nodes_preserved_except_exact_diagnostic_owner_operand']=True
newtests=sorted(name for name in newnodes.keys()-oldnodes.keys()if name.startswith('test_'))
assert newtests==['test_genuine_prewrite_metadata_stale_has_no_full_retires_and_recollects_current_decision']
proof['new_selectors']=[files['primary_effect_receiver']+'::'+name for name in newtests]
for tree in (to,tn):
 for c in ast.walk(tree):
  if isinstance(c,ast.Call)and isinstance(c.func,ast.Attribute)and c.func.attr=='parametrize'and c.args and isinstance(c.args[0],ast.Constant)and isinstance(c.args[0].value,str):
   assert 'request'not in c.args[0].value.replace(' ','').split(',')
proof['literal_parametrize_reserved_request_check']='PASS_AST_ONLY'
proof['physical_source_untouched']={rel:hashlib.sha256((w/rel).read_bytes()).hexdigest()==hashlib.sha256((E/f'original_{key}.py').read_bytes()).hexdigest()for key,rel in files.items()}
assert all(proof['physical_source_untouched'].values())
patch=''.join(''.join(difflib.unified_diff(a.splitlines(True),b.splitlines(True),fromfile='a/'+files[key],tofile='b/'+files[key]))for key,(a,b)in texts.items())
(E/'PREWRITE_STALE_REPAIR.patch').write_bytes(patch.encode())
proof['patch_sha256']=hashlib.sha256(patch.encode()).hexdigest()
proof['source_freeze_sha256']=hashlib.sha256((E/'SOURCE_FREEZE.json').read_bytes()).hexdigest()
proof['at']=datetime.datetime.now(datetime.UTC).isoformat()
proof['status']='STATIC_SOURCE_PROOF_ONLY_RUNTIME_UNRUN'
(E/'SOURCE_PROOF.json').write_bytes((json.dumps(proof,indent=2)+'\n').encode())
print(json.dumps(proof,indent=2))
