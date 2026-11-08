from __future__ import annotations

import ast
import hashlib
import json
import subprocess
from collections import deque
from pathlib import Path

r = Path('C:/Users/NSDAA/CRYPTO')
w = r / '.claude/worktrees/p6-private-vault-migration-source'
q = r / '.cache/p6-full-closure/train7-pr142-inherited-repair-v1/account-record-fixtures-e11/native78-attribution-v1'
before = '6a7b771bcb8ac91d0c642a925f8c6f17a7b59189'
tracked = subprocess.check_output(['git', '-C', str(w), 'ls-files', '*.py'], encoding='utf-8').splitlines()
modules = {}
packages = set()
for path in tracked:
    parts = Path(path).with_suffix('').parts
    if parts[0] == 'src':
        parts = parts[1:]
    if parts[-1] == '__init__':
        parts = parts[:-1]
        packages.add('.'.join(parts))
    modules['.'.join(parts)] = path
edges = {name: set() for name in modules}
dynamic = {}
for name, path in modules.items():
    tree = ast.parse((w / path).read_text(encoding='utf-8'))
    package = name if name in packages else name.rpartition('.')[0]
    for node in ast.walk(tree):
        candidates = []
        if isinstance(node, ast.Import):
            candidates = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parts = package.split('.')
                prefix = '.'.join(parts[: len(parts) - node.level + 1])
                base = '.'.join(filter(None, (prefix, node.module)))
            else:
                base = node.module or ''
            candidates = [base, *(base + '.' + alias.name for alias in node.names)]
        elif isinstance(node, ast.Call) and (
            isinstance(node.func, ast.Name) and node.func.id in {'__import__', 'exec', 'eval'}
            or isinstance(node.func, ast.Attribute) and node.func.attr == 'import_module'
        ):
            dynamic.setdefault(name, []).append({'line': node.lineno, 'call': ast.unparse(node)[:350]})
            if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                candidates = [node.args[0].value]
        for candidate in candidates:
            if candidate in modules:
                edges[name].add(candidate)
            parts = candidate.split('.')
            for i in range(1, len(parts)):
                parent = '.'.join(parts[:i])
                if parent in packages and parent != name:
                    edges[name].add(parent)
targets = {'trader.sys.service.brain_admin', 'trader.sys.service.brain_account_operation'}
roots = [name for name, path in modules.items() if path.startswith('tests/hardening/')]
chains = {}
closure = set()
for origin in roots:
    pending = deque([(origin, [origin])])
    seen = set()
    while pending:
        name, chain = pending.popleft()
        if name in seen:
            continue
        seen.add(name)
        closure.add(name)
        if name in targets:
            chains.setdefault(origin, []).append(chain)
        for target in edges[name]:
            pending.append((target, chain + [target]))
hashes = {}
for name in sorted(closure):
    path = modules[name]
    data = (w / path).read_bytes()
    old = subprocess.check_output(['git', '-C', str(w), 'show', f'{before}:{path}'])
    hashes[path] = {'sha256': hashlib.sha256(data).hexdigest(), 'unchanged_before': data == old}
packet = {
    'status': 'STATIC_IMPORT_CALLEE_FRONTIER_QUALIFICATION_NOT_RUNTIME_ACCEPTANCE',
    'before': before,
    'head': 'c7dcde111b50107ad165f474618c384b33471b14',
    'algorithm': 'Tracked Python imports including from-package-import-module, relative modules and parent package initializers; conservative all AST branches including TYPE_CHECKING; constant dynamic import strings included. Every reachable original byte input compared with before.',
    'hardening_root_modules': len(roots),
    'closure_modules': len(closure),
    'target_reaching_chains': chains,
    'changed_closure': {p: row for p, row in hashes.items() if not row['unchanged_before']},
    'closure_sha256': hashes,
    'dynamic_in_closure': {name: dynamic[name] for name in sorted(closure) if name in dynamic},
    'limits': 'Import graph is conservative, not runtime function/custody proof. Resolve reached source/callee/fixture boundaries before concluding no H1-H5 replay; inspect dynamic source compilers and mutation catalogue selectors separately. Full integration gates remain OPEN.',
}
out = q / 'ORDERING_HARDENING_IMPORT_FRONTIER_E11.json'
out.write_text(json.dumps(packet, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'path': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'roots': len(roots), 'closure': len(closure), 'target_reaching_chains': chains, 'changed_closure': list(packet['changed_closure'])}, indent=2))
