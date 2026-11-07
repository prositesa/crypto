import ast
import copy
import hashlib
import json
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from types import SimpleNamespace

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-system-startup-recovery'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/system-startup-recovery-v1/fresh-journal-identity-remedy-v1'
HEAD = 'dbccab5a894215c54af8fb9116cf1cea3c89b8cc'
TEST = 'tests/unit/service/test_system_startup_recovery.py'

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

assert git('rev-parse', 'HEAD').decode().strip() == HEAD
assert not git('status', '--porcelain')
Q.mkdir(parents=True, exist_ok=True)
out = Q / 'EXACT_ACCESSOR_AST_CAUSAL_MEASUREMENT.json'
assert not out.exists()
runtime = W / 'src/trader/store/runtime.py'
journal = W / 'src/trader/store/journal_db.py'
module = ast.parse(runtime.read_text(encoding='utf-8'))
kind = next(n for n in module.body if isinstance(n, ast.ClassDef) and n.name == 'ExecutionStoreRuntime')
getter = next(n for n in kind.body if isinstance(n, ast.FunctionDef) and n.name == 'journal')
assert len(getter.decorator_list) == 1 and isinstance(getter.decorator_list[0], ast.Name) and getter.decorator_list[0].id == 'property'
actual_journal = next(n for n in ast.parse(journal.read_text(encoding='utf-8')).body if isinstance(n, ast.ClassDef) and n.name == 'DbJournal')
assert not actual_journal.bases and not actual_journal.keywords
assert not any(isinstance(n, ast.FunctionDef) and n.name == '__new__' for n in actual_journal.body)
constructions: list[object] = []

@dataclass(eq=False)
class DeclaredDataJournal:
    owner: object
    timeout_ms: int

    def __post_init__(self) -> None:
        constructions.append(self)

namespace: dict[str, object] = {'DbJournal': DeclaredDataJournal}
probe = ast.Module(body=[ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0), ast.ClassDef(name='DeclaredDataRuntime', bases=[], keywords=[], body=[copy.deepcopy(getter)], decorator_list=[])], type_ignores=[])
exec(compile(ast.fix_missing_locations(probe), '<exact-property-ast-declared-DATA-dependencies>', 'exec'), namespace)
data_kind = namespace['DeclaredDataRuntime']
assert isinstance(data_kind, type)
data = data_kind()
owner_token = SimpleNamespace(clock=object())
data._lock = RLock()
data._core_owner = lambda: owner_token
data.journal_timeout_ms = 30_000
captured = SimpleNamespace(_journal=data.journal)
actor = SimpleNamespace(_journal=captured._journal, _system=captured._journal)
bad_journal = actor._journal is data.journal
bad_system = actor._system is data.journal
good_journal = actor._journal is captured._journal
good_system = actor._system is captured._journal
assert bad_journal is False and bad_system is False
assert good_journal is True and good_system is True
assert len(constructions) == 3
assert len({id(value) for value in constructions}) == 3
assert all(value.owner is owner_token for value in constructions)
record = {'utc': datetime.now(timezone.utc).isoformat(), 'head': HEAD, 'source_test_sha256': sha((W / TEST).read_bytes()), 'runtime_source_sha256': sha(runtime.read_bytes()), 'journal_class_source_sha256': sha(journal.read_bytes()), 'qualification': 'EXACT original journal property AST executed with DECLARED stdlib DATA Runtime/Journal/owner dependencies ONLY. No project import, actual Store/Writer/Clock/SQL/native or capability acceptance.', 'actual_source': 'ExecutionStoreRuntime.journal389-392 returns fresh DbJournal(self._core_owner(), timeout_ms=...) under original lock. Actual DbJournal class has no custom bases/metaclass/__new__ singleton behavior. Actual OmsRuntime constructor captures ONE property result in _journal.', 'bad_new_accessor_journal_identity': bad_journal, 'bad_new_accessor_system_identity': bad_system, 'same_retained_native_journal_identity': good_journal, 'same_retained_native_system_identity': good_system, 'distinct_facades_constructed': len(constructions), 'same_underlying_owner_for_all': True, 'getter_ast_sha256': sha(ast.dump(getter, include_attributes=False).encode('utf-8')), 'native': 'UNRUN', 'conclusion': 'Current EA4/DBCC two assertions fail during valid setup before causal oracle; preserve SOURCE_REVIEW_OPEN1. Fix assertions to actual retained owner._native._journal; separate facade equality is owner/Clock metadata, never fresh object identity.'}
out.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
(Q / 'ROOT_PREPARATION_REVIEW_OPEN1.json').write_text(json.dumps({'head': HEAD, 'prior_source': 'ea4feb3d7d7236cca68a3b7677833b1e5c3ca362', 'reviewer': 'Root nonauthor', 'status': 'SOURCE_REVIEW_OPEN1 / nativeUNRUN', 'finding': 'Test helper compares retained Engine/System journal instances against a fresh Runtime.journal accessor facade; valid native setup cannot reach oracle.', 'measured_cause': str(out), 'measurement_sha256': sha(out.read_bytes()), 'prior_default_static': 'GREEN9d743ac4 retained on its exact EA4, not a valid native fixture/ready result', 'fix_lease': 'Only actual native retained-journal fixture assertions +Rule42 fresh-accessor identity, no product/timing/data/state changes.'}, indent=2) + '\n', encoding='utf-8')
print('MEASUREMENT', sha(out.read_bytes()))
print('DATA_ONLY bad identities false/false ->actual retained identities true/true; constructed3 sameowner')
