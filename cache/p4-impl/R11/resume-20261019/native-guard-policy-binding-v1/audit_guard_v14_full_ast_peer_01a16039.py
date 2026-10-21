"""Independent, stdlib-only, read-only AST normalization. Never imports candidates."""
import ast
import copy
import hashlib
import json
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[4]
BUNDLE = BASE / 'candidate-bundle-v14-pinned.json'
EXPECTED_BUNDLE = 'ec981488d6bb7ff50ea5fdb3fc718f8c5334a64ea8d1358793600cb2c82c3300'
OUT = BASE / 'guard-v14-independent-full-ast-peer-01a16039.json'
EVENTS = []


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def dump(node):
    return ast.dump(node, include_attributes=False)


def parse(raw):
    return ast.parse(raw)


def one(raw):
    nodes = parse(raw).body
    assert len(nodes) == 1
    return nodes[0]


def equal(a, b):
    return dump(a) == dump(b)


def record(label, before, after):
    EVENTS.append({'exception': label, 'before_ast': dump(before), 'after_ast': dump(after)})


def find_def(tree, name):
    path = name.split('.')
    node = tree
    for part in path:
        nodes = [n for n in node.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name == part]
        assert len(nodes) == 1, name
        node = nodes[0]
    return node


def find_assign(tree, name):
    rows = [n for n in tree.body if
            (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in n.targets))
            or (isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == name)]
    assert len(rows) == 1, name
    return rows[0]


def replace_sequence(node, old_text, new_text, label):
    wanted = parse(old_text).body
    replacement = parse(new_text).body
    matches = [i for i in range(len(node.body)-len(wanted)+1)
               if all(equal(a,b) for a,b in zip(node.body[i:i+len(wanted)],wanted,strict=True))]
    assert len(matches) == 1, (label, len(matches))
    index = matches[0]
    before = ast.Module(body=copy.deepcopy(node.body[index:index+len(wanted)]),type_ignores=[])
    node.body[index:index+len(wanted)] = replacement
    record(label, before, ast.Module(body=copy.deepcopy(replacement),type_ignores=[]))


def remove_exact(node, text, label):
    replace_sequence(node, text, '', label)


def prune_tuple_strings(node, names, expected, label):
    before = copy.deepcopy(node)
    removed = []
    class Prune(ast.NodeTransformer):
        def visit_Tuple(self, value):
            self.generic_visit(value)
            kept=[]
            for item in value.elts:
                if isinstance(item,ast.Constant) and type(item.value) is str and item.value in names:
                    removed.append(item.value)
                else: kept.append(item)
            value.elts=kept
            return value
    Prune().visit(node)
    assert Counter(removed)==Counter(expected), (label,removed,expected)
    record(label,before,node)


NEW_FUNCS = {
    '_guard_commit_slots','_guard_commit_native_keys','_make_guard_map_retainer',
    '_make_guard_origin_retention','_guard_commit_record_slots','_guard_commit_evidence_keys',
    '_guard_commit_require_finite','_guard_commit_cutset_shape','_guard_commit_evidence_entry',
    '_make_guard_evidence_visitor','_guard_commit_capture_native','_guard_commit_slots_current',
    '_guard_commit_storages_current','_guard_commit_completion','_make_guard_link_current',
    '_make_guard_evidence_current','_make_guard_owner_current','_make_guard_commit_cutset',
    '_make_guard_commit_cell','_make_guard_commit_cell_reader',
}
NEW_TYPES = {'_GuardCommitSlot','_GuardCommitSlots','_GuardCommitStorage','_GuardCommitLink',
             '_GuardCommitModel','_GuardCommitEvidenceMap','_GuardCommitCutset','_GuardCommitCell'}
NEW_GLOBALS = {
    '_GUARD_COMMIT_CELL_PARTS': '_GUARD_COMMIT_CELL_PARTS = 2',
    '_GUARD_COMMIT_CUTSET_PARTS': '_GUARD_COMMIT_CUTSET_PARTS = 9',
    '_GUARD_COMMIT_FINANCIAL_PARTS': '_GUARD_COMMIT_FINANCIAL_PARTS = 5',
    '_GUARD_COMMIT_OWNER_VALUES': '_GUARD_COMMIT_OWNER_VALUES = len(_GUARD_OWNER_FIELDS)',
    '_CAPTURE_GUARD_COMMIT': '_CAPTURE_GUARD_COMMIT, _GUARD_COMMIT_SOURCE_CURRENT, _GUARD_COMMIT_SLOTS = _make_guard_commit_cutset(PaperGuardOwner)',
    '_GUARD_COMMIT_ENCODE': '_GUARD_COMMIT_ENCODE = _wire_module.encode',
    '_GUARD_COMMIT_READ_CELL': '_GUARD_COMMIT_READ_CELL = _make_guard_commit_cell_reader(PaperGuardOwner)',
}
INVENTORY = [
    '_GUARD_COMMIT_CELL_PARTS','_GUARD_COMMIT_CUTSET_PARTS','_GUARD_COMMIT_FINANCIAL_PARTS',
    '_GUARD_COMMIT_OWNER_VALUES','_guard_commit_slots','_guard_commit_native_keys',
    '_make_guard_map_retainer','_make_guard_origin_retention','_guard_commit_record_slots',
    '_guard_commit_evidence_keys','_make_guard_evidence_visitor','_guard_commit_capture_native',
    '_guard_commit_slots_current','_guard_commit_storages_current','_guard_commit_completion',
    '_make_guard_link_current','_make_guard_evidence_current','_make_guard_owner_current',
    '_guard_commit_require_finite','_guard_commit_cutset_shape','_guard_commit_evidence_entry',
    '_make_guard_commit_cutset','_CAPTURE_GUARD_COMMIT','_GUARD_COMMIT_SOURCE_CURRENT',
    '_GUARD_COMMIT_SLOTS','_GUARD_COMMIT_ENCODE','_make_guard_commit_cell',
    '_make_guard_commit_cell_reader','_GUARD_COMMIT_READ_CELL','_BIND_GUARD_COMMIT_OPERATIONS',
]


def prune_import(tree, module, names, expected, label):
    found=[]
    class Prune(ast.NodeTransformer):
        def visit_ImportFrom(self,node):
            if node.module != module: return node
            before=copy.deepcopy(node)
            keep=[]
            for a in node.names:
                if a.name in names: found.append(a.name)
                else: keep.append(a)
            node.names=keep
            if not equal(before,node): record(label,before,node)
            return node if keep else None
    Prune().visit(tree)
    assert Counter(found)==Counter(expected),(label,found)


def guard_normalize(tree):
    prune_import(tree,'trader.risk.memory_store',{'_BIND_GUARD_COMMIT_OPERATIONS'},['_BIND_GUARD_COMMIT_OPERATIONS'],'guard.import_metadata_binder')
    prune_tuple_strings(find_assign(tree,'_GUARD_OWNER_FIELDS'),{'_commit_source'},['_commit_source'],'guard.owner_field_inventory')
    assoc=find_def(tree,'_PreparedAssociation')
    remove_exact(assoc,'commit_cutset: _GuardCommitCutset','guard.private_association_one_field')
    owner=find_def(tree,'PaperGuardOwner')
    for name in ['_check_guard_model','_guard_current']:
        node=find_def(owner,name);owner.body.remove(node);record('guard.new_owner_method.'+name,node,ast.Pass())
    remove_exact(find_def(owner,'__init__'),'self._commit_source = _make_guard_commit_cell()','guard.init_cell_insertion')
    prepare=find_def(owner,'_prepare')
    for text,label in [
        ('capture_commit, read_commit_cell = _CAPTURE_GUARD_COMMIT, _GUARD_COMMIT_READ_CELL','capture_reader_locals'),
        ('commit_cutset = capture_commit(self, root, current, binding, private)','capture_only'),
        ('commit_cell = read_commit_cell(self)\ncommit_cell[0](commit_cutset)','one_time_bind')]:
        remove_exact(prepare,text,'guard.prepare.'+label)
    call=[n for n in ast.walk(prepare) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='_PreparedAssociation']
    assert len(call)==1 and len(call[0].args)==8 and equal(call[0].args[-1],ast.Name(id='commit_cutset',ctx=ast.Load()))
    before=copy.deepcopy(call[0]);call[0].args.pop();record('guard.prepare.private_cutset_argument',before,call[0])
    names=INVENTORY+['_check_guard_model','_guard_current']
    prune_tuple_strings(find_def(tree,'_capture_import_guards'),set(names),names,'guard.positive_inventory_literals')
    removed_funcs=[];removed_types=[]
    for node in list(tree.body):
        if isinstance(node,ast.FunctionDef) and node.name in NEW_FUNCS:
            removed_funcs.append(node.name);tree.body.remove(node);record('guard.new_helper.'+node.name,node,ast.Pass())
        elif isinstance(node,ast.TypeAlias) and node.name.id in NEW_TYPES:
            removed_types.append(node.name.id);tree.body.remove(node);record('guard.new_alias.'+node.name.id,node,ast.Pass())
    assert set(removed_funcs)==NEW_FUNCS and len(removed_funcs)==len(NEW_FUNCS)
    assert set(removed_types)==NEW_TYPES and len(removed_types)==len(NEW_TYPES)
    for text in NEW_GLOBALS.values():remove_exact(tree,text,'guard.new_global')
    remove_exact(tree,"_BIND_GUARD_COMMIT_OPERATIONS(PaperGuardOwner, vars(PaperGuardOwner)['_check_guard_model'], vars(PaperGuardOwner)['_guard_current'])",'guard.import_once_operation_binding')


def strip_guard_tuple_types(node,label):
    before=copy.deepcopy(node);removed=[]
    class Strip(ast.NodeTransformer):
        def visit_List(self,value):
            self.generic_visit(value)
            kept=[]
            for item in value.elts:
                if (isinstance(item,ast.Name) and item.id in {'PaperGuardOwner','_GuardAssociation'}) or (isinstance(item,ast.Constant) and item.value=='PaperGuardOwner'):
                    removed.append(ast.unparse(item))
                else:kept.append(item)
            value.elts=kept
            return value
        def visit_Subscript(self,value):
            self.generic_visit(value)
            if isinstance(value.value,ast.Name) and value.value.id=='tuple' and isinstance(value.slice,ast.Tuple):
                kept=[]
                for item in value.slice.elts:
                    if (isinstance(item,ast.Name) and item.id in {'PaperGuardOwner','_GuardAssociation'}) or (isinstance(item,ast.Constant) and item.value=='PaperGuardOwner'):
                        removed.append(ast.unparse(item))
                    else:kept.append(item)
                value.slice.elts=kept
            return value
    Strip().visit(node)
    assert len(removed)==2,(label,removed)
    record(label,before,node)


def memory_normalize(tree):
    prune_import(tree,'types',{'FunctionType'},['FunctionType'],'memory.import_function_type')
    prune_import(tree,'trader_domain.risk_ports',{'GuardUnavailable'},['GuardUnavailable'],'memory.import_guard_exception')
    prune_import(tree,'trader.risk.paper_guard',{'_GuardActive','_GuardCommitCutset','_GuardCommitSlots'},['_GuardActive','_GuardCommitCutset','_GuardCommitSlots'],'memory.type_only_guard_imports')
    prune_import(tree,'trader_domain.guard_wire',{'CeilingView','GuardFacts'},['CeilingView','GuardFacts'],'memory.type_only_wire_imports')
    prune_import(tree,'trader_domain.risk_inputs',{'GuardOrigin'},['GuardOrigin'],'memory.type_only_origin_import')
    for name in ['_GuardAssociation','_GuardMatch','_GuardCurrent','_GuardOperations']:
        rows=[n for n in tree.body if isinstance(n,ast.TypeAlias) and n.name.id==name];assert len(rows)==1
        tree.body.remove(rows[0]);record('memory.new_alias.'+name,rows[0],ast.Pass())
    fn=find_def(tree,'_make_guard_operation_binding');tree.body.remove(fn);record('memory.new_metadata_binder',fn,ast.Pass())
    remove_exact(tree,'_BIND_GUARD_COMMIT_OPERATIONS, _READ_GUARD_COMMIT_OPERATIONS = _make_guard_operation_binding()','memory.new_operation_metadata')
    for name in ['_FeeCurrent','_FeeAssociate']:
        rows=[n for n in tree.body if isinstance(n,ast.TypeAlias) and n.name.id==name];assert len(rows)==1
        strip_guard_tuple_types(rows[0],'memory.extended_type_alias.'+name)
    associate=find_def(tree,'_fee_association')
    before=copy.deepcopy(associate.args)
    assert associate.args.args[-1].arg=='read_guards';associate.args.args.pop()
    record('memory.association_reader_parameter',before,associate.args)
    # Return annotations have one extended tuple, not a deleted executable branch.
    wrapper=ast.Module(body=[ast.Expr(value=associate.returns)],type_ignores=[])
    strip_guard_tuple_types(wrapper,'memory.association_return_annotation');associate.returns=wrapper.body[0].value
    trial=[n for n in associate.body if isinstance(n,ast.Try)];assert len(trial)==1;trial=trial[0]
    remove_exact(trial,"guard_kind, guard_check, _guard_current = read_guards()\nguard_owner = repository._paper_guards.get(key[0])\nif type(guard_owner) is not guard_kind:\n    raise InvalidCommit('virtual risk increase needs its actual initial guard')\nguard_association = guard_check(guard_owner, base, policy.ceiling, policy.guard, policy.guard_origin)",'memory.association_actual_guard_check')
    handler=trial.handlers[0];assert isinstance(handler.type,ast.Tuple)
    before=copy.deepcopy(handler.type);assert isinstance(handler.type.elts[-1],ast.Name) and handler.type.elts[-1].id=='GuardUnavailable';handler.type.elts.pop();record('memory.association_guard_exception',before,handler.type)
    replace_sequence(associate,'return owner, active, slots, risk_association, guard_owner, guard_association','return owner, active, slots, risk_association','memory.association_extended_result')
    holder=find_def(tree,'_hold_fee_operations')
    remove_exact(holder,'read_guards = _READ_GUARD_COMMIT_OPERATIONS','memory.held_original_reader')
    inner=find_def(holder,'associate')
    wrapper=ast.Module(body=[ast.Expr(value=inner.returns)],type_ignores=[])
    strip_guard_tuple_types(wrapper,'memory.inner_association_annotation');inner.returns=wrapper.body[0].value
    replace_sequence(inner,'return original_association(repository, base, candidate, key, check, risk_check, read_guards)','return original_association(repository, base, candidate, key, check, risk_check)','memory.pass_original_reader')
    current=find_def(holder,'current');before=copy.deepcopy(current.args)
    assert [a.arg for a in current.args.args[-2:]]==['guard_owner','guard'];del current.args.args[-2:];record('memory.final_held_guard_parameters',before,current.args)
    replace_sequence(current,'guard_current = read_guards()[2]\nreturn fee_current(owner, root, active, slots) and risk_current(owner, root, *risk) and guard_current(guard_owner, root, *guard)','return fee_current(owner, root, active, slots) and risk_current(owner, root, *risk)','memory.final_original_guard_join')
    commit=find_def(tree,'MemoryRiskRepository.commit')
    calls=[n for n in ast.walk(commit) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='fees_current'];assert len(calls)==1
    call=calls[0];before=copy.deepcopy(call)
    assert [ast.unparse(a) for a in call.args[-2:]]==['fee_association[4]','fee_association[5]'];del call.args[-2:]
    record('memory.commit_pass_held_guard',before,call)


def native_normalize(tree):
    rows=[n for n in tree.body if isinstance(n,ast.Import) and [(a.name,a.asname) for a in n.names]==[('trader.risk.memory_store','_memory_store_module')]];assert len(rows)==1
    tree.body.remove(rows[0]);record('native.metadata_module_import',rows[0],ast.Pass())
    prune_tuple_strings(find_assign(tree,'_GUARD_METHOD_NAMES'),{'_check_guard_model','_guard_current'},['_check_guard_model','_guard_current'],'native.guard_method_inventory')
    globals_node=find_assign(tree,'_NATIVE_GLOBAL_NAMES');value=globals_node.value
    assert isinstance(value,ast.Tuple)
    expected=one("x = (_memory_store_module.__dict__, ('_make_guard_operation_binding', '_BIND_GUARD_COMMIT_OPERATIONS', '_READ_GUARD_COMMIT_OPERATIONS'))").value
    assert equal(value.elts[0],expected);before=copy.deepcopy(value.elts[0]);value.elts.pop(0);record('native.original_operation_metadata_inventory',before,ast.Pass())
    prune_tuple_strings(globals_node,set(INVENTORY),INVENTORY,'native.guard_helper_inventory')
    prune_tuple_strings(find_assign(tree,'_GRAPH_FIELDS'),{'_commit_source'},['_commit_source'],'native.owner_cell_field_inventory')


GUARD_READS = """guard_owner = runtime.guard
assert guard_owner is not None
guard_activation = guard_owner.capture().activation
assert guard_activation is not None
assert guard_activation.payload.origin.book is book
"""


def fixture_normalize(tree,name):
    if name.endswith('test_native_risk_policy_binding.py'):
        fn=find_def(tree,'_bound_case')
        original='guard_activation = None\nif book is RiskBook.SIMULATION:\n'+''.join('    '+s+'\n' for s in GUARD_READS.splitlines())
        replace_sequence(fn,GUARD_READS,original,'fixture.risk.bind_actual_guard_for_both_books')
        replace_sequence(fn,'guard_t = guard_activation.payload.facts.as_of_ns','guard_t = 0 if guard_activation is None else guard_activation.payload.facts.as_of_ns','fixture.risk.explicit_nonnull_narrowing')
        return
    is_fee=name.endswith('test_paper_fee_wiring.py')
    fn=find_def(tree,'_configured_case' if is_fee else 'test_native_stage_a_collects_candidate_and_genuine_retained_reservation_keys')
    owner='runtime.guard' if is_fee else 'world.runtime.guard'
    reads=f"guard_owner = {owner}\nassert guard_owner is not None\nguard_activation = guard_owner.capture().activation\nassert guard_activation is not None\nassert guard_activation.payload.origin.book is RiskBook.PAPER\nguard_payload = guard_activation.payload"
    remove_exact(fn,reads,'fixture.actual_guard_reads.'+fn.name)
    # Only the declared max() timestamp argument changes; all original terms stay.
    calls=[n for n in ast.walk(fn) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='max' and len(n.args)==3 and ast.unparse(n.args[-1])=='guard_payload.facts.as_of_ns'];assert len(calls)==1
    before=copy.deepcopy(calls[0]);calls[0].args.pop();record('fixture.timestamp_guard_term.'+fn.name,before,calls[0])
    calls=[n for n in ast.walk(fn) if isinstance(n,ast.Call) and any(k.arg=='guard_origin' and ast.unparse(k.value)=='guard_payload.origin' for k in n.keywords)];assert len(calls)==1
    call=calls[0];before=copy.deepcopy(call)
    expected={'ceiling':'guard_payload.profile.ceilings','guard':'guard_payload.facts','guard_origin':'guard_payload.origin'}
    removed={k.arg:ast.unparse(k.value) for k in call.keywords if k.arg in expected};assert removed==expected
    call.keywords=[k for k in call.keywords if k.arg not in expected];record('fixture.actual_guard_operands.'+fn.name,before,call)


def defs(tree):
    result={}
    for n in tree.body:
        if isinstance(n,ast.FunctionDef):result[n.name]=n
        elif isinstance(n,ast.ClassDef):
            result.update({n.name+'.'+m.name:m for m in n.body if isinstance(m,ast.FunctionDef)})
    return result


def assertions(tree):
    return Counter(dump(n) for n in ast.walk(tree) if isinstance(n,ast.Assert))


def static_cases(tree):
    inventory={}
    for node in tree.body:
        if isinstance(node,ast.FunctionDef) and node.name.startswith('test_'):
            count=1
            for d in node.decorator_list:
                if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
                    assert isinstance(d.args[1],(ast.List,ast.Tuple));count*=len(d.args[1].elts)
            inventory[node.name]=count
    return inventory


def main():
    assert not OUT.exists()
    raw=BUNDLE.read_bytes();assert sha(raw)==EXPECTED_BUNDLE;bundle=json.loads(raw)
    rows={};trees={};before_pins={}
    for name,row in bundle['paths'].items():
        path=Path(row['candidate']);raw=path.read_bytes();assert sha(raw)==row['candidate_sha256'];before_pins[str(path)]=sha(raw)
        candidate=parse(raw);original_path=ROOT/name
        if row['actual_preimage_sha256'] is None:
            inventory=static_cases(candidate);assert sum(inventory.values())==56
            rows[name]={'candidate_sha256':sha(raw),'static_cases':56,'literal_case_inventory':inventory,'runtime':False}
            continue
        pre=original_path.read_bytes();assert sha(pre)==row['actual_preimage_sha256'],(ROOT,name);before_pins[str(original_path)]=sha(pre)
        original=parse(pre);normalized=copy.deepcopy(candidate);start=len(EVENTS)
        if name.endswith('src/trader/risk/paper_guard.py'):guard_normalize(normalized)
        elif name.endswith('src/trader/risk/memory_store.py'):memory_normalize(normalized)
        elif name.endswith('src/trader/admin/ctl/virtual_account.py'):native_normalize(normalized)
        else:fixture_normalize(normalized,name)
        assert equal(original,normalized),('whole_module_AST_mismatch',name)
        a,c=assertions(original),assertions(candidate);assert not a-c,('original_assertion_missing',name)
        od,cd=defs(original),defs(candidate);same=[n for n in od if n in cd and equal(od[n],cd[n])]
        rows[name]={'original_sha256':sha(pre),'candidate_sha256':sha(raw),'normalized_original_ast_sha256':sha(dump(original).encode()),'normalized_candidate_ast_sha256':sha(dump(normalized).encode()),'whole_module_AST_exact_after_only_recorded_exceptions':True,'original_definitions':len(od),'original_definitions_untouched':same,'changed_existing_definitions':[n for n in od if n not in same],'original_assertions':sum(a.values()),'candidate_assertions':sum(c.values()),'all_original_assertion_AST_multiplicities_retained':True,'exception_event_range':[start,len(EVENTS)]}
        trees[name]=(original,candidate,normalized)
    # The 29 original operations are independently located in the normalized full modules.
    pg=trees['src/trader/risk/paper_guard.py'];na=trees['src/trader/admin/ctl/virtual_account.py']
    names=['_binding_current','_checked_load','_native_validate','_current_reason','_initial_financial_current','_financial_anchor','_view','_state','_install_state','_make_prepare_guard_activation','_hold_owner_core','PaperGuardOwner.__init__','PaperGuardOwner._registered_in','PaperGuardOwner._register_native','PaperGuardOwner.capture','PaperGuardOwner.ceilings','PaperGuardOwner.facts','PaperGuardOwner.close','PaperGuardOwner.reload','PaperGuardOwner._historical_result','PaperGuardOwner._retire','PaperGuardOwner._activate_initial_native','PaperGuardOwner._publish_initial']
    native_names=['_NativePaperConfiguration.validate_guard','_NativePaperConfiguration.validate','_NativePaperConfiguration._guard_binding_record','_NativePaperConfiguration._bind_terminal','_NativePaperConfiguration.finish','_make_native_finalizer']
    for group,triple in [(names,pg),(native_names,na)]:
        for n in group:assert equal(find_def(triple[0],n),find_def(triple[2],n)),n
    assert len(names+native_names)==29
    for path,pin in before_pins.items():assert sha(Path(path).read_bytes())==pin,path
    result={'status':'PASS_INDEPENDENT_FULL_MODULE_AST_WITH_CLOSED_DECLARED_EXCEPTIONS_NOT_RUNTIME','reviewer':'worker_failure_review / 01a16039','bundle_sha256':EXPECTED_BUNDLE,'helper_sha256':sha(Path(__file__).read_bytes()),'auditor_development':'guard-v14-ast-auditor-development/attempt01.json and attempt02.json preserve auditor-only Callable-list recognition and call-name selector failures; no candidate runtime occurred','source_and_fixture_modules':rows,'preserved_original_29':names+native_names,'precise_exception_events':EVENTS,'all_read_files_unchanged_after_audit':True,'candidate_imports_or_execution':False,'tests_statics_or_vendor_run':False,'runtime_or_adoption_clearance':False,'limits':'Proof covers only frozen exact v14 pins. New helpers/guard methods and declared wiring are exceptions reviewed separately, not relabelled original AST. Private closure fabrication/full graph rewrite isolation is not claimed.'}
    OUT.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({'receipt':str(OUT),'sha256':sha(OUT.read_bytes()),'modules_whole_ast_exact':6,'original29':29,'new_literal_cases':56,'runtime':False}))


if __name__=='__main__':main()
