"""Keep v19; retain original source storage and context before M0 and CAS."""
from pathlib import Path
import ast
import shutil

HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'candidates-v20'
assert not SOURCE.exists()
shutil.copytree(HERE / 'candidates-v19', SOURCE)
path = SOURCE / 'src/trader/admin/ctl/market_source.py'
text = path.read_text(encoding='utf-8')
text = text.replace('_NQ_CONTROLLER_DICT = vars(OwnedMarketController)["__dict__"]',
                    '_NQ_CONTROLLER_DICT = vars(OwnedMarketController)["__dict__"]\n_NQ_SOURCE_DICT = vars(BinanceMarketSource)["__dict__"]')
text = text.replace('    controller = _nq_values(source, BinanceMarketSource)["_controller"]\n    if type(controller) is not OwnedMarketController:',
                    '    source_values = _nq_values(source, BinanceMarketSource)\n    source_raw = _NQ_SOURCE_DICT.__get__(source, BinanceMarketSource)\n    source_shape = _nq_descriptors(BinanceMarketSource)\n    controller = source_values["_controller"]\n    anchors = tuple((name, source_values[name]) for name in ("_controller", "_hub", "_bundle"))\n    if type(controller) is not OwnedMarketController:')
text = text.replace('            _nq_controller_original()\n            and _nq_repository_original()',
                    '            _nq_controller_original()\n            and _nq_repository_original()\n            and _nq_descriptors_current(source_shape)\n            and _NQ_SOURCE_DICT.__get__(source, BinanceMarketSource) is source_raw\n            and all(type(key) is str for key in source_raw)\n            and all(source_raw.get(name) is value for name, value in anchors)')
text = text.replace('    revision: int,\n) -> Callable[[], bool]:',
                    '    revision: int,\n    root_current: Callable[[], bool],\n) -> Callable[[], bool]:')
text = text.replace('            not _nq_operations_original()\n', '            not root_current()\n            or not _nq_operations_original()\n')
text = text.replace('_nq_current_predicate(operations, raw, slots, invocation, slot, revision)',
                    '_nq_current_predicate(operations, raw, slots, invocation, slot, revision, context[2])')
path.write_bytes(text.encode())

path = SOURCE / 'tests/unit/ctl/test_native_quality_producer.py'
text = path.read_text(encoding='utf-8')
text = text.replace('        "repository-descriptor",\n',
                    '        "repository-descriptor",\n        "source-storage",\n        "source-controller",\n        "source-hub",\n        "source-bundle",\n')
text = text.replace('        "operations-storage": (operations, "__dict__", dict(vars(operations))),',
                    '        "operations-storage": (operations, "__dict__", dict(vars(operations))),\n        "source-storage": (world.source, "__dict__", dict(vars(world.source))),\n        "source-controller": (world.source, "_controller", object()),\n        "source-hub": (world.source, "_hub", object()),\n        "source-bundle": (world.source, "_bundle", object()),')
text += '''

@pytest.mark.parametrize("target", ["controller", "repository"])
def test_context_descriptor_changed_during_raw_capture_never_dispatches_or_reads_clock(
    target: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = prior._world(history=False)
    assert world.source.produce_native_quality() is not None
    before = _native(world)
    capture = bridge._NQ_CAPTURE
    called = []

    class Descriptor:
        def __get__(self, _instance: Any, _owner: Any) -> Any:
            called.append("descriptor")
            pytest.fail("changed context descriptor was dispatched")

    def forbidden(*_args: Any) -> Any:
        called.append("clock")
        pytest.fail("changed context reached original clock")

    with monkeypatch.context() as patch:
        def changed(owner: Any) -> Any:
            raw = capture(owner)
            if target == "controller":
                patch.setattr(type(world.source._controller), "_repository", Descriptor(), raising=False)
            else:
                patch.setattr(type(world.repository), "_root", Descriptor(), raising=False)
            return raw

        patch.setattr(bridge, "_NQ_CAPTURE", changed)
        patch.setattr(bridge, "_READ_BRACKET", forbidden)
        assert world.source.produce_native_quality() is None
    assert called == []
    assert _native(world).last_winner is before.last_winner
    assert _native(world).continuation is before.continuation
'''
path.write_bytes(text.encode())
for path in SOURCE.rglob('*.py'):
    ast.parse(path.read_bytes())
(HERE / 'static_cache_v20.py').write_bytes((HERE / 'static_cache_v10.py').read_text(encoding='utf-8').replace('candidates-v10', 'candidates-v20').encode())
print('draft20 syntax seven PASS')
