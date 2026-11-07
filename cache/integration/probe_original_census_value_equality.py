"""Root-authorized original AST/std-lib value probe, never native runtime proof."""
from __future__ import annotations

import ast
import copy
from dataclasses import dataclass, fields, replace
import hashlib
import json
from pathlib import Path
import sys
import time
from types import ModuleType

ROOT=Path("C:/Users/NSDAA/CRYPTO")
TASK=ROOT/".claude/worktrees/p5-native-reconciliation-runtime"
Q=ROOT/".cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1"
sources={
    "src/trader/store/repos/execution.py":["OwnershipSnapshot"],
    "src/trader/store/repos/recon_runtime.py":["NativeReconInventory","NativeLocalCensus"],
    "src/trader_domain/clock.py":["SystemClock"],
    "src/trader/store/audit_db.py":["now"],
}
nodes=[]
identity={}
for filename,names in sources.items():
    raw=(TASK/filename).read_bytes()
    tree=ast.parse(raw.decode("utf-8"))
    data={"file_sha256":hashlib.sha256(raw).hexdigest(),"nodes":{}}
    for name in names:
        found=[n for n in tree.body if isinstance(n,(ast.ClassDef,ast.FunctionDef)) and n.name==name]
        assert len(found)==1,(filename,name)
        node=found[0]
        nodes.append(copy.deepcopy(node))
        data["nodes"][name]=hashlib.sha256(ast.dump(node,include_attributes=False).encode("utf-8")).hexdigest()
    identity[filename]=data
consumers={}
for filename,name in [
    ("src/trader/store/repos/execution.py","ownership_snapshot"),
    ("src/trader/sys/service/recon_runtime.py","_load_native_cover_census"),
]:
    raw=(TASK/filename).read_bytes()
    tree=ast.parse(raw.decode("utf-8"))
    found=[n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name==name]
    assert len(found)==1
    consumers[filename+"::"+name]={"file_sha256":hashlib.sha256(raw).hexdigest(),"AST_sha256":hashlib.sha256(ast.dump(found[0],include_attributes=False).encode("utf-8")).hexdigest()}
    if name=="ownership_snapshot":
        assignments=[n for n in ast.walk(found[0]) if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id in {"monotonic","observed"}]
        assert len(assignments)==2
        assignments.sort(key=lambda n:n.lineno)
        sample=ast.FunctionDef(name="original_observation_sampling",args=ast.arguments(posonlyargs=[],args=[ast.arg(arg="clock")],kwonlyargs=[],kw_defaults=[],defaults=[]),body=[*copy.deepcopy(assignments),ast.Return(value=ast.Tuple(elts=[ast.Name(id="monotonic",ctx=ast.Load()),ast.Name(id="observed",ctx=ast.Load())],ctx=ast.Load()))],decorator_list=[])
        nodes.append(sample)
module=ModuleType("original_census_value_probe")
sys.modules[module.__name__]=module
module.__dict__.update({"dataclass":dataclass,"time":time})
tree=ast.Module(body=[ast.ImportFrom(module="__future__",names=[ast.alias(name="annotations")],level=0),*nodes],type_ignores=[])
ast.fix_missing_locations(tree)
exec(compile(tree,"<EXACT_ORIGINAL_AST_VALUE_PROBE>","exec"),module.__dict__)
snapshot_cls=module.OwnershipSnapshot
inventory_cls=module.NativeReconInventory
census_cls=module.NativeLocalCensus
clock=module.SystemClock()
tokens={f.name:() for f in fields(snapshot_cls)}
tokens["book"]="DECLARED_BOOK_DATA"
tokens["publication"]=object()
tokens["observed_monotonic_ns"],tokens["observed_utc_ns"]=module.original_observation_sampling(clock)
first_snapshot=snapshot_cls(**tokens)
first_inventory=inventory_cls(first_snapshot,object(),(),(),(),(),())
first=census_cls(first_inventory,None,(),(),())
# Original ownership_snapshot samples these exact getters on EACH actual read.
mono,utc=module.original_observation_sampling(clock)
second_snapshot=replace(first_snapshot,observed_monotonic_ns=mono,observed_utc_ns=utc)
second=replace(first,inventory=replace(first_inventory,ownership=second_snapshot))
assert first!=second
normalized_snapshot=replace(second_snapshot,observed_monotonic_ns=first_snapshot.observed_monotonic_ns,observed_utc_ns=first_snapshot.observed_utc_ns)
normalized=replace(second,inventory=replace(second.inventory,ownership=normalized_snapshot))
assert normalized==first
refused=[]
for f in fields(snapshot_cls):
    if f.name in {"observed_monotonic_ns","observed_utc_ns"}:
        continue
    changed=replace(normalized_snapshot,**{f.name:object()})
    assert replace(normalized,inventory=replace(normalized.inventory,ownership=changed))!=first
    refused.append("ownership."+f.name)
for f in fields(inventory_cls):
    if f.name=="ownership":
        continue
    assert replace(normalized,inventory=replace(normalized.inventory,**{f.name:object()}))!=first
    refused.append("inventory."+f.name)
for f in fields(census_cls):
    if f.name=="inventory":
        continue
    assert replace(normalized,**{f.name:object()})!=first
    refused.append("census."+f.name)
out={
    "grade":"HOST_STDLIB_EXACT_ORIGINAL_DATACLASS_VALUE_EQUALITY_ONLY/NO_NATIVE_NO_PRODUCT_IMPORT",
    "source_identity":identity,
    "actual_consumer_source_identity":consumers,
    "original_getters":"Original SystemClock.monotonic_ns and original audit_db.now(SystemClock) as ownership_snapshot reads; no clock freezing/manual timestamps/sleep",
    "monotonic_delta_ns":second_snapshot.observed_monotonic_ns-first_snapshot.observed_monotonic_ns,
    "utc_delta_ns":second_snapshot.observed_utc_ns-first_snapshot.observed_utc_ns,
    "original_raw_census_equal":first==second,
    "normalizing_ONLY_two_incidental_observation_fields_equal":normalized==first,
    "all_other_changed_value_fields_still_refused":refused,
    "limits":"Placeholder value DATA in original eq=True dataclasses, NOT SQL rows/owners/Store/source actor/native receiver/root authority; original actual Linux unchanged-DB loader controls remainUNRUN. No product remedy yet.",
    "existing_actual_positive_selector":"tests/unit/service/test_native_recon_algo_receiver.py::test_actual_retained_empty_census_never_grants_a_desk_restore[original-empty]",
    "proposed_delta":"_load_native_cover_census second actual census: replace ONLY second.inventory.ownership observed_monotonic_ns/observed_utc_ns with first for comparison; retain all actual observations, audit/root/generation/book/config/rows/covers/checkpoint/debt/associations/owner strict. Do NOT reuse _publish_full_owned audit normalization here.",
}
p=Q/"algo-prepared-receiver-v1/RESTORE_CENSUS_ORIGINAL_VALUE_CAUSE.json"
p.write_text(json.dumps(out,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"packet":str(p),"grade":out["grade"],"raw_equal":False,"two_observations_only_equal":True,"other_fields_refused":len(refused),"delta_ns":out["monotonic_delta_ns"]}))
