"""Cache-only local first-publication lock and genuine concurrent-owner control."""
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
prior = here / 'import-runtime-v19'
assert hashlib.sha256((prior/'candidate.json').read_bytes()).hexdigest() == '60006550801389c9eb7cd4e1747246f63c543e1c939b959903ef43fdc21819ef'
proof = json.loads((prior/'candidate.json').read_bytes())
assert not (here/'import-runtime-v20').exists()
base = here/'import-runtime-v20/source'
for name, row in proof['paths'].items():
    old_path = prior/'source'/name
    assert hashlib.sha256(old_path.read_bytes()).hexdigest() == row['candidate_sha256']
    text = old_path.read_text(encoding='utf-8')
    if name == 'src/trader/risk/memory_store.py':
        anchor = '    operations: _GuardOperations | None = None\n'
        assert text.count(anchor) == 1
        text = text.replace(anchor, '    binding_lock = Lock()\n' + anchor)
        for start, end in (
            ('        nonlocal operations\n', '\n    def read() -> _GuardOperations:'),
            ('    def read() -> _GuardOperations:\n', '\n    return bind, read'),
        ):
            at = text.index(start) + len(start)
            stop = text.index(end, at)
            body = text[at:stop].rstrip('\n')
            text = text[:at] + '        with binding_lock:\n' + ''.join('    '+line+'\n' for line in body.splitlines()) + text[stop:]
    elif name == 'tests/unit/ctl/test_native_guard_policy_binding.py':
        text += '''

def test_first_concurrent_paper_and_simulation_owners_share_original_metadata() -> None:
    code = """
from threading import Barrier, Thread
from trader.risk import memory_store as memory
from trader.risk import paper_guard
from trader_domain.risk_intent import RiskBook
from tests.unit.ctl import test_native_risk_config_source as native_risk
try:
    memory._READ_GUARD_COMMIT_OPERATIONS()
except memory.InvalidCommit:
    pass
else:
    raise AssertionError('fresh process has no constructed guard owner yet')
start = Barrier(3)
answers, errors = [], []
def build(book):
    try:
        start.wait(timeout=15)
        runtime = native_risk._runtime(book=book)
        assert runtime.guard is not None
        answers.append((runtime, memory._READ_GUARD_COMMIT_OPERATIONS()))
    except BaseException as error:
        errors.append(type(error).__name__)
threads = [Thread(target=build, args=(book,), daemon=True)
           for book in (RiskBook.PAPER, RiskBook.SIMULATION)]
for thread in threads:
    thread.start()
start.wait(timeout=15)
for thread in threads:
    thread.join(timeout=15)
assert not any(thread.is_alive() for thread in threads)
assert errors == [], errors
assert len(answers) == 2
original = memory._READ_GUARD_COMMIT_OPERATIONS()
assert all(answer[1] is original for answer in answers)
assert {answer[0].genesis.book for answer in answers} == {RiskBook.PAPER, RiskBook.SIMULATION}
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, timeout=60, check=False
    )
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout == b""
'''
    compile(text, name, 'exec')
    path = base/name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8', newline='\n')
    row['candidate_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
proof['status'] = 'CACHE_ONLY_LOCAL_BIND_READ_LOCK_PENDING_REVIEW_AND_RUNTIME'
proof['prior_candidate_sha256'] = hashlib.sha256((prior/'candidate.json').read_bytes()).hexdigest()
proof['peer_nonclear_sha256'] = '9d628ae60f1bde04ad6e4a8ee6c75fa221c192b3604ad2d0741a730db10ba861'
proof['correction'] = 'One private native Lock retained inside factory; bind check/type/first publication and read serialized. Same identities return without replacing tuple; no caller/source callback under lock. New genuine first concurrent PAPER/SIM construction control, total4newcases; not a forced-schedule proof or a lock-removal mutation kill claim.'
out = base.parent/'candidate.json'
out.write_text(json.dumps(proof, indent=2)+'\n', encoding='utf-8')
print(json.dumps({'candidate':str(out),'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'actual_source_changed':False}))
