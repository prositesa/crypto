"""Cache-only finite Source declaration ownership repair, under cf2dfeac lease."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import textwrap

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
TA = R / '.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113'
lease_raw = (TA / 'P5_R15_FLAT_SOURCE_DECLARATION_LEASE.json').read_bytes()
assert hashlib.sha256(lease_raw).hexdigest() == 'cf2dfeac4518f05589cf09bf4d2772f270703fb1a71c202529d5ced7a1be5954'
lease = json.loads(lease_raw)
E = Path(lease['cache_output'])
assert str(E).startswith('\\\\?\\C:\\Users\\NSDAA\\CRYPTO\\.cache\\')
assert not E.exists()
E.mkdir()
before = {}
for name, digest in lease['files_before'].items():
    raw = (W / name).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == digest
    before[name] = raw
    for part in ('before', 'candidate'):
        path = E / part / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)

store_name = 'src/trader/store/repos/paper.py'
source = before[store_name].decode('utf-8')
tree = ast.parse(source)
canonical_node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_native_flat_ports_canonical')
factory_node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_make_native_flat_declaration_factory')
canonical = ast.get_source_segment(source, canonical_node)
factory = ast.get_source_segment(source, factory_node)
assert canonical is not None and factory is not None
issued_type = 'list[tuple[_NativeFlatSourcePorts, dict[str, Any], FunctionType, tuple[Any, ...]]]'
make_canonical = (
    'def _make_native_flat_ports_canonical(\n'
    f'    issued: {issued_type},\n'
    ') -> Callable[[_NativeFlatSourcePorts], None]:\n'
    + textwrap.indent(canonical.replace('_NATIVE_FLAT_PORTS_ISSUED', 'issued'), '    ')
    + '\n\n    return _native_flat_ports_canonical\n'
)
old_factory_head = 'def _make_native_flat_declaration_factory() -> Callable[[], _NativeFlatSourcePorts]:'
assert factory.startswith(old_factory_head)
new_factory_head = (
    'def _make_native_flat_declaration_factory(\n'
    f'    issued: {issued_type},\n'
    ') -> Callable[[], _NativeFlatSourcePorts]:'
)
factory = factory.replace(old_factory_head, new_factory_head, 1).replace('_NATIVE_FLAT_PORTS_ISSUED', 'issued')
completion = (
    'def _complete_native_flat_source_declaration() -> tuple[\n'
    '    Callable[[_NativeFlatSourcePorts], None], Callable[[], _NativeFlatSourcePorts]\n'
    ']:\n'
    '    """Complete the original two operations over one private module declaration list."""\n'
    f'    issued: {issued_type} = []\n'
    '    canonical = _make_native_flat_ports_canonical(issued)\n'
    '    declare = _make_native_flat_declaration_factory(issued)\n'
    '    namespace = globals()\n'
    '    for name in (\n'
    '        "_make_native_flat_ports_canonical",\n'
    '        "_make_native_flat_declaration_factory",\n'
    '        "_complete_native_flat_source_declaration",\n'
    '    ):\n'
    '        del namespace[name]\n'
    '    return canonical, declare\n'
    '\n\n'
    '_native_flat_ports_canonical, _DECLARE_NATIVE_FLAT_SOURCE = (\n'
    '    _complete_native_flat_source_declaration()\n'
    ')\n'
    '_NATIVE_FLAT_PORTS_CANONICAL = _native_flat_ports_canonical\n'
)
block_start = source.index('# This finite module declaration retains no Source instance, Runtime, Task or')
old_end = '_DECLARE_NATIVE_FLAT_SOURCE = _make_native_flat_declaration_factory()\n'
block_end = source.index(old_end, block_start) + len(old_end)
old_block = source[block_start:block_end]
new_block = '\n\n' + make_canonical + '\n\n' + factory + '\n\n\n' + completion
store = source[:block_start] + new_block + source[block_end:]
ast.parse(store)
(E / 'candidate' / store_name).write_bytes(store.encode('utf-8'))
(E / 'ORIGINAL_DECLARATION_BLOCK.txt').write_bytes(old_block.encode('utf-8'))

native_name = 'src/trader/risk/native_paper.py'
native = before[native_name].decode('utf-8')
native_tree = ast.parse(native)
old_closed = {
    '_native_primary_stage_debts', '_primary_reservation_originals',
    '_primary_unknown_reservation', '_publish_native_primary_query',
    '_complete_primary_effects_with_query', '_native_query_completion_inputs',
    '_primary_query_completion_originals',
}
sets = [n for n in ast.walk(native_tree) if isinstance(n, ast.Set)
        and {e.value for e in n.elts if isinstance(e, ast.Constant)} == old_closed]
assert len(sets) == 2
lines = native.splitlines(keepends=True)
insertions = []
for node in sets:
    indent = ' ' * node.elts[-1].col_offset
    insertions.append((node.end_lineno - 1,
                       indent + '"_NATIVE_FLAT_PORTS_CANONICAL",\n'
                       + indent + '"_DECLARE_NATIVE_FLAT_SOURCE",\n'))
catalog = [n for n in ast.walk(native_tree) if isinstance(n, ast.Tuple)
           and len(n.elts) == 2 and isinstance(n.elts[0], ast.Constant)
           and n.elts[0].value == '_NATIVE_FLAT_PORTS_CANONICAL'
           and isinstance(n.elts[1], ast.Constant) and n.elts[1].value is False]
assert len(catalog) == 1
insertions.append((catalog[0].end_lineno,
                   ' ' * catalog[0].col_offset + '("_DECLARE_NATIVE_FLAT_SOURCE", False),\n'))
for offset, added in sorted(insertions, reverse=True):
    lines.insert(offset, added)
new_native = ''.join(lines)
inverse = new_native
for _, added in insertions:
    assert added in inverse
    inverse = inverse.replace(added, '', 1)
assert inverse == native
ast.parse(new_native)
(E / 'candidate' / native_name).write_bytes(new_native.encode('utf-8'))
(E / 'NATIVE_LITERAL_ADDITIONS.json').write_text(json.dumps(insertions, indent=2)+'\n', encoding='utf-8')

test_name = 'tests/unit/service/test_native_paper_query_lifecycle.py'
test_append = r'''


@pytest.mark.parametrize(
    "mutation", ["canonical_cell", "declare_cell", "canonical_code", "declare_code"]
)
def test_flat_source_declaration_private_cells_reject_donation_before_original_use(
    mutation: str,
) -> None:
    """Actual cold defining modules retain one original module-only declaration list."""
    source_root = Path(inspect.getfile(PaperRepository)).parents[3]
    code = """
import sys
from types import FunctionType
sys.path.insert(0, sys.argv[1])
from trader.risk import native_paper as native
from trader.risk.memory_store import InvalidCommit
from trader.store.repos import paper
from trader.store.repos.base import RepositoryError
from trader.sys.service import paper_financial_source as source
issuer = paper._NATIVE_PAPER_ISSUER
canonical = paper._NATIVE_FLAT_PORTS_CANONICAL
declare = paper._DECLARE_NATIVE_FLAT_SOURCE
ports = source._NATIVE_FLAT_SOURCE_PORTS
assert type(canonical) is FunctionType and type(declare) is FunctionType
assert len(ports) == 5
assert not hasattr(paper, '_NATIVE_FLAT_PORTS_ISSUED')
for name in ('_make_native_flat_ports_canonical', '_make_native_flat_declaration_factory',
             '_complete_native_flat_source_declaration'):
    assert not hasattr(paper, name)
def issued_cell(operation):
    cells = [cell for name, cell in zip(operation.__code__.co_freevars,
             operation.__closure__ or (), strict=True) if name == 'issued']
    assert len(cells) == 1
    return cells[0]
canonical_cell, declaration_cell = issued_cell(canonical), issued_cell(declare)
issued = canonical_cell.cell_contents
assert type(issued) is list and declaration_cell.cell_contents is issued
assert canonical_cell is not declaration_cell
assert any(row[0] is ports for row in issued)
paper._COLD_FLAT_DONOR_HITS = []
issuer.canonical(current=False)
canonical(ports)
def donors(first, second):
    def one(*args, **kwargs):
        _ = first
        _COLD_FLAT_DONOR_HITS.append('one')
    def two(*args, **kwargs):
        _ = first, second
        _COLD_FLAT_DONOR_HITS.append('two')
    return one, two
mutation = __SUBJECT__
operation = canonical if mutation.startswith('canonical') else declare
cell = canonical_cell if mutation.startswith('canonical') else declaration_cell
original_code = operation.__code__
if mutation.endswith('_cell'):
    cell.cell_contents = list(issued)
else:
    donor = donors(object(), object())[len(operation.__closure__ or ()) - 1]
    assert len(donor.__code__.co_freevars) == len(operation.__closure__ or ())
    operation.__code__ = donor.__code__
try:
    try:
        issuer.canonical(current=False)
        operation(*(ports,) if operation is canonical else ())
    except InvalidCommit:
        pass
    else:
        raise AssertionError('copied declaration cell or donated operation was trusted')
finally:
    operation.__code__ = original_code
    cell.cell_contents = issued
assert paper._COLD_FLAT_DONOR_HITS == []
issuer.canonical(current=False)
canonical(ports)
copied = tuple.__new__(type(ports), tuple(ports))
assert copied == ports and copied is not ports
witness = next(row for row in issued if row[0] is ports)
paper._NATIVE_FLAT_PORTS_ISSUED = [(copied, *witness[1:])]
try:
    issuer.canonical(current=False)
    canonical(ports)
    try:
        canonical(copied)
    except RepositoryError as error:
        assert str(error) == 'PAPER_NATIVE_FLAT_CANONICAL_SOURCE_REQUIRED'
    else:
        raise AssertionError('a copied ports object and legacy global minted a declaration')
finally:
    del paper._NATIVE_FLAT_PORTS_ISSUED
try:
    declare()
except RepositoryError as error:
    assert str(error) == 'PAPER_NATIVE_FLAT_SOURCE_DECLARATION_REFUSED'
else:
    raise AssertionError('the original one-use Source declaration was repeated')
assert len(issued) == 1 and issued[0][0] is ports
assert paper._COLD_FLAT_DONOR_HITS == []
del paper._COLD_FLAT_DONOR_HITS
issuer.canonical(current=False)
canonical(ports)
print('FLAT_DECLARATION_METADATA_OK')
""".replace("__SUBJECT__", repr(mutation))
    completed = subprocess.run(
        [sys.executable, "-I", "-B", "-c", code, str(source_root)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == "FLAT_DECLARATION_METADATA_OK"
'''
test = before[test_name] + test_append.encode('utf-8')
ast.parse(test.decode('utf-8'))
# Compile the generated child program, without importing product code or tests.
test_tree = ast.parse(test.decode('utf-8'))
new_test = next(n for n in test_tree.body if isinstance(n, ast.FunctionDef)
                and n.name == 'test_flat_source_declaration_private_cells_reject_donation_before_original_use')
code_assignment = next(n for n in new_test.body if isinstance(n, ast.Assign)
                       and any(isinstance(t, ast.Name) and t.id == 'code' for t in n.targets))
embedded = code_assignment.value.func.value.value
for mutation in ('canonical_cell', 'declare_cell', 'canonical_code', 'declare_code'):
    compile(embedded.replace('__SUBJECT__', repr(mutation)), '<cold-flat-declaration>', 'exec')
(E / 'candidate' / test_name).write_bytes(test)
record = {'at': datetime.now(timezone.utc).isoformat(), 'lease_sha256': hashlib.sha256(lease_raw).hexdigest(),
          'status': 'CACHE_CANDIDATE_AST_AND_EMBEDDED_PROGRAM_COMPILE_ONLY',
          'before': lease['files_before'],
          'candidate': {name: hashlib.sha256((E/'candidate'/name).read_bytes()).hexdigest()
                        for name in before},
          'new_cases': 4, 'old_cold_changed_dependency_cases': 1,
          'typing_static_runtime': 'UNRUN', 'phase5': 'OPEN'}
(E / 'AUTHOR1.json').write_text(json.dumps(record, indent=2)+'\n', encoding='utf-8')
print(json.dumps({'cache': str(E), **record}))
