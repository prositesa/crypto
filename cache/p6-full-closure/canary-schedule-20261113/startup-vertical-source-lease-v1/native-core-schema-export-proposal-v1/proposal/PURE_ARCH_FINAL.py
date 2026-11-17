from pathlib import Path
import ast,json,hashlib
from datetime import datetime,timezone
P=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/proposal');T=P/'target';p=T/'tests/architecture/test_tripwires.py'
s=p.read_text(encoding='utf-8');tree=ast.parse(s)
names={'_release_schema_method','_assert_release_schema_read_contract','_assert_release_schema_retained_budget','_assert_release_schema_native_retirement'}
nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names];assert len(nodes)==len(names)
namespace={'ast':ast};exec(compile(ast.Module(body=nodes,type_ignores=[]),'<original-architecture-AST-only>','exec'),namespace)
paths={'wire':'src/trader_domain/admin_wire.py','runtime':'src/trader/store/runtime.py','reads':'src/trader/sys/service/admin_reads.py','composition':'src/trader/sys/service/admin_composition.py','app':'src/trader/sys/service/app.py'}
sources={key:(T/path).read_text(encoding='utf-8') for key,path in paths.items()}
guards=[namespace[name] for name in sorted(names) if name.startswith('_assert_')]
rows=[]
for label,data in [('original',sources),('normalized',{k:ast.unparse(ast.parse(v)) for k,v in sources.items()})]:
    for guard in guards:guard(data)
    rows.append({'positive':label,'result':'PASS'})
mutations={
 'peer':('wire','frozenset({ROOT_UID})','frozenset({ROOT_UID, PORTAL_UID})'),
 'writer':('runtime','await WriterThread.read_snapshot(owner, capture, timeout_ms=remaining_ms)','owner.schema_fact()'),
 'deadline':('reads','await self._market(deadline)','await self._market(deadline + self._context[4] * NS_PER_MS)'),
 'inline_market':('reads','job.start(self.runtime.market_schema_fact, deadline_ns=deadline)','self.runtime.market_schema_fact()'),
 'retirement':('composition','(self._schemas, *self._jobs)','tuple(self._jobs)'),
 'checker_order':('reads','or not proof[0]()','or not True'),
}
for label,(key,old,new) in mutations.items():
    data=sources.copy();assert old in data[key],label;data[key]=data[key].replace(old,new);ast.parse(data[key])
    refused=False
    try:
        for guard in guards:guard(data)
    except (AssertionError,ValueError):refused=True
    assert refused,label;rows.append({'causal_mutant':label,'result':'REFUSED'})
out={'at':datetime.now(timezone.utc).isoformat(),'status':'PURE_ORIGINAL_ARCH_AST_GUARD_ONLY_NO_PRODUCT_EXECUTION','rows':rows,'source_pins':{path:hashlib.sha256((T/path).read_bytes()).hexdigest() for path in paths.values()},'guard_source_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'scope':'Execute only selected original AST architecture helper definitions in stdlib ast/builtins namespace. Product sources are parsed only. No imports/product execution/pytest/runtime/native/gate result.'}
target=P/'PURE_ARCH_RESULT_v2.json';assert not target.exists();target.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');print(json.dumps(out,indent=2))
