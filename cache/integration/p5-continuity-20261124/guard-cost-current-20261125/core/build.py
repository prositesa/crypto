"""Create one diagnostic fixture from exact Root23 plus retained c577 observer."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT=Path(__file__).resolve().parent
BASE='23badcc74eb361c8c6d1c1d0af2a662e5a44bc01'
REL='tests/unit/service/test_native_paper_fill_protection.py'
RETAINED=ROOT/'.cache/p5-workers/guard-inner-current-20261125'/REL
before=subprocess.check_output(['git','show',f'{BASE}:{REL}'],cwd=ROOT)
assert (ROOT/REL).read_bytes()==before
old=RETAINED.read_text(encoding='utf-8')
start=old.index('class _InnerDiagnostic:')
end=old.index('@pytest.fixture\ndef protection_cause(',start)
observer=(OUT/'observer.py.txt').read_text(encoding='utf-8')
text=old[:start]+observer+'\n\n'+old[end:]

def replace_once(old,new):
    global text
    assert text.count(old)==1,old[:100]
    text=text.replace(old,new)

replace_once('import asyncio\nimport json\n','''import asyncio
import cProfile
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from time import perf_counter_ns, thread_time_ns
''')
replace_once('from trader.execution.guard import Guard, GuardJob, GuardResult\n','from trader.execution.guard import Guard, GuardJob, GuardResult\n')
replace_once('from trader_domain.outcomes import OutcomeClass','from trader_domain.outcomes import ClassifiedWriteOutcome, OutcomeClass')
replace_once('from trader_domain.venue_models import AlgoRequest, OrderRequest','from trader_domain.venue_models import AlgoRequest, CancelRequest, OrderRequest, VenueAlgo, VenueOrder')
replace_once('    from collections.abc import Iterator\n','''    from collections.abc import Callable, Iterator
    from concurrent.futures import Future
    from types import FrameType

''')
replace_once('    from trader.store.repos.paper_protection import PaperProtectionOrigin',
             '    from trader.execution.system import SystemReport\n    from trader.store.repos.paper_protection import PaperProtectionOrigin')
replace_once('    diagnostic = _InnerDiagnostic()\n','''    diagnostic = _InnerDiagnostic()
    diagnostic.observe(lambda: diagnostic.sample_native("FIXTURE_START"))
''')
replace_once('''    def economic_call(source: Any, venue: Any) -> Any:
        return diagnostic.captured_economic(source, venue)

''','''    def economic_call(source: Any, venue: Any) -> Any:
        return diagnostic.captured_economic(source, venue)

    def executor_call[T](
        executor: ThreadPoolExecutor, function: Callable[..., T], /, *args: Any, **kwargs: Any
    ) -> Future[T]:
        return diagnostic.captured_executor_submit(executor, function, *args, **kwargs)

''')
replace_once('    plan = plan_protection\n','''    monkeypatch.setattr(ThreadPoolExecutor, "submit", executor_call)
    plan = plan_protection
''')
replace_once('''    finally:
        diagnostic.emit_guard_result()
''','''    finally:
        diagnostic.observe(lambda: diagnostic.sample_native("FIXTURE_END"))
        diagnostic.emit_guard_result()
''')
ast.parse(text,filename=REL)
for prefix,data in (('before',before),('candidate',text.encode('utf-8'))):
    target=OUT/prefix/REL
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(data)
(OUT/'AUTHORING.json').write_text(json.dumps({'base':BASE,'paths':[REL],'before_sha256':hashlib.sha256(before).hexdigest(),'retained_c577_fixture_sha256':hashlib.sha256(RETAINED.read_bytes()).hexdigest(),'scope':'DIAGNOSTIC_FIXTURE_ONLY; no product/runtime/gate or latencyfix','candidate_before_format_sha256':hashlib.sha256(text.encode()).hexdigest()},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'path':REL,'base':BASE,'output':str(OUT)}))
