"""Add real late-operation donor oracles over the still-unfixed source6 bytes."""
import hashlib
import json
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
TARGET = HERE / 'candidates-v8-unfixed'
assert not TARGET.exists()
shutil.copytree(HERE / 'candidates-v7', TARGET)
path = TARGET / 'tests/unit/ctl/test_native_quality_producer.py'
extra = '''


@pytest.mark.parametrize("attack", ["class-current-descriptor", "instance-valid-callable"])
def test_late_operation_replacement_never_dispatches_donor_or_publishes(
    attack: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import MethodType
    from trader_domain.market_source import _SourceOperations

    world = prior._world(history=False)
    assert world.source.produce_native_quality() is not None
    before = _native(world)
    operations = world.hub._publisher._source_operations
    original_current = vars(_SourceOperations)["_current"]
    original_valid = vars(_SourceOperations)["_valid"]
    original_copy = _copy_native_history
    called = []

    def record() -> None:
        acquired = world.repository._publication.acquire(blocking=False)
        if acquired:
            world.repository._publication.release()
        called.append({"under_publication_lock": not acquired})

    class Descriptor:
        def __get__(self, instance: Any, owner: Any) -> Any:
            if instance is None:
                return self
            record()
            return MethodType(original_current, instance)

    def donated_valid(completed: Any) -> bool:
        record()
        return bool(original_valid(operations, completed))

    def copy(value: object) -> Any:
        result = original_copy(value)
        if attack == "class-current-descriptor":
            monkeypatch.setattr(_SourceOperations, "_current", Descriptor())
        else:
            monkeypatch.setattr(operations, "_valid", donated_valid)
        return result

    monkeypatch.setattr(controller, "_copy_native_history", copy)
    result = world.source.produce_native_quality()
    assert called == [], f"late operation donor dispatched: {called}"
    assert result is None
    assert _native(world).last_winner is before.last_winner
    assert _native(world).continuation is before.continuation
'''
path.write_bytes(path.read_bytes() + extra.encode())
bundle = json.loads((HERE / 'candidate-bundle-v6-pinned.json').read_bytes())
for name, row in bundle['paths'].items():
    path = TARGET / name
    row['candidate'] = str(path)
    row['candidate_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
bundle['status'] = 'UNFIXED_SOURCE6_CAUSAL_LATE_DONOR_TEST2_PENDING'
bundle['expected_new_cases'] = 49
bundle['causal_only_selected_cases'] = 2
target = HERE / 'candidate-bundle-v8-unfixed-causal.json'
assert not target.exists()
target.write_bytes((json.dumps(bundle, indent=2) + '\n').encode())
print(hashlib.sha256(target.read_bytes()).hexdigest())
