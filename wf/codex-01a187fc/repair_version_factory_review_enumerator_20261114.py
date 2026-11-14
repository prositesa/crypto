"""Preserve read-only census refusal; include AST definitions nested under ordinary blocks."""
from pathlib import Path
import ast
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
V = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/version-runtime-next-v1'
E = V / 'integrated-review-v1/factory-review-workflow-refusal-v1'
oldpath = R / '_wf/codex-01a187fc/review_version_factory_source28_20261114.py'
target = R / '_wf/codex-01a187fc/review_version_factory_source28_v2_20261114.py'
raw = oldpath.read_bytes()
old = b'''def functions(node, prefix=''):
    result = {}
    for child in node.body:
        if isinstance(child, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            name = prefix + child.name
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                result[name] = child
            result.update(functions(child, name + '.'))
    return result
'''
new = b'''def functions(node, prefix=''):
    result = {}
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            name = prefix + child.name
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                result[name] = child
            result.update(functions(child, name + '.'))
        else:
            result.update(functions(child, prefix))
    return result
'''
assert raw.count(old) == 1 and not E.exists() and not target.exists()
candidate = raw.replace(old, new).replace(b"FACTORY_NATIVE_SOURCE28_REVIEW_PREPARATION_REFUSAL.json", b"FACTORY_NATIVE_SOURCE28_REVIEW_PREPARATION_V2_REFUSAL.json")
assert candidate.replace(new, old).replace(b"FACTORY_NATIVE_SOURCE28_REVIEW_PREPARATION_V2_REFUSAL.json", b"FACTORY_NATIVE_SOURCE28_REVIEW_PREPARATION_REFUSAL.json") == raw
ast.parse(candidate.decode('utf-8'))
E.mkdir()
(E / 'ORIGINAL_WORKFLOW.py').write_bytes(raw)
target.write_bytes(candidate)
sha = lambda b: hashlib.sha256(b).hexdigest()
(E / 'PROOF.json').write_bytes((json.dumps({'status': 'READ_ONLY_WORKFLOW_CENSUS_REFUSAL_RETAINED',
    'cause': 'Initial recursive enumerator visited direct function/class bodies only, omitting server definitions nested under ordinary control-flow blocks. Source-preservation comparison and Clock finding are unchanged.',
    'protocol_stub_explanation': 'Initial unmeasured explanation to Parent retracted; Protocol stubs were not the cause.',
    'original_sha256': sha(raw), 'corrected_sha256': sha(candidate), 'whole_inverse_exact': True,
    'checks_weakened': False, 'source_or_runtime_action': False}, indent=2) + '\n').encode())
print(json.dumps({'workflow': str(target), 'sha256': sha(candidate), 'proof_sha256': sha((E / 'PROOF.json').read_bytes())}))
