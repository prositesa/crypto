from pathlib import Path
import ast
P=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/proposal')
p=P/'target/src/trader/store/runtime.py';s=p.read_text(encoding='utf-8');lines=s.splitlines(keepends=True)
cl=next(n for n in ast.parse(s).body if isinstance(n,ast.ClassDef) and n.name=='ExecutionStoreRuntime');fn=next(n for n in cl.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='read_core_schema')
loops=[n for n in fn.body if isinstance(n,ast.For) and isinstance(n.iter,ast.Name) and n.iter.id=='_RELEASE_SCHEMA_READER_TABLE'];assert len(loops)==2
check='''        proof = _RELEASE_READER_CHECK_ORIGIN
        if (
            _RELEASE_READER_CHECK is not proof
            or _release_reader_current is not proof[0]
            or proof[0].__code__ is not proof[1]
            or proof[0].__globals__ is not proof[2]
            or proof[0].__closure__ is not proof[3]
            or not proof[0]()
        ):
            return None
'''
for node in reversed(loops):
    a=sum(map(len,lines[:node.lineno-1]));b=sum(map(len,lines[:node.end_lineno]));s=s[:a]+check+s[b:]
s=s.replace('            or not started < deadline_ns <= started + budget * NS_PER_MS\n','            or not started < deadline_ns <= started + budget * NS_PER_MS\n            or deadline_ns - started < NS_PER_MS\n',1)
s=s.replace('        if remaining_ms <= 0:\n            return None\n','',1)
s=s.replace('''        def current() -> None:
            observed = self.schema_read_context()
'''.replace('+',''),'''        def current() -> None:
            proof = _RELEASE_READER_CHECK_ORIGIN
            if (
                _RELEASE_READER_CHECK is not proof
                or _release_reader_current is not proof[0]
                or proof[0].__code__ is not proof[1]
                or proof[0].__globals__ is not proof[2]
                or proof[0].__closure__ is not proof[3]
                or not proof[0]()
            ):
                raise TimeoutError("SCHEMA_READER_DEFINITION_CHANGED")
            observed = self.schema_read_context()
'''.replace('+',''),1)
s+='''\n\ndef _release_reader_current() -> bool:
    if _RELEASE_SCHEMA_READER_TABLE is not _RELEASE_SCHEMA_READER_ORIGIN:
        return False
    return all(
        globals().get(binding) is kind
        and vars(kind).get(name) is operation
        and type(operation) is FunctionType
        and operation.__code__ is code
        and operation.__globals__ is namespace
        and operation.__closure__ is cells
        for binding, kind, name, operation, code, namespace, cells in _RELEASE_SCHEMA_READER_TABLE
    )


_RELEASE_READER_CHECK = (
    _release_reader_current,
    _release_reader_current.__code__,
    _release_reader_current.__globals__,
    _release_reader_current.__closure__,
)
_RELEASE_READER_CHECK_ORIGIN = _RELEASE_READER_CHECK
'''
ast.parse(s);p.write_text(s,encoding='utf-8',newline='')
p=P/'target/src/trader/sys/service/admin_reads.py';s=p.read_text(encoding='utf-8');needle='''        if isinstance(checked, ReleaseSchemasRequest):
            return await self._schemas_status()
'''.replace('+','')
replace='''        if isinstance(checked, ReleaseSchemasRequest):
            proof = _SCHEMA_CHECK_ORIGIN
            if (
                _SCHEMA_CHECK is not proof
                or _schema_operations_current is not proof[0]
                or proof[0].__code__ is not proof[1]
                or proof[0].__globals__ is not proof[2]
                or proof[0].__closure__ is not proof[3]
                or not proof[0]()
            ):
                return None
            return await self._schemas_status()
'''.replace('+','')
assert needle in s;s=s.replace(needle,replace,1);ast.parse(s);p.write_text(s,encoding='utf-8',newline='')
print('Reader/checker finite origin before first dispatch and after await; AST parse PASS')
