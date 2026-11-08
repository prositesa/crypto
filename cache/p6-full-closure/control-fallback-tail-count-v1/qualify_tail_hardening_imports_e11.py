from __future__ import annotations

import ast
import hashlib
import json
import subprocess
from collections import deque
from pathlib import Path

r = Path('C:/Users/NSDAA/CRYPTO')
w = r / '.claude/worktrees/p6-control-native-tail'
q = r / '.cache/p6-full-closure/control-fallback-tail-count-v1'
old_path = r / '.cache/p6-full-closure/train7-pr142-inherited-repair-v1/account-record-fixtures-e11/native78-attribution-v1/ORDERING_HARDENING_IMPORT_FRONTIER_E11.json'
old = json.loads(old_path.read_text(encoding='utf-8'))
source = '2363d3cdc34a4724311baa555ceaf9832b866207'
base = 'b2d8e0bb5e6dafebdaacfe31cecbd3b26fbb7263'
c7 = 'c7dcde111b50107ad165f474618c384b33471b14'


def tree(commit: str) -> dict[str, str]:
    data = subprocess.check_output(['git', '-C', str(w), 'ls-tree', '-r', '-z', commit])
    result = {}
    for line in data.split(b'\0'):
        if line:
            header, path = line.split(b'\t', 1)
            result[path.decode('utf-8')] = header.split()[2].decode('ascii')
    return result


current, before, prior = tree(source), tree(base), tree(c7)
assert set(current) == set(before)
modules = {}
packages = set()
for path in current:
    if not path.endswith('.py'):
        continue
    parts = Path(path).with_suffix('').parts
    if parts[0] == 'src':
        parts = parts[1:]
    if parts[-1] == '__init__':
        parts = parts[:-1]
        packages.add('.'.join(parts))
    modules['.'.join(parts)] = path
edges = {name: set() for name in modules}
for name, path in modules.items():
    root = ast.parse((w / path).read_text(encoding='utf-8'))
    package = name if name in packages else name.rpartition('.')[0]
    for node in ast.walk(root):
        candidates = []
        if isinstance(node, ast.Import):
            candidates = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            prefix = '.'.join(package.split('.')[: len(package.split('.')) - node.level + 1]) if node.level else ''
            mod = '.'.join(filter(None, (prefix, node.module))) if node.level else node.module or ''
            candidates = [mod, *(mod + '.' + a.name for a in node.names)]
        elif isinstance(node, ast.Call) and (isinstance(node.func, ast.Name) and node.func.id == '__import__' or isinstance(node.func, ast.Attribute) and node.func.attr == 'import_module'):
            if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                candidates = [node.args[0].value]
        for candidate in candidates:
            if candidate in modules:
                edges[name].add(candidate)
            for i in range(1, len(candidate.split('.'))):
                parent = '.'.join(candidate.split('.')[:i])
                if parent in packages and parent != name:
                    edges[name].add(parent)
roots = sorted(name for name, path in modules.items() if path.startswith('tests/hardening/'))
closure = set()
chains = {}
target = 'trader.sys.service.control_fallback_codec'
for origin in roots:
    seen = set()
    pending = deque([(origin, [origin])])
    while pending:
        name, chain = pending.popleft()
        if name in seen:
            continue
        seen.add(name)
        closure.add(name)
        if name == target:
            chains[origin] = chain
        for name2 in sorted(edges[name]):
            pending.append((name2, chain + [name2]))
paths = {modules[name] for name in closure}
assert paths == set(old['closure_sha256'])
changed_base = sorted(path for path in paths if current[path] != before[path])
changed_c7 = sorted(path for path in paths if current[path] != prior[path])
assert changed_base == changed_c7 == ['src/trader/sys/service/control_fallback_codec.py']
hardening_inputs = {path: current[path] for path in current if path.startswith('tests/hardening/')}
assert all(current[path] == before[path] == prior[path] for path in hardening_inputs)
result = {
    'status': 'CURRENT_H1_H5_IMPORT_FRONTIER_EXACT_TO_PRIOR_TOPOLOGY_SOURCE_ONLY',
    'source': source,
    'compared': {'b2': base, 'c7': c7},
    'method': 'Conservative all AST branches inclTYPE_CHECKING, from-package-import-module, relative imports, parentpackage initializers and constant dynamic imports; no product/test import or execution. Gitblob comparison of every reachedinput.',
    'prior_frontier_path': str(old_path),
    'prior_frontier_sha256': hashlib.sha256(old_path.read_bytes()).hexdigest(),
    'root_modules': len(roots),
    'closure_modules': len(closure),
    'closure_paths_exact_prior736': True,
    'changed_vs_b2_and_c7': changed_base,
    'all_other_closure_inputs_byte_exact': True,
    'potential_import_only_chains': chains,
    'unchanged_hardening_inputs_blob_sha1': hardening_inputs,
    'closure_blob_sha1': {path: current[path] for path in sorted(paths)},
    'limits': 'Potential importreach is NOT invocation. Final runtimecallee/globalAST scanner/catalogue/digest disposition follows actual source/fixture inspection; no nativepass or wholesale waiver.',
}
p = q / 'HARDENING_CURRENT_IMPORT_FRONTIER_E11.json'
p.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(p), 'sha256': hashlib.sha256(p.read_bytes()).hexdigest(), 'roots': len(roots), 'closure': len(closure), 'changed': changed_base, 'potential_import_chains': chains}, indent=2))
