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
files = ['src/trader/sys/service/recon_runtime.py', 'src/trader/store/repos/recon_runtime.py', 'src/trader/execution/protection.py']

def git(*args):
    return subprocess.check_output(['git', '-C', str(WT), *args]).decode('utf-8').strip()

def dump(node):
    return ast.dump(node, include_attributes=False)

def catalog(tree):
    result = {}
    def visit(node, path):
        if isinstance(node, ast.ClassDef):
            path = (*path, node.name)
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            path = (*path, node.name)
            result['.'.join(path)] = node
        for child in ast.iter_child_nodes(node):
            visit(child, path)
    visit(tree, ())
    return result

allowed = {
    files[0]: {'NativeLocalStateSource.' + name for name in ['__init__', '_check', '_check_desk', 'capture_pass', '_validate_full_pass', '_publish_full_owned', '_publish_full_owned.write', '_prepare_native_algo_batch', '_complete_native_algo_publication', 'publish_pass']},
    files[1]: {'NativeReconRepository._publication_marker_pending'},
    files[2]: {'ProtectionDesk.__init__'},
}
old, new, oldtrees, newtrees, rows = {}, {}, {}, {}, []
for file in files:
    oldtrees[file] = ast.parse(git('show', BASE + ':' + file))
    newtrees[file] = ast.parse((WT / file).read_text(encoding='utf-8'))
    old[file], new[file] = catalog(oldtrees[file]), catalog(newtrees[file])
    missing = set(old[file]) - set(new[file])
    changed = {name for name in old[file] if name in new[file] and dump(old[file][name]) != dump(new[file][name])}
    assert not missing, (file, missing)
    assert changed <= allowed[file], (file, changed - allowed[file])
    rows.append({'file': file, 'original_named_nodes': len(old[file]), 'changed_original_nodes': sorted(changed), 'all_other_original_named_nodes_AST_exact': True, 'new_nodes': sorted(set(new[file]) - set(old[file])), 'source_sha256': hashlib.sha256((WT / file).read_bytes()).hexdigest()})

new_names = {'_SOURCE_ORIGINAL_CAPTURE_POSITION_ABSENCES', '_SOURCE_ORIGINAL_VALIDATE_POSITION_ABSENCES', '_SOURCE_ORIGINAL_CLOSED_POSITION_OBLIGATIONS', '_SOURCE_ORIGINAL_VALIDATE_ABSENCE_COMMIT'}

class Inverse(ast.NodeTransformer):
    def __init__(self, name):
        self.name = name
    def visit_Expr(self, node):
        if isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Attribute) and node.value.func.attr == '_validate_native_position_absences':
            return None
        return self.generic_visit(node)
    def visit_For(self, node):
        if isinstance(node.target, ast.Name) and node.target.id in {'absence', 'guard'}:
            return None
        return self.generic_visit(node)
    def visit_AnnAssign(self, node):
        if isinstance(node.target, ast.Name) and node.target.id == 'absence_guards':
            return None
        if isinstance(node.target, ast.Attribute) and node.target.attr == '_issued_position_absences':
            return None
        return self.generic_visit(node)
    def visit_Assign(self, node):
        if any(isinstance(target, ast.Name) and target.id == 'absences' for target in node.targets):
            return None
        if any(isinstance(target, ast.Attribute) and target.attr == 'absence_guards' for target in node.targets):
            return None
        return self.generic_visit(node)
    def visit_If(self, node):
        if isinstance(node.test, ast.UnaryOp) and isinstance(node.test.op, ast.Not) and isinstance(node.test.operand, ast.Name) and node.test.operand.id == 'selections':
            return None
        return self.generic_visit(node)
    def visit_Call(self, node):
        node = self.generic_visit(node)
        if isinstance(node.func, ast.Name) and node.func.id == '_NativeCapturedPass' and node.args and isinstance(node.args[-1], ast.Name) and node.args[-1].id == 'absences':
            node.args.pop()
        return node
    def visit_Tuple(self, node):
        node = self.generic_visit(node)
        node.elts = [item for item in node.elts if not (isinstance(item, ast.Name) and item.id in new_names) and not (isinstance(item, ast.Starred) and isinstance(item.value, ast.Name) and item.value.id == '_NATIVE_ABSENCE_DESK_OPERATIONS')]
        return node

critical = []
for name in ['__init__', '_check', '_check_desk', 'capture_pass', '_validate_full_pass', '_prepare_native_algo_batch', '_complete_native_algo_publication']:
    key = 'NativeLocalStateSource.' + name
    inverse = Inverse(name).visit(copy.deepcopy(new[files[0]][key]))
    assert dump(inverse) == dump(old[files[0]][key]), name
    critical.append(name)
# Restore only the replaced old missing-row refusal in this original method.
key = 'NativeLocalStateSource.publish_pass'
before = old[files[0]][key]
original_if = next(n for n in ast.walk(before) if isinstance(n, ast.If) and any(isinstance(x, ast.Constant) and x.value == 'RECON_NATIVE_POSITION_ABSENCE_PUBLICATION_REQUIRED' for x in ast.walk(n)))
after = copy.deepcopy(new[files[0]][key])
at = [i for i, n in enumerate(after.body) if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Attribute) and n.value.func.attr == '_validate_native_position_absences']
assert len(at) == 1
after.body[at[0]] = copy.deepcopy(original_if)
assert dump(after) == dump(before)
critical.append('publish_pass')
# Original Protection constructor changes only the added private union annotation.
key = 'ProtectionDesk.__init__'
before, after = old[files[2]][key], copy.deepcopy(new[files[2]][key])
annotation = next(n.annotation for n in before.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Attribute) and n.target.attr == '_native_recon_prepared')
for n in after.body:
    if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Attribute) and n.target.attr == '_native_recon_prepared':
        n.annotation = copy.deepcopy(annotation)
assert dump(after) == dump(before)
assert not git('diff', BASE, '--', 'tests', 'src/trader_domain', 'src/trader/execution/oms.py', 'src/trader/sys/service/runtime_inputs.py', 'src/trader/store/repos/recon_positions.py', 'src/trader/store/repos/execution.py')
changed_files = git('diff', '--name-only', BASE, '--', 'src').splitlines()
assert sorted(changed_files) == sorted(files)
data = {'grade': 'COHERENT_THREE_FILE_SOURCE_WIP_NOT_READY_NATIVE_AND_WHOLE_MODULE_INVERSE_PENDING', 'base': git('rev-parse', BASE), 'scope': rows, 'critical_original_method_inverses_AST_exact': critical, 'original_protection_constructor_only_added_union_annotation': True, 'all_original_tests_Domain_OMS_runtimeInputs_reportedPosition_and_qualifiedrowprimitive_bytes_unchanged': True, 'source_status': 'True original authenticated empty-obligation absence path wired through capture/currentvalidation/read-onlyallproofprepare BEFORE any originalOMS/report mutation/oneFULL/actualmarkerrefs/realCOMMIT/taskretirement. Unsupportednonzero and recoverednonzero-derived predecessor remainHELD for UID134 genuineclosureproducer; no legacyCLOSED/reduced==filled policy.', 'statics': 'Ruff/format/strictmypy3GREEN after disclosed preparation corrections.', 'preparation_evidence': ['ABSENCE_RETIRE_PREP.json +original brokenbytes: newfinallyloop misplaced, restoredcompleteoriginalbranch before statics/native', 'ABSENCE_NOQA_PREP.json +originalbrokenbytes: narrowedRUF100 removed olddirectives; originalscoped directives restored, codeASTunchanged by restoration; fullRuffGREEN'], 'remaining': 'New wholeactualSource receiver test stillUNAUTHORED. Root159/actualregistry/readfixture feasibility andUIDclose ABI integration remain. Complete _publish_full_owned/finalmarker inverse proof pending before readiness/native. No defaultPG/native/rootready/merge/phase acceptance inferred. Protectionwriter needs sequentialrelease toUID afterthis sourcecheckpoint.'}
path = P / 'SOURCE_ABSENCE_WIP_PROOF.json'
path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8', newline='\n')
print(hashlib.sha256(path.read_bytes()).hexdigest())
