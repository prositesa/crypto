from pathlib import Path
import ast, copy, json, hashlib
P=Path(__file__).parent
old=ast.parse((P/"SYSTEM_OWNER_PROTOCOL_BEFORE_0.py").read_text(encoding="utf-8"))
new=ast.parse(Path("src/trader/store/repos/execution.py").read_text(encoding="utf-8")); t=copy.deepcopy(new)
SYS={"OMS_SYSTEM_QUERY_ORDER_RECONCILED","SYSTEM_ORDER_NOT_SENT"}
modules={"trader.store.repos.order_machine","trader_domain.contract_family","trader_domain.exchange_models","trader_domain.guard_wire"}
names={"trader_domain.exec_ids":{"Ownership"},"trader_domain.exec_machine":{"LocalAction","LocalEvidence","OrderRecord","apply_evidence"},"trader_domain.venue_models":{"VenueFill"}}
body=[]; removed=[]
for n in t.body:
    if isinstance(n,ast.FunctionDef) and n.name.startswith("_ownership_system_"):removed.append(n.name);continue
    if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id.startswith("_SYSTEM_OWNERSHIP_") for x in n.targets):continue
    if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id.startswith("_SYSTEM_OWNERSHIP_"):continue
    if isinstance(n,ast.TypeAlias) and isinstance(n.name,ast.Name) and n.name.id=="_SystemOwnershipSnapshot":continue
    if isinstance(n,ast.ImportFrom):
        if n.module in modules:continue
        if n.module in names:n.names=[x for x in n.names if x.name not in names[n.module]]
    body.append(n)
t.body=body
class Inverse(ast.NodeTransformer):
    routes=0; actions=0; history=0
    def visit_If(self,n):
        n=self.generic_visit(n); x=n.test
        if isinstance(x,ast.Compare) and isinstance(x.left,ast.Name) and x.left.id=="action" and len(x.ops)==1 and len(x.comparators)==1:
            c=x.comparators[0]
            if isinstance(x.ops[0],ast.Eq) and isinstance(c,ast.Constant) and c.value in SYS:self.routes+=1;return n.orelse
            if isinstance(c,ast.Set):
                values={z.value for z in c.elts if isinstance(z,ast.Constant)}
                if isinstance(x.ops[0],ast.NotIn) and SYS<=values:c.elts=[z for z in c.elts if not(isinstance(z,ast.Constant) and z.value in SYS)];self.actions+=1
                elif isinstance(x.ops[0],ast.In) and values==SYS|{"OMS_QUERY_ORDER_RECONCILED"}:n.test=ast.Compare(left=x.left,ops=[ast.Eq()],comparators=[ast.Constant("OMS_QUERY_ORDER_RECONCILED")]);self.history+=1
        return n
v=Inverse();t=v.visit(t);assert (v.routes,v.actions,v.history)==(2,1,1)
assert ast.dump(old,include_attributes=False)==ast.dump(t,include_attributes=False)
tb=(P/"SYSTEM_OWNER_PROTOCOL_BEFORE_1.py").read_bytes();ta=Path("tests/unit/execution/test_ownership_supplier.py").read_bytes();assert ta.startswith(tb)
a,b=ast.parse(tb.decode("utf-8")),ast.parse(ta.decode("utf-8"))
assert ast.dump(ast.Module(body=b.body[:len(a.body)],type_ignores=[]),include_attributes=False)==ast.dump(a,include_attributes=False)
newtests=b.body[len(a.body):];count=0
for n in newtests:
    assert isinstance(n,ast.FunctionDef)
    for dec in n.decorator_list:
        if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=="parametrize":
            params=ast.literal_eval(dec.args[0]);assert "request" not in (params.split(",") if isinstance(params,str) else params);count+=len(ast.literal_eval(dec.args[1]))
report={"grade":"SOURCE_WIP_WHOLE_INVERSES_EXACT","parent":"3e611ba711e8cf71af248f9b7e57bbfaf818412e","newhelpers":removed,"whole_product_inverse":"EXACT after2routes/2actions/1ctxcallsite+newimports/helpers/codecs inverted; alloldPRIMARYandothernodes exact","whole_test_prefix":"BYTE+AST EXACT","new_test_nodes":[n.name for n in newtests],"literal_new_cases":count,"source_sha256":hashlib.sha256(Path("src/trader/store/repos/execution.py").read_bytes()).hexdigest(),"test_sha256":hashlib.sha256(ta).hexdigest(),"scope_limits":"V1/V2 historicalSQL DATA only; actualV2nativehealthy/causalcontrols remainupstreamdependent andUNRUN; noSourceRoot/default/full/phase acceptance"}
f=P/"SYSTEM_OWNER_PROTOCOL_WHOLE_INVERSE.json";f.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8");print(hashlib.sha256(f.read_bytes()).hexdigest())
