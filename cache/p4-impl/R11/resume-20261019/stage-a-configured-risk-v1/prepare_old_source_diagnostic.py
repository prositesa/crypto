"""Build a new offline actual-source diagnostic from the retained reviewed runner."""
from pathlib import Path
import ast,hashlib
h=Path(__file__).resolve().parent
old=(h.parent/'fee-model-v1/diagnose_native_fee_01a15df5.py').read_text()
start=old.index("CHILD = r'''\n");end=old.index("\n'''",start)+4
child='''import json
from tests.unit.ctl.test_stage_a_wiring import _world
from trader.risk.paper_config import PaperConfigurationOwner, _ConfigActive
from trader_domain.risk_intent import RiskBook

world = _world()
owner = world.runtime.configuration
assert owner is not None
repository = world.repository
root = repository._capture_root()
active = root.books[RiskBook.PAPER].virtual.config
assert type(active) is _ConfigActive
binding = owner._binding
assert binding is not None
registered, selected = binding.risk_selection.method, active.activation.payload.risk_selection.method
assert registered is not selected
original = PaperConfigurationOwner.risk_selection(owner)
assert original is not None
requests = tuple(world.http.requests)
before_a, before_b = registered.kelly_recent_trades, selected.kelly_recent_trades
assert before_a == before_b
try:
    vars(registered)["kelly_recent_trades"] = before_a + 1
    vars(selected)["kelly_recent_trades"] = before_b + 1
    assert registered == selected
    getter_refused = PaperConfigurationOwner.risk_selection(owner) is None
    assert getter_refused
    sample = world.source.collect_stage_a(world.intent())
    bypass_reproduced = sample.method.kelly_recent_trades == before_a + 1
    assert bypass_reproduced
    assert sample.derived.cvar_model.method == sample.method
    assert repository._capture_root() is root
    assert tuple(world.http.requests) == requests
    assert world.streams.connect_attempts == 0
finally:
    vars(registered)["kelly_recent_trades"] = before_a
    vars(selected)["kelly_recent_trades"] = before_b
restored = PaperConfigurationOwner.risk_selection(owner)
assert restored is not None and restored.method == original.method
assert repository._capture_root() is root
print("R11-STAGE-A-CONFIG-DIAGNOSTIC " + json.dumps({
    "fixture": "original tests.unit.ctl.test_stage_a_wiring._world",
    "genuine_native_factory_with_synthetic_HTTP_and_actual_SystemClock": True,
    "guarded_reader_refused_mutated_original_and_active_methods": getter_refused,
    "actual_old_StageA_accepted_same_unpublished_mutation": bypass_reproduced,
    "consumed_method_and_derived_model_match": True,
    "root_identity_preserved_during_read_diagnostic": True,
    "both_original_scalar_objects_restored_and_guarded_reader_available": True,
    "additional_transport_requests_or_stream_connections": False,
    "source_or_test_file_edit_or_pytest_execution": False,
    "fixture_initializes_only_in_memory_PAPER_genesis_config": True,
    "order_evaluation_or_order_commit_after_fixture_creation": False
},sort_keys=True), flush=True)
'''
text=old[:start]+"CHILD = r'''\n"+child+"'''"+old[end:]
replacements=[
('FREEZE = HERE / "focused-repair-before.json"','FREEZE = HERE.parent / "risk-config-source-v1/fullgate-before.json"'),
('07e443f6fd6fa401c4b4cd7be2d8c10dce25386b7d9f2aff3e6344d1f55791ab','bc4fd9aa3b379837bb9abe83ec64f15b4dab0a34ccb4acd7ee1b41672246f859'),
('native-fee-diagnostic-0001','old-native-stage-a-diagnostic-0001'),
('R11-FEE-DIAGNOSTIC ','R11-STAGE-A-CONFIG-DIAGNOSTIC '),
('R11-MODEL-FEES-DIAGNOSTIC','R11-STAGE-A-CONFIG-DIAGNOSTIC'),
('native-fee-read','original-stage-a-read'),
('same-r11-offline-native-fee-diagnostic-v1','same-r11-offline-actual-old-stage-a-config-gap-diagnostic-v1'),
('965','966'),
('One original genuine runtime fixture and read-only identity checks, no test/economic oracle or source repair.','One original genuine StageA fixture, finite same-scalar mutation restored in isolated memory; no source repair or test/economic oracle substitution.'),
]
for a,b in replacements: assert a in text,a; text=text.replace(a,b)
text=text.replace('read-only configuration helpers, then reports bounded identity facts.','read-only StageA; finite private scalar mutations are restored before exit.')
ast.parse(text);out=h/'diagnose_old_source_01a15df5.py';assert not out.exists();out.write_text(text)
print(hashlib.sha256(out.read_bytes()).hexdigest())
