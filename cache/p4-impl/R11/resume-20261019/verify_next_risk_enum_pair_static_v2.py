import ast,hashlib,json
from pathlib import Path
R=Path(__file__).resolve().parents[4];H=Path(__file__).resolve().parent;D=H/'next-risk-projection-origin-enum-repair-v1';sha=lambda x:hashlib.sha256(x).hexdigest();out={}
for rel,cn,expect,count in [('src/trader/admin/ctl/virtual_account.py','native.candidate.py',23,0),('tests/unit/ctl/test_paper_config_wiring.py','native-test.candidate.py',53,322)]:
 a=(R/rel).read_bytes();b=(D/cn).read_bytes();ta=ast.parse(a);tb=ast.parse(b);defs=lambda t:{x.name:x for x in t.body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))};da=defs(ta);db=defs(tb);assert len(da)==expect
 for name,node in da.items():
  assert name in db and ast.dump(node,include_attributes=False)==ast.dump(db[name],include_attributes=False),name
  assert ast.get_source_segment(a.decode(),node)==ast.get_source_segment(b.decode(),db[name]),name
 assert sum(isinstance(x,ast.Assert) for x in ast.walk(ta))==count
 if rel.startswith('src/'):
  assert len(ta.body)==len(tb.body);changes=[]
  for x,y in zip(ta.body,tb.body,strict=True):
   if ast.dump(x,include_attributes=False)!=ast.dump(y,include_attributes=False):
    assert isinstance(x,ast.Assign) and len(x.targets)==1 and isinstance(x.targets[0],ast.Name)
    changes.append(x.targets[0].id)
  assert changes==['_NATIVE_METHOD_NAMES','_NATIVE_DISPATCH'];assert set(da)==set(db)
 else:
  extra=[x for x in tb.body if isinstance(x,ast.ImportFrom) and x.module=='trader.config.vocab']
  assert len(extra)==1 and [(x.name,x.asname) for x in extra[0].names]==[('ActorKind',None),('KeyClass',None)]
  kept=[x for x in tb.body if x is not extra[0]]
  assert len(kept)==len(ta.body)+1
  assert ast.dump(ast.Module(body=kept[:-1],type_ignores=[]),include_attributes=False)==ast.dump(ta,include_attributes=False)
  assert set(db)-set(da)=={'test_actual_loader_return_risk_origin_enum_dispatch_cannot_donate_metadata'}
  changes=['one exact ActorKind/KeyClass import from trader.config.vocab','appended one four-case real-loader test']
 out[rel]={'before':sha(a),'after':sha(b),'oldDefinitions':len(da),'oldAssertions':count,'allOldDefinitionASTAndSourceExact':True,'changes':changes}
p=H/'next-risk-projection-enum-root-preservation-v1.json'
with p.open('x',encoding='utf8') as f:json.dump(out,f,indent=2);f.write(chr(10))
print(json.dumps({'sha256':sha(p.read_bytes()),'files':out}))
