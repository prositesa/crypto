import ast,copy,hashlib,json,subprocess
from pathlib import Path
BASE='a119bc98bf81673427c5124189ab92399d525611'
FILES={
'src/trader/store/repos/paper.py':'PaperRepository.verify_economic_commit',
'src/trader/risk/native_paper.py':'NativePaperRiskRepository._account_economic_physical',
'src/trader/sys/service/paper_financial_source.py':'NativePaperFinancialSource.primary_order_data',
'src/trader/store/repos/paper_risk.py':'PaperRiskRepository.check_primary_core_projection',
}
def dump(n):return ast.dump(n,include_attributes=False)
def funcs(raw):
 out={}
 def walk(n,prefix=''):
  for c in ast.iter_child_nodes(n):
   if isinstance(c,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
    name=prefix+c.name
    if not isinstance(c,ast.ClassDef):out[name]=c
    walk(c,name+'.')
   else:walk(c,prefix)
 walk(ast.parse(raw));return out

def condition(fn,message):
 return next(n for n in ast.walk(fn) if isinstance(n,ast.If) and any(isinstance(r,ast.Raise) and message in ast.unparse(r) for r in n.body))
def expr(text):return ast.parse(text,mode='eval').body
report={'base':BASE,'scope':'exact FOUR product-node repair inverses, source-only; no native/PG','files':{}}
for f,name in FILES.items():
 oldraw=subprocess.check_output(['git','show',BASE+':'+f]);newraw=Path(f).read_bytes();a=funcs(oldraw.decode('utf-8'));b=funcs(newraw.decode('utf-8'))
 changed=[n for n in a if dump(a[n])!=dump(b[n])]
 assert changed==[name],(f,changed)
 old=a[name];inv=copy.deepcopy(b[name])
 if name.endswith('verify_economic_commit'):
  oi=condition(old,'PAPER_ECONOMIC_ORIGINAL_UNCHANGED_PAIR_REQUIRED');ni=condition(inv,'PAPER_ECONOMIC_ORIGINAL_UNCHANGED_PAIR_REQUIRED')
  expected='value.operation != "ECONOMIC" or value.risk_codec != "UNCHANGED" or value.parent_publication_id != full.machine_before.publication_id or type(full.machine_before.publication_id) is not str or len(full.machine_before.publication_id) != digest_length or any(c not in "0123456789abcdef" for c in full.machine_before.publication_id) or type(receipt.publication.event_id) is not str or len(receipt.publication.event_id) != digest_length or any(c not in "0123456789abcdef" for c in receipt.publication.event_id) or receipt.publication.event_id == full.machine_before.publication_id or full.machine_before.risk_digest != full.previous_digest or receipt.source.risk_publication_id != receipt.publication.event_id or receipt.machine.publication_id != receipt.publication.event_id or receipt.machine.risk_digest != full.previous_digest'
  assert dump(ni.test)==dump(expr(expected));ni.test=copy.deepcopy(oi.test)
  inv.body=[n for n in inv.body if not(isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='digest_length' and isinstance(n.value,ast.Constant) and n.value.value==64)]
  ret=next(n for n in inv.body if isinstance(n,ast.Return));oret=next(n for n in old.body if isinstance(n,ast.Return))
  assert len(ret.value.elts)==len(oret.value.elts)==8
  assert dump(ret.value.elts[2])==dump(expr('receipt.machine.risk_digest'))
  ret.value.elts[2]=copy.deepcopy(oret.value.elts[2])
 elif name.endswith('_account_economic_physical'):
  oi=condition(old,'native PAPER economic physical joins changed');ni=condition(inv,'native PAPER economic physical joins changed')
  values=ni.test.values
  start=next(i for i,n in enumerate(values) if dump(n)==dump(expr('previous != digest')))
  additions=[expr(t) for t in ['previous != digest','prior_machine.risk_digest != previous','not _digest_text(prior_machine.publication_id)','not _digest_text(machine.publication_id)','machine.publication_id == prior_machine.publication_id','source.risk_publication_id != machine.publication_id']]
  assert [dump(n) for n in values[start:start+len(additions)]]==[dump(n) for n in additions]
  values[start:start+len(additions)]=[expr(t) for t in ['previous == digest','source.risk_publication_id != digest','machine.publication_id != digest']]
  assert dump(ni.test)==dump(oi.test)
 else:
  on=next(n for n in ast.walk(old) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='expected' for t in n.targets))
  nn=next(n for n in ast.walk(inv) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='expected' for t in n.targets))
  source='request' if name.endswith('primary_order_data') else 'full'
  assert dump(nn.value)==dump(expr('{name: getattr('+source+', name) for name in OrderRequest.model_fields}'))
  nn.value=copy.deepcopy(on.value)
  if source=='request':
   oi=condition(old,'PAPER_PRIMARY_EXACT_CORE_DATA_REQUIRED');ni=condition(inv,'PAPER_PRIMARY_EXACT_CORE_DATA_REQUIRED')
   expected=expr('any(type(getattr(projected, name)) is not type(value) or getattr(projected, name) != value for name, value in expected.items())')
   indices=[i for i,n in enumerate(ni.test.values) if dump(n)==dump(expected)];assert len(indices)==1
   ni.test.values[indices[0]]=copy.deepcopy(oi.test.values[2])
 assert dump(inv)==dump(old),name
 tree=ast.parse(newraw.decode('utf-8'))
 class Revert(ast.NodeTransformer):
  def visit_FunctionDef(self,n):
   if n.lineno==b[name].lineno and n.name==b[name].name:return inv
   return self.generic_visit(n)
  def visit_AsyncFunctionDef(self,n):return self.generic_visit(n)
 assert dump(Revert().visit(tree))==dump(ast.parse(oldraw.decode('utf-8'))),('whole module inverse',f)
 report['files'][f]={'sha256':hashlib.sha256(newraw).hexdigest(),'changed_only':name,'old_function_count':len(a),'all_other_old_functions_exact':True,'whole_module_AST_inverse_exact':True}
paths=subprocess.check_output(['git','-c','core.fsmonitor=false','diff','--name-only',BASE,'--','src','tests'],text=True).splitlines()
assert set(paths)==set(FILES)|{'tests/unit/service/test_native_paper_primary_observed.py'},paths
assert subprocess.check_output(['git','-c','core.fsmonitor=false','diff',BASE,'--','tests/unit/service/test_native_paper_system_journal.py']).strip()==b''
report['all_other_product_and_old_SYSTEM_test_bytes_exact']=True
report['tests']='new genuine controls/source-only authored, all 12 still UNRUN; old SYSTEM assertions held'
Path(__file__).with_name('REPAIR_SOURCE_INVERSES.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print('FOUR exact product-node inverses; whole4module AST inverses and allother product/oldSYSTEM bytes EXACT')
