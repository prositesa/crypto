from pathlib import Path
import ast,hashlib,json
from datetime import datetime,timezone
E=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1');P=E/'proposal';D=P/'dependency'
def sha(x):return hashlib.sha256(x).hexdigest()
def method(source,name):
    tree=ast.parse(source)
    owner=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='ExecutionStoreRuntime')
    node=next(n for n in owner.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name)
    lines=source.splitlines(keepends=True)
    return ''.join(lines[node.lineno-1:node.end_lineno])
name='src/trader/store/runtime.py';base=(P/'base'/name).read_text(encoding='utf-8');meta=(D/'meta-e557'/name).read_text(encoding='utf-8')
target=base.replace('from trader.store.journal_db import DbJournal\n','from trader.store.journal_db import DbJournal\nfrom trader.store.market_schema import MarketSchemaOwner, validate_market_settings\nfrom trader.store.market_schema import _Failures as _MarketCloseFailures\n')
assert target!=base
needle='        self._paper: WriterThread | None = None\n'
target=target.replace(needle,needle+'        self._market: MarketSchemaOwner | None = None\n        self._close_failure: BaseException | None = None\n        self._market_retirement_failure: BaseException | None = None\n',1)
for member in ('market_schema_fact','close'):
    target=target.replace(method(base,member),method(meta,member),1)
getter=method(meta,'market_schema_fact')
target=target.replace(getter,method(meta,'open_market_schema')+'\n\n'+getter,1)
ast.parse(target)
(D/'target'/name).write_text(target,encoding='utf-8',newline='')
(P/'target'/name).write_text(target,encoding='utf-8',newline='')
disposition={'at':datetime.now(timezone.utc).isoformat(),'status':'UNQUALIFIED_EXPLICIT_MINIMUM_META_ISLANDS_ON_P5_RUNTIME','runtime':{'base_sha256':sha(base.encode()),'meta_sha256':sha(meta.encode()),'target_sha256':sha(target.encode()),'applied':'Only original Meta2imports/3lifetime fields/open_market_schema method/market_schema_fact getter/close debt method; currentP5 health/R17/provider declarations/constructor otherfields and every othermethod unchanged','not_wholefile_replacement':True},'unapplied_conflicts':['src/trader/sys/service/app.py','tests/unit/service/test_app.py','tests/unit/store/test_execution_runtime.py'],'reason':'Meta app old startup/primary/cleanup conflicts with currentP5 retained startup/ResourceClose/nativeRoot/R17. Do not overwrite or silently integrate. app/test_app/test_execution_runtime remain originalP5. New schema producer tests may explicitly provision originalMeta owner before read; default startup remains None/HOLD untilP5 integration lease.','remaining_goal':'P5 composes exact metadata startup into current retained native startup, qualifies constructor/health/provider graph and old tests. Existing ResourceClose→factory.reap→Storeclose remains original.'}
for path in disposition['unapplied_conflicts']:
    raw=(P/'base'/path).read_bytes();(D/'target'/path).write_bytes(raw);(P/'target'/path).write_bytes(raw)
(D/'MINIMUM_DISPOSITION.json').write_text(json.dumps(disposition,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(disposition,ensure_ascii=False,indent=2))
