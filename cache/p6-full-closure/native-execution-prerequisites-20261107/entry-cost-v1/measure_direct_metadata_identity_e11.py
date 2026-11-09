from pathlib import Path
import ast
import copy
import hashlib
import json
import statistics
import sys
import time
from types import FunctionType

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-entry-cost-frontier'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/entry-cost-v1'
sys.path.insert(0, str(W / 'src'))
from pydantic import BaseModel
from trader_domain import paper_financial as f


def direct_class_matches(kind, before):
    if not issubclass(kind, BaseModel):
        return f._codec_class_definition(kind) == before
    if type(before) is not tuple or len(before) != 2:
        return False
    compiled, hooks = before
    if type(compiled) is not tuple or len(compiled) != 3 or type(hooks) is not tuple:
        return False
    namespace = vars(kind)
    for name, original in zip(
        ('__pydantic_core_schema__', '__pydantic_validator__', '__pydantic_serializer__'),
        compiled,
        strict=True,
    ):
        if namespace.get(name) is not original.value:
            return False
    mro = kind.__mro__
    if len(mro) != len(hooks):
        return False
    for base, originals in zip(mro, hooks, strict=True):
        if type(originals) is not tuple or len(originals) != 4:
            return False
        original_base, original_slot, original_function, original_code = originals
        slot = vars(base).get('__get_pydantic_core_schema__')
        function = slot
        if type(slot) in (classmethod, staticmethod) and isinstance(slot, (classmethod, staticmethod)):
            function = slot.__func__
        code = function.__code__ if type(function) is FunctionType else None
        if (
            base is not original_base.value
            or slot is not original_slot.value
            or function is not original_function.value
            or code is not original_code.value
        ):
            return False
    return True


source_path = W / 'src/trader_domain/paper_financial.py'
source_bytes = source_path.read_bytes()
tree = ast.parse(source_bytes.decode('utf-8'))
original_node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_codec_schema_adapter')
prototype_node = copy.deepcopy(original_node)
prototype_node.name = '_prototype_codec_schema_adapter'
replacements = 0
for node in ast.walk(prototype_node):
    if (
        isinstance(node, ast.Compare)
        and isinstance(node.left, ast.Call)
        and isinstance(node.left.func, ast.Name)
        and node.left.func.id == '_codec_class_definition'
    ):
        replacements += 1
        node.left.func.id = '_direct_class_matches'
        node.left.args.append(node.comparators[0])
        # Replace the comparison in its owning comprehension with the bool call.
        for parent in ast.walk(prototype_node):
            if isinstance(parent, ast.GeneratorExp) and parent.elt is node:
                parent.elt = node.left
assert replacements == 1
namespace = dict(vars(f))
namespace['_direct_class_matches'] = direct_class_matches
exec(compile(ast.fix_missing_locations(ast.Module(body=[prototype_node], type_ignores=[])), '<fixed-metadata-prototype-only>', 'exec'), namespace)
prototype_adapter = namespace['_prototype_codec_schema_adapter']

entries = f._CODEC_SCHEMA_ADAPTERS
before_by_kind = {kind: before for _, _, _, dependencies in entries for kind, before in dependencies}
assert all(direct_class_matches(kind, before) == (f._codec_class_definition(kind) == before) is True for kind, before in before_by_kind.items())
assert all(prototype_adapter(annotation) is f._codec_schema_adapter(annotation) for annotation, *_ in entries)
controls = []


def check_control(name, kind, before, expected):
    old = f._codec_class_definition(kind) == before
    new = direct_class_matches(kind, before)
    assert old is expected and new is expected, (name, old, new)
    controls.append({'control': name, 'original': old, 'direct': new})


kind = f.PaperDayOpening
before = before_by_kind[kind]
names = ('__pydantic_core_schema__', '__pydantic_validator__', '__pydantic_serializer__')
for name in names:
    original = vars(kind)[name]
    try:
        setattr(kind, name, object())
        check_control('actual_compiled_reference:' + name, kind, before, False)
    finally:
        setattr(kind, name, original)
    check_control('restored_compiled_reference:' + name, kind, before, True)

missing = object()
for base, label in ((kind, 'actual_model_slot'), (BaseModel, 'actual_inherited_MRO_slot')):
    original = vars(base).get('__get_pydantic_core_schema__', missing)
    for descriptor in (classmethod, staticmethod):
        def changed(*args):
            raise AssertionError('metadata-only control must never execute hook')
        try:
            setattr(base, '__get_pydantic_core_schema__', descriptor(changed))
            check_control(label + ':' + descriptor.__name__, kind, before, False)
        finally:
            if original is missing:
                delattr(base, '__get_pydantic_core_schema__')
            else:
                setattr(base, '__get_pydantic_core_schema__', original)
        check_control('restored_' + label + ':' + descriptor.__name__, kind, before, True)

descriptor = vars(BaseModel)['__get_pydantic_core_schema__']
function = descriptor.__func__
original_code = function.__code__
def changed_code(*args):
    raise AssertionError('mutated Code must never execute')
assert len(original_code.co_freevars) == len(changed_code.__code__.co_freevars)
try:
    function.__code__ = changed_code.__code__
    check_control('actual_inherited_MRO_same_descriptor_function_new_Code', kind, before, False)
finally:
    function.__code__ = original_code
check_control('restored_inherited_original_Code', kind, before, True)

original_compiled = {name: vars(kind)[name] for name in names}
try:
    kind.model_rebuild(force=True)
    check_control('actual_model_rebuild_force_current_compiled_refs', kind, before, False)
finally:
    for name, original in original_compiled.items():
        setattr(kind, name, original)
check_control('restored_rebuild_compiled_refs', kind, before, True)

donor_calls = []
original = vars(kind).get('__get_pydantic_core_schema__', missing)
try:
    setattr(kind, '__get_pydantic_core_schema__', property(lambda self: donor_calls.append(True)))
    check_control('actual_model_property_slot_refusal_without_getter', kind, before, False)
    assert donor_calls == []
finally:
    if original is missing:
        delattr(kind, '__get_pydantic_core_schema__')
    else:
        setattr(kind, '__get_pydantic_core_schema__', original)

assert all(direct_class_matches(kind, before) == (f._codec_class_definition(kind) == before) is True for kind, before in before_by_kind.items())
actual = json.loads((Q / 'ANNOTATION_NATIVE_JOINED_RESULT_E11.json').read_text(encoding='utf-8'))
active_counts = {row['index']: row['completed'] for row in actual['joined_rows'] if row['completed']}
rows = []
for index, (annotation, adapter, declaration, dependencies) in enumerate(entries):
    if index not in active_counts:
        continue
    samples_by_label = {'original': [], 'direct_match': []}
    operations = [('original', lambda: f._codec_schema_adapter(annotation)), ('direct_match', lambda: prototype_adapter(annotation))]
    for block in range(21):
        for label, operation in operations if block % 2 == 0 else reversed(operations):
            start = time.perf_counter_ns()
            for repeat in range(10):
                assert operation() is adapter
            samples_by_label[label].append((time.perf_counter_ns() - start) / 10)
    timings = {}
    for label, samples in samples_by_label.items():
        timings[label] = {'median_ns': statistics.median(samples), 'min_ns': min(samples), 'max_ns': max(samples)}
    rows.append({'index': index, 'native_completed_count': active_counts[index], 'timings': timings,
                 'host_weighted_potential_saving_ns': active_counts[index] * (timings['original']['median_ns'] - timings['direct_match']['median_ns'])})
assert source_path.read_bytes() == source_bytes
result = {
    'status': 'HOST_METADATA_BOOLEAN_PARITY_AND_COST_ONLY_NO_VALUES_TEST_IMPORTS_PRODUCT_EDITS_OR_NATIVE_SPEED_CLAIM',
    'source_sha256': hashlib.sha256(source_bytes).hexdigest(),
    'prototype_scope': 'Original selector AST with only bool dependency comparison redirected; exact same fresh fallback/declaration checks. Direct model comparison checks all3 compiledrefs +FULLordered MRO +each hook slot/function/Code; nonmodels use unchanged original equality. No memo/hoist/shared eligibility state.',
    'captured_before_boundary': 'Only existing immutable defining-module census snapshots are passed; no caller before-shape or adapter registration. Tuple structure/MRO length guards retained; redundant dynamic type checks of every already-captured Identity wrapper removed. Every current declaration reference still checked each lookup.',
    'method': '21 paired alternating AB/BA blocks of10 lookups for each active annotation; no value construction; no estimate of native speed',
    'prototype_script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    'dependency_classes_checked': len(before_by_kind),
    'base_model_dependency_classes': sum(issubclass(kind, BaseModel) for kind in before_by_kind),
    'controls': controls,
    'property_donor_calls': len(donor_calls),
    'rows': rows,
    'host_weighted_potential_saving_ns': sum(row['host_weighted_potential_saving_ns'] for row in rows),
    'limits': 'HOSTmetadata-only construction/comparison cost; actualnative frequency weighting is not a native prediction. Values, all percall validation/dump/final JSON, data math, actors, Root/freshness/authority are untouched; native failedACTIVE and codec controls still required after sourcelease/review/currentPG.'
}
p = Q / 'HOST_DIRECT_METADATA_IDENTITY_PARITY_COST_V2_E11.json'
p.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(p)
print(hashlib.sha256(p.read_bytes()).hexdigest())
print('classes', result['dependency_classes_checked'], 'models', result['base_model_dependency_classes'], 'controls', len(controls), 'getter', len(donor_calls))
print('weighted HOST potential ns', result['host_weighted_potential_saving_ns'])
for row in rows:
    if row['index'] in (34, 43, 29, 39, 46):
        print(json.dumps(row))
