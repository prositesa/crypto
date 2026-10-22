"""Preserve draft13 and add finite original-metadata refusal controls."""
from pathlib import Path
import ast
import shutil

HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'candidates-v14'
assert not SOURCE.exists()
shutil.copytree(HERE / 'candidates-v13', SOURCE)


def once(text, before, after):
    assert text.count(before) == 1, (text.count(before), before[:120])
    return text.replace(before, after)


path = SOURCE / 'src/trader/admin/ctl/market_source.py'
text = path.read_text(encoding='utf-8')
text = once(text, '        invocation: _ProducerInvocation,\n    ) -> tuple[NativeQualityPassPublication, _NativeQualityUpdate] | None:',
            '        invocation: _ProducerInvocation,\n        lease: "_NativeOperationLease",\n    ) -> tuple[NativeQualityPassPublication, _NativeQualityUpdate] | None:')
text = once(text, '        if not _nq_current(self, invocation) or _NQ_CONTROLLER_CAPTURE(own["_controller"]) is not expected:',
            '        if not lease[_NQ_L_CURRENT]() or _NQ_CONTROLLER_CAPTURE(own["_controller"]) is not expected:')
text = once(text, '            prepared = _NQ_PREPARED(self, invocation)', '            prepared = _NQ_PREPARED(self, invocation, lease)')
path.write_bytes(text.encode())

path = SOURCE / 'src/trader/risk/market_source.py'
text = path.read_text(encoding='utf-8')
text = once(text, '        completed = delta.completion\n        invocation = completed.invocation',
            '        completed = delta.completion\n        updates = delta.updates\n        invocation = completed.invocation')
start = text.index('    def _publish(')
end = text.index('def _native_not_current(', start)
before, body, after = text[:start], text[start:end], text[end:]
body = body.replace('delta.updates', 'updates').replace('updates = updates', 'updates = delta.updates')
body = once(body, '            native_lease,\n            native_ready,\n            native_check,', '            (native_lease, native_ready, native_check),')
text = before + body + after
text = once(text, '    lease: "_NativeOperationLease | None",\n    native_ready: bool,\n    native_check: Callable[[], bool],',
            '    native: tuple["_NativeOperationLease | None", bool, Callable[[], bool]],')
text = once(text, '    if lease is not None:\n        store, publication = lease[6], lease[7]',
            '    lease, native_ready, native_check = native\n    if lease is not None:\n        store, publication = lease[6], lease[7]')
# Ruff associates this private call with the call line, not the closing bracket.
text = text.replace('and operations._valid(completed)\n    ):  # noqa: SLF001 - original legacy CAS',
                    'and operations._valid(completed)  # noqa: SLF001 - original legacy CAS\n    ):')
path.write_bytes(text.encode())

path = SOURCE / 'tests/unit/ctl/test_native_quality_producer.py'
text = path.read_text(encoding='utf-8')
text += '''

@pytest.mark.parametrize("name", ["_current", "_valid", "_discard", "_end"])
def test_operation_instance_donor_is_refused_before_raw_or_clock(
    name: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    before = world.repository._capture_root()
    called = []

    def donor(*_args: Any, **_kwargs: Any) -> Any:
        called.append("donor")
        pytest.fail("operation instance donor was dispatched")

    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        called.append("raw-or-clock")
        pytest.fail("refused operation metadata reached raw/clock")

    monkeypatch.setattr(world.hub._publisher._source_operations, name, donor)
    monkeypatch.setattr(bridge, "_NQ_CAPTURE", forbidden)
    monkeypatch.setattr(bridge, "_READ_BRACKET", forbidden)
    with pytest.raises(NativeQualityUnavailableError):
        world.source.produce_native_quality()
    assert called == []
    assert world.repository._capture_root() is before


def test_initial_invocation_header_changed_during_capture_never_reads_clock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    assert world.source.produce_native_quality() is not None
    before = _native(world)
    capture = bridge._NQ_CAPTURE
    called = []

    def changed(owner: Any) -> Any:
        raw = capture(owner)
        invocation = world.hub._publisher._source_operations._slots[
            (_SourceFamily.QUALITY, ("NATIVE_PASS",))
        ].active[0]
        invocation.revision += 1
        return raw

    def forbidden(*_args: Any) -> Any:
        called.append("clock")
        pytest.fail("changed initial invocation reached original bracket")

    monkeypatch.setattr(bridge, "_NQ_CAPTURE", changed)
    monkeypatch.setattr(bridge, "_READ_BRACKET", forbidden)
    assert world.source.produce_native_quality() is None
    assert called == []
    assert _native(world).last_winner is before.last_winner
    assert _native(world).continuation is before.continuation


@pytest.mark.parametrize("attack", [
    "slot-map", "revision", "key", "family", "callsite", "expected-root",
    "completion-updates", "operations-storage", "controller-storage",
    "controller-registry", "repository-storage", "completion-descriptor",
    "invocation-descriptor", "slot-descriptor", "controller-descriptor",
    "repository-descriptor",
])
def test_late_original_metadata_change_is_refused_by_the_initial_cas_predicate(
    attack: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from trader_domain.market_source import _ProducerCompletion, _ProducerInvocation, _ProducerSlot  # noqa: PLC0415 - adversarial metadata types

    world = prior._world(history=False)
    assert world.source.produce_native_quality() is not None
    before = _native(world)
    old_root = world.repository._capture_root()
    operations = world.hub._publisher._source_operations
    compact = controller._compact_fences
    donated = []
    mutated = []

    class Descriptor:
        def __get__(self, _instance: Any, _owner: Any) -> Any:
            donated.append(attack)
            pytest.fail("late native metadata descriptor was dispatched")

    with monkeypatch.context() as patch:
        def changed(fences: Any) -> Any:
            result = compact(fences)
            slot = operations._slots[(_SourceFamily.QUALITY, ("NATIVE_PASS",))]
            invocation, completed = slot.active[0], slot.pending
            assert completed is not None
            if attack == "slot-map":
                operations._slots[(_SourceFamily.QUALITY, ("NATIVE_PASS",))] = _ProducerSlot()
            elif attack == "revision":
                invocation.revision += 1
            elif attack == "key":
                invocation.key = ("PASS",)
            elif attack == "family":
                invocation.family = _SourceFamily.BOOK
            elif attack == "callsite":
                invocation.callsite = "VerdictPublisher.run_pass"
            elif attack == "expected-root":
                invocation.expected_root = old_root
            elif attack == "completion-updates":
                completed.updates = tuple(item for item in completed.updates)
            elif attack == "operations-storage":
                patch.setattr(operations, "__dict__", dict(vars(operations)))
            elif attack == "controller-storage":
                patch.setattr(world.source._controller, "__dict__", dict(vars(world.source._controller)))
            elif attack == "controller-registry":
                patch.setattr(world.source._controller, "_operations", frozenset(list(world.source._controller._operations)))
            elif attack == "repository-storage":
                patch.setattr(world.repository, "__dict__", dict(vars(world.repository)))
            elif attack == "completion-descriptor":
                patch.setattr(_ProducerCompletion, "invocation", Descriptor())
            elif attack == "invocation-descriptor":
                patch.setattr(_ProducerInvocation, "revision", Descriptor())
            elif attack == "slot-descriptor":
                patch.setattr(_ProducerSlot, "pending", Descriptor())
            elif attack == "controller-descriptor":
                patch.setattr(type(world.source._controller), "_owner", Descriptor(), raising=False)
            elif attack == "repository-descriptor":
                patch.setattr(type(world.repository), "_root", Descriptor(), raising=False)
            else:
                pytest.fail("unknown finite metadata attack")
            mutated.append(attack)
            return result

        patch.setattr(controller, "_compact_fences", changed)
        result = world.source.produce_native_quality()
    assert mutated == [attack]
    assert donated == []
    assert result is None
    assert _native(world).last_winner is before.last_winner
    assert _native(world).continuation is before.continuation
'''
path.write_bytes(text.encode())
for path in SOURCE.rglob('*.py'):
    ast.parse(path.read_bytes())
print('draft14 syntax seven PASS')
