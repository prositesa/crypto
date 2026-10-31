from pathlib import Path
import hashlib
import json
import subprocess
import sys

ROOT=Path('C:/Users/NSDAA/CRYPTO');HERE=ROOT/'.cache/p6-full-closure';p=HERE/'frozen_native.py';q=HERE/'frozen_native_sql_fixture_changed.py';s=p.read_text(encoding='utf-8');start=s.index('                # The sole parameter-id');end=s.index('            scope=matches[0].body',start)
replacement='''                assert selected[2] in {'DROP TABLE "order"-orders','DROP TABLE fill-fills'} and name=='test_native_sqlite_read_failure_is_translated_only_by_store'
                assert any(isinstance(n,ast.Constant) and n.value=='INTERRUPT SELECT' for n in ast.walk(matches[0])),selector
'''
assert not q.exists();q.write_text(s[:start]+replacement+s[end:],encoding='utf-8')
selectors=['tests/unit/service/test_admin_reads.py::test_native_sqlite_read_failure_is_translated_only_by_store[DROP TABLE "order"-orders]','tests/unit/service/test_admin_reads.py::test_native_sqlite_read_failure_is_translated_only_by_store[DROP TABLE fill-fills]']
why=dict(format='p5.current-SQL-fixture-affected-input.v1',helper_sha256=hashlib.sha256(q.read_bytes()).hexdigest(),selectors=selectors,reason='Journal fixture edit also added actual before/after no-write assertions and restored context to the two other parameter branches in the SAME changed function. Their old36 includes prior passes, but new assertions have not run; execute ONLY these two changed branches, keep already current journal1 and other34 passes. No product edit/full replay or new whole37 verdict.')
(Path(__file__).resolve().parent/'e17-read-service-composition-20261031/native-boundary-repair-v1/journal-fixture-v2/other-changed-qualification.json').write_text(json.dumps(why,indent=2)+'\n',encoding='utf-8')
subprocess.run([sys.executable,'-I','-B',str(q),'pytest',str(ROOT/'.cache/p5-journal-fix1'),'P5-SQL-OTHER-CHANGED-FIXTURES','B',*selectors],check=True)
