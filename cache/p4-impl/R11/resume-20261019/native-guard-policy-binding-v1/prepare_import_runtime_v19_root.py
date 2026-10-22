"""Cache-only substantive import-purity repair; keep the actual RED source intact."""
import hashlib
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda b: hashlib.sha256(b).hexdigest()
freeze = json.loads((here / 'whole-before-01a16039.json').read_bytes())
paths = ('src/trader/risk/paper_guard.py', 'src/trader/risk/memory_store.py',
         'tests/unit/ctl/test_native_guard_policy_binding.py')
candidate = here / 'import-runtime-v19/source'
assert not candidate.exists()
originals = {name: (root / name).read_bytes() for name in paths}
assert all(sha(data) == freeze['pins'][name] for name, data in originals.items())
text = {name: data.decode('utf-8').replace('\r\n', '\n') for name, data in originals.items()}
guard, memory, tests = paths
binding = '''_BIND_GUARD_COMMIT_OPERATIONS(
    PaperGuardOwner,
    vars(PaperGuardOwner)["_check_guard_model"],
    vars(PaperGuardOwner)["_guard_current"],
)
'''
assert text[guard].count(binding) == 1 and text[guard].endswith(binding)
text[guard] = text[guard][:-len(binding)].rstrip() + '\n'
anchor = '''        if not _core_current(_POSITIVE_IMPORT_GUARDS):
            raise PaperGuardUnavailable("initial guard original composition changed")
        self._repository = repository
'''
replacement = '''        if not _core_current(_POSITIVE_IMPORT_GUARDS):
            raise PaperGuardUnavailable("initial guard original composition changed")
        # Runtime owner construction resolves metadata before source callbacks.
        # Importing this module alone must not install cross-module state.
        _BIND_GUARD_COMMIT_OPERATIONS(
            PaperGuardOwner,
            vars(PaperGuardOwner)["_check_guard_model"],
            vars(PaperGuardOwner)["_guard_current"],
        )
        self._repository = repository
'''
assert text[guard].count(anchor) == 1
text[guard] = text[guard].replace(anchor, replacement)
old = '''        if operations is not None:
            raise TypeError("original guard operation metadata is already installed")
'''
new = '''        if operations is not None:
            if operations[0] is kind and operations[1] is check and operations[2] is current:
                return
            raise TypeError("original guard operation metadata is already installed")
'''
assert text[memory].count(old) == 1
text[memory] = text[memory].replace(old, new)
old_doc = '''    """Resolve the existing import cycle once, before any repository/source callback.

    This holds original function metadata, never guard data or source authority.
    Early pre-seeding makes the real guard module's one installation fail before
    any repository exists; it cannot turn donor operations into a native source.
    """'''
new_doc = '''    """Resolve original metadata at runtime owner construction, before source callbacks.

    Imports construct only this empty private cell. Actual guard owners install
    the same original tuple; repeated identical identities are harmless. A
    different pre-seeded tuple blocks native owner construction without invoking
    donor functions. This holds metadata, never guard data or source authority.
    """'''
assert text[memory].count(old_doc) == 1
text[memory] = text[memory].replace(old_doc, new_doc)
old_code = '''memory._BIND_GUARD_COMMIT_OPERATIONS(object, donated, donated)
try:
    from trader.risk import paper_guard
except TypeError:
    pass
else:
    raise AssertionError('preseed must reject real source import')
assert calls == []
'''
new_code = '''memory._BIND_GUARD_COMMIT_OPERATIONS(object, donated, donated)
from trader.risk import paper_guard
from tests.unit.ctl import test_native_risk_config_source as native_risk
assert memory._READ_GUARD_COMMIT_OPERATIONS() == (object, donated, donated)
try:
    native_risk._runtime()
except TypeError:
    pass
else:
    raise AssertionError('preseed must reject actual native owner construction')
assert calls == []
'''
assert text[tests].count(old_code) == 1
text[tests] = text[tests].replace(old_code, new_code)
text[tests] = text[tests].replace('def test_early_metadata_preseed_stops_real_module_before_donor_call()',
                                'def test_early_metadata_preseed_stops_real_owner_before_donor_call()')
text[tests] += '''

def test_importing_guard_does_not_install_operation_metadata() -> None:
    code = """
from trader.risk import memory_store as memory
from trader.risk import paper_guard
try:
    memory._READ_GUARD_COMMIT_OPERATIONS()
except memory.InvalidCommit:
    pass
else:
    raise AssertionError('import must not install runtime owner metadata')
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, timeout=30, check=False
    )
    assert result.returncode == 0, result.stderr.decode()
    assert result.stdout == b""


@pytest.mark.parametrize("book", [RiskBook.PAPER, RiskBook.SIMULATION])
def test_repeated_actual_owner_construction_keeps_same_metadata(book: RiskBook) -> None:
    first = native_risk._runtime(book=book)
    original = memory._READ_GUARD_COMMIT_OPERATIONS()
    assert first.guard is not None
    second = native_risk._runtime(book=book)
    assert second.guard is not None
    assert second.guard is not first.guard
    assert memory._READ_GUARD_COMMIT_OPERATIONS() is original
    memory._BIND_GUARD_COMMIT_OPERATIONS(*original)
    assert memory._READ_GUARD_COMMIT_OPERATIONS() is original
'''
for name, value in text.items():
    compile(value, name, 'exec')
    path = candidate / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value, encoding='utf-8', newline='\n')
receipt = {
    'status': 'CACHE_ONLY_RUNTIME_BINDING_CANDIDATE_PENDING_REVIEW_CHECKS_AND_ACTUAL_CLAIM',
    'red_whole_root_audit_sha256': '15d359fc0b4760caf272a7d29dd27600ddad42b4ca5b8bf1ad2de6be54cc101d',
    'source_epoch': freeze['head'],
    'paths': {name: {'old_sha256': sha(originals[name]), 'candidate_sha256': sha((candidate/name).read_bytes())} for name in paths},
    'semantics': 'No module binding call. Guard constructor checks original positive composition then installs metadata before native source callbacks; same three identities idempotent, any changed tuple still refuses without donor invocation. No assignment disguise, architecture rule/ledger/limit waiver or actual edit.',
    'changed_test': 'Preseed refusal now occurs during actual native owner construction, not import. Original no-donor-call intent retained; pure-import and repeated actual PAPER/SIM owner controls added3cases.',
}
target = here / 'import-runtime-v19/candidate.json'
target.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'candidate': str(target), 'sha256': sha(target.read_bytes()), 'actual_source_changed': False}))
