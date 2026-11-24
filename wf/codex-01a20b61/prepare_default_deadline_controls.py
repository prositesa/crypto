"""Pure static/cache proposal assembly only; never import product or execute tests."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

C=Path('C:/Users/NSDAA/CRYPTO')
V=C/'.cache/integration/p6-default-native-control-01a20b61'
O=V/'v2-resource-causal'
NAME='tests/unit/service/default_ca_native_controls.py'
oldraw=(V/'v1/source'/NAME).read_bytes()
if hashlib.sha256(oldraw).hexdigest()!='591d1698a0bf3b377e18d78d3bee8793f7da3e29ad53ebee099c69ee98d63531':
    raise RuntimeError('immutable original9 fixture changed')
old=oldraw.decode().replace('\r\n','\n')
new=old.replace('def _budget() -> tls.Budget:\n    clock = kernel.NativeClock()',
'''def _clock() -> tls.Clock:
    """Native by default; ordinary causal controls may supply declared clock DATA."""
    return kernel.NativeClock()


def _budget() -> tls.Budget:
    clock = _clock()''')
for before,after in [
('remaining = (deadline - kernel.NativeClock.mono_ns()) / NS','remaining = (deadline - _clock().mono_ns()) / NS'),
('deadline = kernel.NativeClock.mono_ns() + 2 * WAIT_NS','deadline = _clock().mono_ns() + 2 * WAIT_NS'),
('deadline = kernel.NativeClock.mono_ns() + WAIT_NS','deadline = _clock().mono_ns() + WAIT_NS')]:
    # Restrict replacement to the declared functions. Native issuer/worker event
    # clocks and role lifetimes must never acquire this ordinary seam.
    tree=ast.parse(new)
    lines=new.splitlines(keepends=True)
    for node in reversed(tree.body):
        if isinstance(node,ast.FunctionDef) and node.name in {'_sleep_tick','_running','_ready_handshake'}:
            block=''.join(lines[node.lineno-1:node.end_lineno])
            lines[node.lineno-1:node.end_lineno]=[block.replace(before,after)]
    new=''.join(lines)

class Inverse(ast.NodeTransformer):
    def visit_Call(self,node):
        if isinstance(node.func,ast.Attribute) and isinstance(node.func.value,ast.Call) and isinstance(node.func.value.func,ast.Name) and node.func.value.func.id=='_clock':
            node.func.value=ast.Attribute(value=ast.Name(id='kernel',ctx=ast.Load()),attr='NativeClock',ctx=ast.Load())
            return self.generic_visit(node)
        if isinstance(node.func,ast.Name) and node.func.id=='_clock':
            node.func=ast.Attribute(value=ast.Name(id='kernel',ctx=ast.Load()),attr='NativeClock',ctx=ast.Load())
        return self.generic_visit(node)

before=ast.parse(old);after=ast.parse(new)
before_nodes=[ast.dump(n,include_attributes=False) for n in before.body]
restored=[Inverse().visit(n) for n in after.body if not (isinstance(n,ast.FunctionDef) and n.name=='_clock')]
if before_nodes!=[ast.dump(n,include_attributes=False) for n in restored]:raise RuntimeError('baseline seam inverse AST is not whole-module original')
compile(new,'<proposed baseline clock seam>','exec')
patch=''.join(difflib.unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),fromfile='a/'+NAME,tofile='b/'+NAME))
(O/'clock-seam.patch').write_bytes(patch.encode())
tests=(O/'deadline-tests.py').read_bytes()
compile(tests,'<ordinary deadline tests, STATIC ONLY>','exec')
proof={'status':'CACHE_STATIC_PROPOSAL_NOT_RUN_NOT_ADOPTED','base_file':NAME,
       'immutable_v1_sha256':hashlib.sha256(oldraw).hexdigest(),'proposed_baseline_clock_seam_sha256':hashlib.sha256(new.encode()).hexdigest(),
       'patch_sha256':hashlib.sha256(patch.encode()).hexdigest(),'test_sha256':hashlib.sha256(tests).hexdigest(),
       'baseline_source_changed':True,'whole_module_inverse_AST_exact_original_after_removing_only_factory_and_inlining_calls':True,
       'changed_existing_functions':['_budget','_sleep_tick','_running','_ready_handshake'],'new_function':'_clock',
       'native_UID_profile_or_NativeClock_implementation_mocks':False,'production17_or_None_budget_edits':False,
       'default_native_behavior_held':True,'bad_send_budget_and_retry_behavior_intentionally_preserved_for_first_cause':True,
       'ordinary_cases':7,'meaningful_healthy_positive':1,
       'real_transport':'connected AF_UNIX for every request; DATA time advances only after actual connect/recv',
       'handshake_dependency':'declared result DATA over actual AF_UNIX; no TLS/native acceptance',
       'minimal_repair_contract':[
           '_control(request, *, budget=None): use supplied Budget or original one; fresh remaining before send and after complete reply before accepting',
           '_running: one Budget on original clock/start+2*WAIT_NS, passed to every _control; no renewal; fresh remaining before accepting RUNNING',
           '_handshake(ca, portal, *, budget=None): use supplied original Budget throughout actual TLS work and response/read witness',
           '_ready_handshake: one Budget on original clock/start+WAIT_NS, passed to every _handshake; fresh remaining before accepting',
           'preserve original outer180 owner, all actual UID/peer/custody/cleanup guards and production17 None budgets'],
       'Windows_product_imports_tests':0,'Docker_native_SSH':0}
(O/'clock-seam-proposal.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof))
