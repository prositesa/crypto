"""Copy literal B5 facts into held SAFE_BOX profiles without importing project code."""
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/kimi-p6-chatgpt'
SOURCE = WT / 'src/trader_domain/brain_specs.py'
OUT = ROOT / '.cache/continuation-20261024/p6-si6a-protocol-profile'
TARGET = WT / 'src/trader_safebox/attestd/data/deciders.toml'
tree = ast.parse(SOURCE.read_bytes())
values = {}
for node in tree.body:
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        values[node.target.id] = node.value
    elif isinstance(node, ast.Assign):
        for target in node.targets:
            if isinstance(target, ast.Name):
                values[target.id] = node.value


def value(node):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        return value(values[node.id])
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        return node.attr
    if isinstance(node, (ast.Tuple, ast.List)):
        parts = []
        for item in node.elts:
            parts.extend(value(item.value) if isinstance(item, ast.Starred) else [value(item)])
        return parts
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return value(node.left) + value(node.right)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'str':
        assert len(node.args) == 1 and not node.keywords
        return str(value(node.args[0]))
    raise AssertionError(ast.dump(node))


mapping = [('CLAUDE_SPEC', 'claude_cli', 1131, 1101), ('AGY_SPEC', 'agy_cli', 1132, 1102),
           ('CODEX_SPEC', 'codex_cli', 1133, 1103), ('GROK_SPEC', 'grok_cli', 1134, 1104)]
lines = [
    '# SAFE_BOX decider profile facts; .cache/si-design/PLAN.md4.7/SI6A, brain AMENDMENT6.',
    '# Literal B5 facts copied without project imports. All tree pins remain UNKNOWN/HELD.',
    '# C9: cloud ceiling300s, FORECASTER/ADVISOR150s, FINAL210s; deadline margin2s.',
    '# No runnable profile or runtime authority: release tree pins are still unknown.',
    '# Codex deliberately omits -o/{last_file}: answers must come from attestd-owned pipes.',
    'format = 1', '', '[limits]', 'max_concurrent = 3', 'per_provider = 1',
    'rss_cap_mib = 1536', 'raw_output_cap_bytes = 4194304', 'answer_cap_bytes = 65536',
    'argv_prompt_limit_bytes = 126976', '',
]
copied = []
for name, provider, runner, cli in mapping:
    spec = values[name]
    assert isinstance(spec, ast.Call)
    fields = {kw.arg: kw.value for kw in spec.keywords}
    version = value(fields['version_pin'])
    binary = value(fields['binary_name'])
    argv = value(fields['argv_template'])
    if provider == 'codex_cli':
        index = argv.index('-o')
        assert argv[index + 1] == '{last_file}'
        argv = argv[:index] + argv[index + 2:]
    row = {
        'provider': provider, 'runner_uid': runner, 'cli_uid': cli,
        'binary': f'/data/bin/{provider}/{version}/bin/{binary}', 'version': version,
        'tree_sha256': '', 'outer_timeout_ms': 300000, 'argv': argv,
        'env': value(values['BASE_ENV']) + value(fields['env_required']),
        'prompt_via': value(fields['prompt_via']), 'system_via': value(fields['system_via']),
        'model_pattern': value(fields['model_regex']),
    }
    lines.append('[[profiles]]')
    for key, item in row.items():
        lines.append(key + ' = ' + json.dumps(item, ensure_ascii=True))
    lines.append('')
    copied.append(row)
assert not TARGET.exists() or 'outer_timeout_ms' not in TARGET.read_text(encoding='utf-8')
TARGET.write_text('\n'.join(lines), encoding='utf-8', newline='\n')
receipt = {
    'source': str(SOURCE), 'source_sha256': hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
    'target': str(TARGET), 'target_sha256': hashlib.sha256(TARGET.read_bytes()).hexdigest(),
    'profiles': copied, 'project_imports': False, 'runtime_or_release_proof': False,
    'deliberate_AMEND6_delta': 'Codex excludes exact -o/{last_file} pair; old B5 unchanged.',
    'unknown_facts': ['all tree hashes'],
    'timeout_authority': 'brain PLAN C9 line116: role150/150/210s, cloud ceiling300s, min(deadline-now-2s). Role-category mapping is explicit, not inferred from absent episode/kind.',
}
(OUT / 'data-provenance.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'target_sha256': receipt['target_sha256'], 'profiles': len(copied), 'all_held': True}))
