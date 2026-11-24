from __future__ import annotations

import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

REPO=Path('C:/Users/NSDAA/CRYPTO')
OUT=REPO/'.cache/integration/p6-hyg-owner-repair-01a20b61/clock'
ROOT='c7c1ca418cb48260afd7052e2ec0f19489d58fee'
P5='ec2d3cea04'
PATHS=['src/trader/admin/ctl/paper_clock_binding.py','src/trader/sys/service/paper_clock.py','tests/unit/service/test_native_paper_market_clock.py']
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
def git(*args: str) -> bytes:
    return subprocess.run(['git',*args],cwd=REPO,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True).stdout
def get(path: str,head: str=ROOT) -> bytes:
    return git('show',f'{head}:{path}')
def replacement(text: str,before: str,after: str) -> str:
    assert text.count(before)==1,before
    return text.replace(before,after)
def cut_nodes(text: str,nodes: list[ast.AST]) -> str:
    lines=text.splitlines(keepends=True)
    for node in sorted(nodes,key=lambda n:n.lineno,reverse=True):
        del lines[node.lineno-1:node.end_lineno]
    return ''.join(lines)
def dump(node: ast.AST) -> str:
    return ast.dump(node,include_attributes=False)

OUT.mkdir(parents=True,exist_ok=True)
before={path:get(path) for path in PATHS}
binding=before[PATHS[0]].decode()
binding=replacement(binding,'Native PAPER clock adapters registered by the service without an admin import cycle.','Native PAPER clock resource operations without process-wide registration.')
binding=replacement(binding,'from typing import Any, Protocol, TypeGuard','from typing import Any, Protocol, TypeGuard, runtime_checkable')
binding=replacement(binding,'class NativePaperMarketBundle(Protocol):','@runtime_checkable\nclass NativePaperMarketBundle(Protocol):')
binding=replacement(binding,'    """Read-only composition contract; structural equality grants nothing."""','    """Ordinary native/legacy routing port; resource operations enforce their lifetime."""')
tree=ast.parse(binding)
remove=[node for node in tree.body if isinstance(node,ast.AnnAssign) and isinstance(node.target,ast.Name) and node.target.id in {'_clock_kind','_clock_values','_clock_reader'}]
remove += [node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name=='register_native_paper_clock']
assert len(remove)==4
binding=cut_nodes(binding,remove)
binding=replacement(binding,'    def metered_rest(self) -> MeteredRest: ...','''    def metered_rest(self) -> MeteredRest: ...

    def native_paper_market_bundle_values(self) -> dict[str, Any]: ...

    def native_paper_market_owned_reader(self) -> _OwnedExchangeTime: ...''')
binding=replacement(binding,'    return _clock_kind is not None and isinstance(value, _clock_kind)','    return isinstance(value, NativePaperMarketBundle)')
binding=replacement(binding,'    if not is_native_paper_market_bundle(value) or _clock_values is None:','    if not is_native_paper_market_bundle(value):')
binding=replacement(binding,'    return _clock_values(value)','    return value.native_paper_market_bundle_values()')
binding=replacement(binding,'    if not is_native_paper_market_bundle(value) or _clock_reader is None:','    if not is_native_paper_market_bundle(value):')
binding=replacement(binding,'    return _clock_reader(value)','    return value.native_paper_market_owned_reader()')

service=before[PATHS[1]].decode()
service=replacement(service,'from trader.admin.ctl.paper_clock_binding import register_native_paper_clock\n','')
tree=ast.parse(service)
old_functions=[node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name in {'native_paper_market_bundle_values','native_paper_market_owned_reader'}]
old_registration=[node for node in tree.body if isinstance(node,ast.Expr) and isinstance(node.value,ast.Call) and isinstance(node.value.func,ast.Name) and node.value.func.id=='register_native_paper_clock']
assert len(old_functions)==2 and len(old_registration)==1
service=cut_nodes(service,old_functions+old_registration)
methods='''    def native_paper_market_bundle_values(self) -> dict[str, Any]:
        """The actual owner's fields after its lifetime check."""
        self._require_open()
        return {
            "_runtime": self._runtime,
            "_repository": self._repository,
            "_clock": self._clock,
            "_settings": self._settings,
            "_budgets": self._budgets,
        }

    def native_paper_market_owned_reader(self) -> _OwnedExchangeTime:
        """The same original controller reader, after the actual owner lifetime check."""
        self._require_open()
        return self._reader._original

'''
service=replacement(service,'    def _require_open(self) -> None:\n',methods+'    def _require_open(self) -> None:\n')

test=before[PATHS[2]].decode()
test=replacement(test,'from trader.admin.ctl.paper_clock_binding import native_paper_market_bundle_values','''from trader.admin.ctl.paper_clock_binding import (
    native_paper_market_bundle_values,
    native_paper_market_owned_reader,
)''')
test=replacement(test,'                    assert native_paper_market_bundle_values(bundle)["_repository"] is repository','''                    assert native_paper_market_bundle_values(bundle)["_repository"] is repository
                    assert native_paper_market_owned_reader(bundle) is bundle._reader._original''')
test=replacement(test,'                with pytest.raises(TypeError, match="ORIGINAL_CONSTRUCTION_REQUIRED"):', '''                with pytest.raises(RuntimeError, match="LIFETIME_CLOSED"):
                    native_paper_market_owned_reader(bundle)
                with pytest.raises(TypeError, match="ORIGINAL_CONSTRUCTION_REQUIRED"):''')
after=dict(zip(PATHS,[binding.encode(),service.encode(),test.encode()],strict=True))
tree_dir=OUT/'source'
for path,raw in after.items():
    ast.parse(raw,filename=path)
    destination=tree_dir/path;destination.parent.mkdir(parents=True,exist_ok=True);destination.write_bytes(raw)
patch=[]
for path in PATHS:
    patch.append(''.join(difflib.unified_diff(before[path].decode().splitlines(True),after[path].decode().splitlines(True),fromfile='a/'+path,tofile='b/'+path)))
(OUT/'CLOCK_RESOURCE_PORT.patch').write_bytes(''.join(patch).encode())

# Whole service inverse: original methods/classes/algorithms remain unchanged.
old=ast.parse(before[PATHS[1]]);new=ast.parse(after[PATHS[1]])
old_bundle=next(n for n in old.body if isinstance(n,ast.ClassDef) and n.name=='NativePaperClockBundle')
new_bundle=next(n for n in new.body if isinstance(n,ast.ClassDef) and n.name=='NativePaperClockBundle')
added=[n for n in new_bundle.body if isinstance(n,ast.FunctionDef) and n.name in {'native_paper_market_bundle_values','native_paper_market_owned_reader'}]
assert len(added)==2
class Rename(ast.NodeTransformer):
    def visit_Name(self,node: ast.Name) -> ast.Name:
        if node.id=='value':node.id='self'
        return node
for method in added:
    original=copy.deepcopy(next(n for n in old.body if isinstance(n,ast.FunctionDef) and n.name==method.name))
    original.body=[n for n in original.body if not isinstance(n,ast.If)]
    Rename().visit(original)
    original.args.args[0].arg='self';original.args.args[0].annotation=None
    assert dump(original)==dump(method)
new_bundle.body=[n for n in new_bundle.body if n not in added]
assert dump(old_bundle)==dump(new_bundle)
old_other=[n for n in old.body if n is not old_bundle and not (isinstance(n,ast.FunctionDef) and n.name in {m.name for m in added}) and not (isinstance(n,ast.ImportFrom) and n.module=='trader.admin.ctl.paper_clock_binding') and not (isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id=='register_native_paper_clock')]
new_other=[n for n in new.body if n is not new_bundle]
assert [dump(n) for n in old_other]==[dump(n) for n in new_other]
original_asserts=[dump(n) for n in ast.walk(ast.parse(before[PATHS[2]])) if isinstance(n,ast.Assert)]
new_asserts=[dump(n) for n in ast.walk(ast.parse(after[PATHS[2]])) if isinstance(n,ast.Assert)]
assert all(value in new_asserts for value in original_asserts)
contexts={path:{'Root_sha256':SHA(before[path]),'P5_ec2_sha256':SHA(get(path,P5)),'same_bytes':before[path]==get(path,P5)} for path in PATHS}
assert all(contexts[path]['same_bytes'] for path in PATHS[:2])
record={'status':'CACHE_SOURCE_PROPOSAL_AST_INVERSES_GREEN_STATIC_PENDING_RUNTIME_UNRUN','Root_head':ROOT,'P5_current_source':git('rev-parse',P5).decode().strip(),'contexts':contexts,'paths':PATHS,'patch_sha256':SHA((OUT/'CLOCK_RESOURCE_PORT.patch').read_bytes()),'source_files':{path:{'before_sha256':SHA(before[path]),'after_sha256':SHA(after[path])} for path in PATHS},'whole_existing_bundle_class_and_methods_AST_held':True,'all_other_service_module_AST_except_moved_functions_registration_import_call_held':True,'two_operation_bodies_exact_after_dropping_canceled_own_type_auth_and_value_to_self':True,'same5_values_and_same_owned_reader_with_same_require_open':True,'original_test_assert_ASTs_held':len(original_asserts),'new_genuine_reader_identity_assert':1,'new_closed_reader_refusal_context':1,'no_new_marker_seal_or_actor_id':'Existing ordinary resource protocol gains actual read operations. Runtime protocol routing chooses native vs public/durable; it grants no resource/financial authority. The owner operations keep actual lifetime checks, and every constructor/task/session/clock/loan/drain guard remains exact.','remaining':['P5 explicit release/source adoption + SAME actual source review','Static3 and meaningful Linux controls; runtimeUNRUN','No wholeHYG/phase/native credit'], 'Linux_controls_proposed':['existing actual healthy native paper market lifecycle + same original funding reader identity','existing closed bundle test with additional owned-reader refusal','existing clock cancellation/session-close/physical retirement tests unchanged','existing actual public/durable funding reader and import-contract checks after changed inputs'],'tracked_source_written':False,'product_imports_tests_Docker_native_SSH':False}
(OUT/'PROOF.json').write_bytes((json.dumps(record,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps({'status':record['status'],'patch_sha256':record['patch_sha256'],'proof_sha256':SHA((OUT/'PROOF.json').read_bytes()),'paths':PATHS}))
