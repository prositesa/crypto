from pathlib import Path
import ast
import json

p = Path('tests/unit/store/test_e4_journal.py')
s = p.read_text(encoding='utf-8')
s = s.replace('from trader.store.journal_db import DbJournal, key_text', 'from trader.store.journal_db import DbJournal, key_text\nfrom trader.store.migrate import MigrationError')
a = s.index('def test_native_dispatch_key_constraint_is_independent_and_rolls_back_sql_duplicate(')
b = s.index('\n\n@pytest.mark.parametrize', a)
old = s[a:b]
body = old[old.index('    record ='):]
new = '''def test_native_dispatch_key_constraint_is_independent_and_rolls_back_sql_duplicate(
    data_dir: Path, clock: ManualClock,
) -> None:
    """M5-07: native creation is part of this call-phase uniqueness witness."""
    try:
        owner = WriterThread(core_database_settings(data_dir, busy_timeout_ms=500), clock)
    except (sqlite3.Error, MigrationError) as failure:
        pytest.fail(f"native dispatch schema admission failed: {type(failure).__name__}")
    try:
''' + ''.join('    ' + line + '\n' for line in body.splitlines()) + '''    finally:
        owner.close()
'''
p.write_bytes((s[:a] + new + s[b:]).encode('utf-8'))
p = Path('tests/hardening/h5/rows/exec.json')
rows = json.loads(p.read_text(encoding='utf-8'))
engine = Path('src/trader/execution/engine.py').read_text(encoding='utf-8')
tree = ast.parse(engine)
cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'ExecEngine')
public = next(n for n in cls.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'resume')
inner = next(n for n in cls.body if isinstance(n, ast.AsyncFunctionDef) and n.name == '_resume')
guard = next(n for n in inner.body if isinstance(n, ast.If))
anchor = ''.join(engine.splitlines(keepends=True)[public.lineno-1:guard.end_lineno])
needle = '        if self._submitted:\n            raise ExecEngineError("EXEC_RESUME_AFTER_SUBMIT")\n'
assert anchor.count(needle) == 2 and engine.count(anchor) == 1
for row in rows:
    if row['id'] == 'M5-04':
        row['anchor'], row['replacement'] = anchor, anchor.replace(needle, '')
        row['note'] += ' Current public resume and inner _resume both enforce this same submitted invariant. This exact-span mutation removes only those two guards; every other AST node is preserved. The original public in-flight killer remains unchanged.'
    if row['id'] == 'M5-07':
        row['note'] += ' Current migration 0005 makes order_machine.dk reference dispatch.dk. Native owner creation is now inside the call-phase witness; actual schema refusal is a call assertion before the unchanged independent duplicate-SQL and rollback oracles. The earlier no-FK statement above is historical and superseded.'
p.write_bytes((json.dumps(rows, indent=2, ensure_ascii=False) + '\n').encode('utf-8'))
