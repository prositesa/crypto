import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime'
P = Path(__file__).parent.parent
BASE = 'dbd674c91'
paths = ['src/trader/sys/service/recon_runtime.py', 'src/trader/store/repos/recon_runtime.py', 'src/trader/execution/protection.py']

def git(*args):
    return subprocess.check_output(['git', '-C', str(WT), *args]).decode('utf-8').strip()
def dump(node):
    return ast.dump(node, include_attributes=False)
def named(tree):
    rows = {}
    def visit(node, parent):
        if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            parent = (*parent, node.name)
            rows['.'.join(parent)] = node
        for child in ast.iter_child_nodes(node):
            visit(child, parent)
    visit(tree, ())
    return rows
def assigned(node):
    if isinstance(node, ast.Assign):
        return {target.id for target in node.targets if isinstance(target, ast.Name)}
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return {node.target.id}
    return set()

oldtrees = {p: ast.parse(git('show', BASE + ':' + p)) for p in paths}
newtrees = {p: ast.parse((WT / p).read_text(encoding='utf-8')) for p in paths}
oldmaps = {p: named(tree) for p, tree in oldtrees.items()}
newmaps = {p: named(tree) for p, tree in newtrees.items()}
restored = {}

# Validate the complete publisher inverse, including its original nested callback.
key = 'NativeLocalStateSource._publish_full_owned'
oldfn = oldmaps[paths[0]][key]
oldassign = {next(iter(assigned(n))): n for n in oldfn.body if assigned(n)}
oldwrite = oldmaps[paths[0]][key + '.write']
oldmarker = next(n for n in ast.walk(oldwrite) if isinstance(n, ast.Assign) and 'marker' in assigned(n))
class FullInverse(ast.NodeTransformer):
    def visit_Assign(self, node):
        names = assigned(node)
        if names & {'has_absences', 'absence_proofs'}:
            return None
        if names & {'publication_bytes', 'data'}:
            name = next(iter(names))
            return copy.deepcopy(oldassign[name])
        return self.generic_visit(node)
    def visit_AnnAssign(self, node):
        if assigned(node) & {'absence_data', 'absence_references'}:
            return None
        return self.generic_visit(node)
    def visit_If(self, node):
        if isinstance(node.test, ast.Name):
            if node.test.id in {'has_absences', 'absence_proofs'}:
                return None
            if node.test.id == 'absence_references':
                return copy.deepcopy(oldmarker)
        if isinstance(node.test, ast.BoolOp) and any(isinstance(n, ast.Name) and n.id == 'has_chains' for n in ast.walk(node.test)):
            node.test = ast.parse('publication_bytes is not None', mode='eval').body
        return self.generic_visit(node)
inverse = FullInverse().visit(copy.deepcopy(newmaps[paths[0]][key]))
assert dump(inverse) == dump(oldfn), 'complete publisher inverse'
restored[key] = inverse

# Original empty marker ABI, every old guard, five keys and append stay exact.
key = 'NativeReconRepository._publication_marker_pending'
before = oldmaps[paths[1]][key]
after = copy.deepcopy(newmaps[paths[1]][key])
after.args.kwonlyargs = []
after.args.kw_defaults = []
class MarkerInverse(ast.NodeTransformer):
    def visit_Assign(self, node):
        if assigned(node) == {'audit'}:
            return None
        return self.generic_visit(node)
    def visit_AnnAssign(self, node):
        if assigned(node) == {'keys'}:
            return None
        return self.generic_visit(node)
    def visit_For(self, node):
        if isinstance(node.target, ast.Name) and node.target.id == 'reference':
            return None
        return self.generic_visit(node)
    def visit_BoolOp(self, node):
        node = self.generic_visit(node)
        node.values = [value for value in node.values if not any(isinstance(n, ast.Name) and n.id == 'position_absence_effects' for n in ast.walk(value))]
        return node
    def visit_Dict(self, node):
        node = self.generic_visit(node)
        for i, keynode in enumerate(node.keys):
            if isinstance(keynode, ast.Constant) and keynode.value == 'position_absence_effects':
                node.values[i] = ast.List(elts=[], ctx=ast.Load())
        return node
after = MarkerInverse().visit(after)
after.body[0] = copy.deepcopy(before.body[0])
assert dump(after) == dump(before), 'complete marker inverse'
restored[key] = after

# Earlier critical-method inverses are independently recomputed by the existing
# bounded proof script; no original nodes are replaced without that qualification.
bounded = json.loads((P / 'SOURCE_ABSENCE_WIP_PROOF.json').read_text(encoding='utf-8'))
assert len(bounded['critical_original_method_inverses_AST_exact']) == 8
for name in bounded['critical_original_method_inverses_AST_exact']:
    key = 'NativeLocalStateSource.' + name
    restored[key] = copy.deepcopy(oldmaps[paths[0]][key])
restored['ProtectionDesk.__init__'] = copy.deepcopy(oldmaps[paths[2]]['ProtectionDesk.__init__'])

def imports(tree):
    return sorted(dump(n) for n in ast.walk(tree) if isinstance(n, ast.Import | ast.ImportFrom))

class ModuleInverse(ast.NodeTransformer):
    def __init__(self, file):
        self.file, self.path = file, []
        self.old = oldmaps[file]
    def visit_ClassDef(self, node):
        key = '.'.join((*self.path, node.name))
        if key not in self.old:
            return None
        self.path.append(node.name)
        node = self.generic_visit(node)
        self.path.pop()
        original = self.old[key]
        allowedfields = {n.target.id for n in original.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)}
        node.body = [n for n in node.body if not (isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id not in allowedfields)]
        return node
    def function(self, node):
        key = '.'.join((*self.path, node.name))
        if key not in self.old:
            return None
        if key in restored:
            return copy.deepcopy(restored[key])
        assert dump(node) == dump(self.old[key]), (self.file, key)
        return node
    visit_FunctionDef = function
    visit_AsyncFunctionDef = function

reports = []
for file in paths:
    oldtree = oldtrees[file]
    tree = ModuleInverse(file).visit(copy.deepcopy(newtrees[file]))
    original_assignments = set().union(*(assigned(n) for n in oldtree.body))
    tree.body = [n for n in tree.body if not assigned(n) or assigned(n) <= original_assignments]
    # Restore import declarations only; report their actual full delta explicitly.
    oldimports = [copy.deepcopy(n) for n in oldtree.body if isinstance(n, ast.Import | ast.ImportFrom)]
    oldtype = next(n for n in oldtree.body if isinstance(n, ast.If) and isinstance(n.test, ast.Name) and n.test.id == 'TYPE_CHECKING')
    first = next(i for i, n in enumerate(tree.body) if isinstance(n, ast.Import | ast.ImportFrom))
    tree.body = [n for n in tree.body if not isinstance(n, ast.Import | ast.ImportFrom)]
    tree.body[first:first] = oldimports
    for i, n in enumerate(tree.body):
        if isinstance(n, ast.If) and isinstance(n.test, ast.Name) and n.test.id == 'TYPE_CHECKING':
            tree.body[i] = copy.deepcopy(oldtype)
    if file == paths[0]:
        for n in tree.body:
            if isinstance(n, ast.Assign) and assigned(n) == {'_NATIVE_RECON_STORE_OPERATIONS'}:
                assert isinstance(n.value, ast.Tuple)
                n.value.elts = [item for item in n.value.elts if not (isinstance(item, ast.Attribute) and item.attr in {'_position_absence_proofs_pending', '_position_absences_pending'})]
    assert dump(tree) == dump(oldtree), ('whole module inverse', file)
    reports.append({'file': file, 'whole_module_inverse_AST_exact': True, 'import_declarations_before': imports(oldtree), 'import_declarations_after': imports(newtrees[file]), 'source_sha256': hashlib.sha256((WT / file).read_bytes()).hexdigest()})
packet = {'grade': 'WHOLE_THREE_ORIGINAL_MODULE_AST_INVERSES_EXACT_SOURCE_ONLY_NOT_NATIVE_ACCEPTANCE', 'source_head': git('rev-parse', 'HEAD'), 'base': git('rev-parse', BASE), 'modules': reports, 'independently_verified_complete_new_inverses': ['Source._publish_full_owned incl original write callback', 'NativeReconRepository._publication_marker_pending incl oldemptyABI/guards/schema'], 'critical_bounded_inverses': bounded['critical_original_method_inverses_AST_exact'], 'imports': 'Declared native types/Store runtime WriterConnection and closed DATA imports only; actual architecture/affected native gate stillrequired. No unchanged behavior inferred merely from AST if dependency inputs differ.', 'all_new_producer_native_and_receiver': 'UNRUN/UNAUTHORED; unsupportednonzeroclosure heldforUID134 genuineproducer, fullphaseOPEN.', 'limits': 'AST/source scope proof only. Original eight inverse assertions from boundedproof are valid because immutable5af source hashes match that proof; no oldmethods refactor/move. Original preps/errors and earlierREDs retained.'}
assert all(row['source_sha256'] == next(item['source_sha256'] for item in bounded['scope'] if item['file'] == row['file']) for row in reports)
out = P / 'SOURCE_ABSENCE_WHOLE_INVERSES.json'
out.write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8', newline='\n')
print(hashlib.sha256(out.read_bytes()).hexdigest())
