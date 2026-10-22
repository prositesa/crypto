"""Keep v15 static epoch; factor only the new finite attack helper."""
from pathlib import Path
import ast
import shutil

HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'candidates-v16'
assert not SOURCE.exists()
shutil.copytree(HERE / 'candidates-v15', SOURCE)
path = SOURCE / 'src/trader/risk/market_source.py'
text = path.read_text(encoding='utf-8')
text = text.replace('and operations._valid(completed)\n        ):  # noqa: SLF001 - original legacy CAS',
                    'and operations._valid(completed)  # noqa: SLF001 - original legacy CAS\n        ):')
path.write_bytes(text.encode())

path = SOURCE / 'tests/unit/ctl/test_native_quality_producer.py'
text = path.read_text(encoding='utf-8')
start = text.index('            if attack == "slot-map":', text.index('def test_late_original_metadata_change'))
end = text.index('            mutated.append(attack)', start)
text = text[:start] + '''            _alter_late_native_metadata(
                world, attack, patch, old_root, Descriptor(),
                invocation, completed, _ProducerSlot,
                _ProducerCompletion, _ProducerInvocation,
            )
''' + text[end:]
text += '''

def _alter_late_native_metadata(
    world: Any, attack: str, patch: pytest.MonkeyPatch, old_root: Any, descriptor: Any,
    invocation: Any, completed: Any, slot_type: Any, completion_type: Any, invocation_type: Any,
) -> None:
    operations = world.hub._publisher._source_operations
    if attack == "slot-map":
        operations._slots[(_SourceFamily.QUALITY, ("NATIVE_PASS",))] = slot_type()
        return
    changes = {
        "revision": (invocation, "revision", invocation.revision + 1),
        "key": (invocation, "key", ("PASS",)),
        "family": (invocation, "family", _SourceFamily.BOOK),
        "callsite": (invocation, "callsite", "VerdictPublisher.run_pass"),
        "expected-root": (invocation, "expected_root", old_root),
        "completion-updates": (completed, "updates", tuple(item for item in completed.updates)),
        "operations-storage": (operations, "__dict__", dict(vars(operations))),
        "controller-storage": (world.source._controller, "__dict__", dict(vars(world.source._controller))),
        "controller-registry": (world.source._controller, "_operations", frozenset(list(world.source._controller._operations))),
        "repository-storage": (world.repository, "__dict__", dict(vars(world.repository))),
        "completion-descriptor": (completion_type, "invocation", descriptor),
        "invocation-descriptor": (invocation_type, "revision", descriptor),
        "slot-descriptor": (slot_type, "pending", descriptor),
        "controller-descriptor": (type(world.source._controller), "_owner", descriptor),
        "repository-descriptor": (type(world.repository), "_root", descriptor),
    }
    target, name, value = changes[attack]
    patch.setattr(target, name, value, raising=False)
'''
# Keep the attack helper arguments bounded as two grouped native records, not ten parameters.
text = text.replace('world, attack, patch, old_root, Descriptor(),\n                invocation, completed, _ProducerSlot,\n                _ProducerCompletion, _ProducerInvocation,',
                    'world, attack, patch, old_root, Descriptor(),\n                (invocation, completed), (_ProducerSlot, _ProducerCompletion, _ProducerInvocation),')
text = text.replace('    invocation: Any, completed: Any, slot_type: Any, completion_type: Any, invocation_type: Any,\n) -> None:\n    operations',
                    '    records: tuple[Any, Any], kinds: tuple[Any, Any, Any],\n) -> None:\n    invocation, completed = records\n    slot_type, completion_type, invocation_type = kinds\n    operations')
path.write_bytes(text.encode())
for path in SOURCE.rglob('*.py'):
    ast.parse(path.read_bytes())
print('draft16 syntax seven PASS')
