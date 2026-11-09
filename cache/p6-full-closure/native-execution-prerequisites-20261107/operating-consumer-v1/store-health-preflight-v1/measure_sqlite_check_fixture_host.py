"""HOST stdlib SQLite DATA-only feasibility, not a native Store/gate test."""
import hashlib
import json
import platform
import sqlite3
from pathlib import Path

Q = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/operating-consumer-v1/store-health-preflight-v1')
with sqlite3.connect(':memory:', autocommit=True) as connection:
    connection.execute('CREATE TABLE integrity_probe(value INTEGER CHECK(value>0))')
    positive = connection.execute('PRAGMA quick_check').fetchall()
    connection.execute('PRAGMA ignore_check_constraints=ON')
    connection.execute('INSERT INTO integrity_probe VALUES(-1)')
    connection.execute('PRAGMA ignore_check_constraints=OFF')
    negative = connection.execute('PRAGMA quick_check').fetchall()
    connection.execute('DELETE FROM integrity_probe')
    restored = connection.execute('PRAGMA quick_check').fetchall()
assert positive == [('ok',)] and negative == [('CHECK constraint failed in integrity_probe',)] and restored == positive
result = {
    'grade': 'HOST_STDLIB_DATA_FEASIBILITY_ONLY_NOT_NATIVE_STORE_OR_CAUSAL_GATE',
    'python': platform.python_version(), 'sqlite': sqlite3.sqlite_version,
    'positive': positive, 'negative': negative, 'restored': restored,
    'no_product_or_test_imports': True, 'database': 'private :memory: only',
    'actual_Store_reopen_original_then_remedy': 'UNRUN; must qualify exact native open/migrate/audit before target and original file checks',
    'purpose': 'A real SQLite logical constraint failure can exercise quick_check without relying on a corrupt header that refuses earlier during original open pragmas',
}
path = Q / 'HOST_SQLITE_CHECK_FIXTURE_FEASIBILITY.json'
path.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'result': result, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}))
