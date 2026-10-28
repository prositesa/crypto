"""Native fixture equivalence against independently frozen parent functions; no timing credit."""
import dataclasses
import hashlib
import importlib
import importlib.util
import json
import sys
from collections.abc import Mapping
from decimal import Decimal
from enum import Enum
from pathlib import Path
sys.path.insert(0, "/work")
OUT = Path("/cold-evidence")
REF = Path("/cold-reference")
CONTROL = Path("/cold-control")
from pydantic import BaseModel
forbidden = {"tests.unit.execution." + x for x in ["test_order_table", "test_algo_table", "test_trade_table", "test_user_events"]}
assert not (forbidden & set(sys.modules)), "fresh child already holds whole table modules"
pfile = importlib.import_module("tests.unit.execution.test_oms_properties")
assert not (forbidden & set(sys.modules)), "Pfile import reaches a whole unit-test table"
graph = {name: str(sys.modules[name].__file__) for name in ["tests.unit.execution.test_oms_properties", "tests.unit.execution.oms_normal_inputs", "tests.unit.execution.oms_algo_inputs", "tests.unit.execution.oms_property_inputs"]}
assert all(Path(path).is_relative_to(Path("/work")) for path in graph.values())
from tests.unit.execution import oms_normal_inputs as normal, oms_algo_inputs as algo, oms_property_inputs as props
from tests.unit.execution import test_order_table as normal_exports, test_algo_table as algo_exports, test_trade_table as trade_exports
mapping = json.loads((CONTROL / "extraction-map.json").read_text(encoding="utf-8"))
aliases = 0
for name, namespace, helper in [("test_order_table.py", normal_exports, normal), ("test_algo_table.py", algo_exports, algo), ("test_trade_table.py", trade_exports, props)]:
    info = mapping["moved"][name]
    for attribute in info["functions"] + info["constants"]:
        assert getattr(namespace, attribute) is getattr(helper, attribute), (name, attribute)
        aliases += 1
pins = json.loads((CONTROL / "reference-pins.json").read_text(encoding="utf-8"))
def legacy(name):
    path = REF / name
    assert hashlib.sha256(path.read_bytes()).hexdigest() == pins[name]
    spec = importlib.util.spec_from_file_location("cold_parent_" + name.removesuffix(".py"), path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module
old_normal = legacy("test_order_table.py")
old_algo = legacy("test_algo_table.py")
old_trade = legacy("test_trade_table.py")
old_events = legacy("test_user_events.py")
old_props = legacy("oms_property_inputs.py")
# Restore the independently frozen parent fixture dependency graph, never current reexports.
old_algo.normal_cases = old_normal
old_algo.algo_values = old_events.algo_values
old_trade.normal = old_normal
old_trade.algo = old_algo
assert old_normal.order.__globals__ is old_normal.__dict__
assert old_algo.record.__globals__ is old_algo.__dict__
assert old_algo.observation.__globals__["algo_values"] is old_events.algo_values
assert old_trade.proof.__globals__["normal"] is old_normal
assert old_trade.proof.__globals__["algo"] is old_algo
for module, names in [(old_normal, mapping["moved"]["test_order_table.py"]["functions"]), (old_algo, mapping["moved"]["test_algo_table.py"]["functions"]), (old_trade, mapping["moved"]["test_trade_table.py"]["functions"])]:
    for name in names:
        assert Path(getattr(module, name).__code__.co_filename).is_relative_to(REF), name

def value(v):
    t = type(v)
    if isinstance(v, Enum):
        return (t, value(v.value))
    if isinstance(v, Decimal):
        return (t, v.as_tuple())
    if isinstance(v, BaseModel):
        return (t, tuple((name, value(getattr(v, name))) for name in t.model_fields), frozenset(v.model_fields_set), value(v.__pydantic_extra__), value(v.__pydantic_private__))
    if dataclasses.is_dataclass(v):
        return (t, tuple((f.name, value(getattr(v, f.name))) for f in dataclasses.fields(v)))
    if isinstance(v, Mapping):
        return (t, tuple((value(k), value(x)) for k, x in v.items()))
    if isinstance(v, (list, tuple)):
        return (t, tuple(value(x) for x in v))
    if isinstance(v, (set, frozenset)):
        return (t, frozenset(value(x) for x in v))
    assert v is None or isinstance(v, (str, bool, int, bytes)), type(v)
    return (t, v)
records = []
def compare(label, reference, candidate):
    expected, actual = reference(), candidate()
    assert type(expected) is type(actual) and value(expected) == value(actual), label
    again = candidate()
    assert actual is not again and value(actual) == value(again), label + " freshness"
    records.append(label)
compare("normal.scope", old_normal.scope, normal.scope)
compare("normal.position", old_normal.position, normal.position)
for state in [normal.S.SENT, normal.S.ACKED, normal.S.UNKNOWN, normal.S.PARTIALLY_FILLED, normal.S.FILLED]:
    compare("normal.order." + state.value, lambda s=state: old_normal.order(s), lambda s=state: normal.order(s))
for status, quantity in [(normal.OrderStatus.NEW, normal.D(0)), (normal.OrderStatus.PARTIALLY_FILLED, normal.D(3)), (normal.OrderStatus.FILLED, normal.D(10))]:
    compare("normal.snapshot." + status.value, lambda s=status,q=quantity: old_normal.snapshot(old_normal.order(), s, q), lambda s=status,q=quantity: normal.snapshot(normal.order(), s, q))
    compare("normal.stream." + status.value, lambda s=status,q=quantity: old_normal.stream_event(old_normal.order(), s, q), lambda s=status,q=quantity: normal.stream_event(normal.order(), s, q))
    for source in [normal.R.QUERY, normal.R.STREAM]:
        compare("normal.native." + status.value + "." + source.value, lambda s=status,q=quantity,r=source: old_normal.native(old_normal.order(), s, q, source=r), lambda s=status,q=quantity,r=source: normal.native(normal.order(), s, q, source=r))
for state in [algo.S.SENT, algo.S.ACKED, algo.S.TRIGGERED]:
    compare("algo.record." + state.value, lambda s=state: old_algo.record(s), lambda s=state: algo.record(s))
compare("algo.record_with", lambda: old_algo._record_with(old_algo.record(), {}), lambda: algo._record_with(algo.record(), {}))
for source in [algo.R.QUERY, algo.R.STREAM]:
    compare("algo.observation." + source.value, lambda r=source: old_algo.observation(old_algo.record(), source=r), lambda r=source: algo.observation(algo.record(), source=r))
compare("events.stamp", old_events.stamp, algo.stamp)
compare("events.stamp.local", lambda: old_events.stamp(local=True), lambda: algo.stamp(local=True))
compare("events.algo_values", old_events.algo_values, algo.algo_values)
compare("trade.default", old_trade.trade, props.trade)
for protected, flat in [(True,False),(False,False),(False,True)]:
    compare("trade.proof." + str((protected,flat)), lambda p=protected,f=flat: old_trade.proof(old_trade.trade(), protected=p, flat=f), lambda p=protected,f=flat: props.proof(props.trade(), protected=p, flat=f))
compare("trade.close_request", lambda: old_trade.close_request(old_trade.trade()), lambda: props.close_request(props.trade()))
compare("existing_OP2.approved", old_props.approved, props.approved)
for elapsed in [1, 10, 1000]:
    compare("existing_OP2.tx." + str(elapsed), lambda x=elapsed: old_props.tx(old_props.approved(), elapsed_ns=x), lambda x=elapsed: props.tx(props.approved(), elapsed_ns=x))
result = {"status":"NATIVE_PARENT_FIXTURE_EQUIVALENCE_GREEN", "payload_type_field_and_freshness_pairs":len(records), "pair_labels":records, "same_object_explicit_reexport_bindings":aliases, "independent_frozen_parent_dependency_graph":True, "Pfile_import_avoids_whole_unit_modules":True, "Pfile_origin_graph":graph, "reference_pins":pins, "timing_credit":0}
(OUT / "fixture-equivalence.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
print(json.dumps(result),flush=True)
