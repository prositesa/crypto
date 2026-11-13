from pathlib import Path
import hashlib,json
E=Path(__file__).parent
assert json.loads((E/'SOURCE_PROJECTION_R2.json').read_text(encoding='utf-8'))['status']=='PASS_SOURCE_SCOPE_ONLY'
paths=('src/trader/risk/native_paper.py','src/trader/store/repos/paper.py','tests/unit/service/test_native_paper_query_lifecycle.py')
expected={p:hashlib.sha256((E/'candidate'/p).read_bytes()).hexdigest()for p in paths}
t=(E/'RUN_MYPY1.py').read_text(encoding='utf-8');a=t.index('EXPECTED=');b=t.index('def sha',a);t=t[:a]+'EXPECTED='+repr(expected)+'\n\n'+t[b:]
t=t.replace('MYPY1','MYPY2').replace('Ruff RED1 remains unqualified and preserved','three-builder amendment31750353; source2 STATIC2 and test STATIC1 PASS with exact body/raw inverse R2 before typing')
(E/'RUN_MYPY2.py').write_text(t,encoding='utf-8')
print('Prepared Mypy2 exact',expected)
