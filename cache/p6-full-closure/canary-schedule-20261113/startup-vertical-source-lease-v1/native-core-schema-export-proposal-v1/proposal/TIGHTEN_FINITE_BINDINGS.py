from pathlib import Path
import ast,json
from datetime import datetime,timezone
P=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/proposal')
p=P/'target/src/trader/sys/service/admin_reads.py'
s=p.read_text(encoding='utf-8')
s=s.replace('for kind, name, operation, code, namespace, cells in _SCHEMA_OPERATIONS:', 'for binding, kind, name, operation, code, namespace, cells in _SCHEMA_OPERATIONS:')
s=s.replace('vars(kind).get(name) is not operation', 'globals().get(binding) is not kind\n                or vars(kind).get(name) is not operation')
s=s.replace('(kind, name, operation, operation.__code__, operation.__globals__, operation.__closure__)', '(binding, kind, name, operation, operation.__code__, operation.__globals__, operation.__closure__)')
s=s.replace('for kind, name in (', 'for binding, kind, name in (')
for name in ('ExecutionStoreRuntime','MarketSchemaOwner','RetainedJob','SchemaReads'):
    s=s.replace('('+name+', "', '("'+name+'", '+name+', "')
s=s.replace('        for binding, kind, name, operation, code, namespace, cells in _SCHEMA_OPERATIONS:\n', '        if _SCHEMA_OPERATIONS is not _SCHEMA_OPERATIONS_ORIGIN:\n            raise AdminReadError("SCHEMA_DEFINITION_CHANGED")\n        for binding, kind, name, operation, code, namespace, cells in _SCHEMA_OPERATIONS:\n',1)
s=s.replace('        if isinstance(checked, ReleaseSchemasRequest) and self._schemas is not None:\n', '        if isinstance(checked, ReleaseSchemasRequest) and self._schemas is not None:\n            if _SCHEMA_OPERATIONS is not _SCHEMA_OPERATIONS_ORIGIN:\n                return None\n')
ast.parse(s);p.write_text(s,encoding='utf-8',newline='')
note={'at':datetime.now(timezone.utc).isoformat(),'preparation_failure_retained':'Initial inline -c finite-binding helper refused SyntaxError unexpected character after line continuation; no target write executed. Corrected using this saved UTF-8 script; no source/static/runtime success attributed to the refused helper.'}
(P/'PREPARATION_REFUSAL_INLINE_BINDING.json').write_text(json.dumps(note,indent=2)+'\n',encoding='utf-8')
print('Finite literal namespace bindings added; AST parse only PASS')
