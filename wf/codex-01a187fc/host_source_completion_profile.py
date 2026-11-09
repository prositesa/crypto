from pathlib import Path
import __future__
import ast
import contextlib
from contextlib import contextmanager
import cProfile
import hashlib
import io
import json
import platform
import sys
import threading
from types import FunctionType

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-contract-price'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/source-profile-v1'
Q.mkdir(exist_ok=True)
s=(W/'tests/unit/service/test_native_paper_contract_prices.py').read_text(encoding='utf-8')
t=ast.parse(s); node=next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name=='_profile_source_completion')
lines=s.splitlines(keepends=True)
helper=''.join(lines[min([node.lineno]+[d.lineno for d in node.decorator_list])-1:node.end_lineno])
(Q/'HELPER.pyfrag').write_text(helper,encoding='utf-8')
failure=ValueError('HOST_SAME_SENTINEL')
def actual_child() -> int:
    return sum(i*i for i in range(5000))
class BinanceMarketSource:
    def _source_complete(self, *, fail: bool=False, recursive: bool=False) -> int:
        if recursive:self._source_complete()
        result=actual_child()
        if fail:raise failure
        return result
class Capture:
    def disabled(self):return contextlib.nullcontext()
namespace=dict(globals())
exec(compile(helper,str(Q/'HELPER.pyfrag'),'exec',flags=__future__.annotations.compiler_flag),namespace)
observe=namespace['_profile_source_completion']
before=tuple(sys.monitoring.get_tool(i) for i in range(6)); assert sys.getprofile() is None
cases=[]
for fail in (False,True):
    output=io.StringIO(); source=BinanceMarketSource()
    try:
        with contextlib.redirect_stdout(output), observe(Capture()):
            if fail:source._source_complete(fail=True)
            else:
                source._source_complete(recursive=True)
                worker=threading.Thread(target=source._source_complete)
                worker.start(); worker.join(5); assert not worker.is_alive()
                for _ in range(20):source._source_complete()
    except ValueError as caught:
        assert fail and caught is failure
    rows=[json.loads(line.split(' ',1)[1]) for line in output.getvalue().splitlines() if line.startswith('NATIVE_SOURCE_COMPLETION_PROFILE ')]
    assert len(rows)==1; report=rows[0]
    assert report['grade']=='DIAGNOSTIC_OVERHEAD_UNQUALIFIED'
    assert report['windows']==(1 if fail else 16)
    assert report['foreign_ignored']==(0 if fail else 1)
    assert report['tools_restored'] and len(report['rows'])<=20
    assert any(row['function']=='actual_child' for row in report['rows'])
    assert tuple(sys.monitoring.get_tool(i) for i in range(6))==before
    assert sys.getprofile() is None
    cases.append({'sentinel_identity_preserved':fail,'actual_recursive_and_foreign_worker':not fail,'report':report})
result={'grade':'HOST_STDLIB_API_ONLY_NO_PRODUCT_IMPORT_NATIVE_OR_AUTHORITY_PROOF','python':platform.python_version(),'helper_sha256':hashlib.sha256(helper.encode()).hexdigest(),'cases':cases}
(Q/'HOST_API.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'grade':result['grade'],'cases':len(cases),'helper_sha256':result['helper_sha256']}))
