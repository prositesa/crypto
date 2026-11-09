import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-store-health'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/operating-consumer-v1/store-health-preflight-v1'
PRIOR = '6093389b2c891d4a3ecc51e689e9370fe636cea5'
old_proof = (Q / 'SOURCE_PROOF_E11.json').read_bytes()
assert hashlib.sha256(old_proof).hexdigest() == '967ea7a0ab02170a2e92d73161d64c293018bd3af27fd344ddde744d4edef34a'
(Q / 'SOURCE_PROOF_609_BEFORE_UNKNOWN_SHORTCIRCUIT.json').write_bytes(old_proof)
def old(name): return subprocess.check_output(['git', 'show', PRIOR + ':' + name], cwd=W)
def dump(node): return ast.dump(node, include_attributes=False)
source = 'src/trader/sys/service/operating_reader.py'
left = ast.parse(old(source).decode('utf-8'))
right = ast.parse((W / source).read_text(encoding='utf-8'))
group = next(node for node in right.body if isinstance(node, ast.ClassDef) and node.name == 'NativeOperatingReader')
current = next(node for node in group.body if isinstance(node, ast.FunctionDef) and node.name == 'operating')
original_group = next(node for node in left.body if isinstance(node, ast.ClassDef) and node.name == 'NativeOperatingReader')
original = next(node for node in original_group.body if isinstance(node, ast.FunctionDef) and node.name == 'operating')
restored = copy.deepcopy(current)
assert isinstance(restored.body[2], ast.If) and ast.unparse(restored.body[2].test) == 'snapshot is None'
restored.body.pop(2)
assert isinstance(restored.body[3], ast.If) and ast.unparse(restored.body[3].test) == 'now is None'
restored.body[3].test = copy.deepcopy(original.body[3].test)
assert dump(restored) == dump(original)
index = group.body.index(current)
group.body[index] = copy.deepcopy(original)
assert dump(left) == dump(right)
test = 'tests/unit/service/test_native_store_operating.py'
before_nodes = {node.name: node for node in ast.parse(old(test).decode('utf-8')).body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
after_nodes = {node.name: node for node in ast.parse((W / test).read_text(encoding='utf-8')).body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
assert all(dump(node) == dump(after_nodes[name]) for name, node in before_nodes.items())
assert after_nodes.keys() - before_nodes.keys() == {'test_missing_store_observation_never_consults_an_owned_clock_getter'}
subprocess.run(['C:/Python314/python.exe', '-I', '-X', 'utf8', str(Q / 'prove_health_source_e11.py')], cwd=W, check=True)
proof_path = Q / 'SOURCE_PROOF_E11.json'
proof = json.loads(proof_path.read_text(encoding='utf-8'))
assert proof['new_native_cases'] == 22
proof['checks']['mypy10'] = 'PRIOR8_UNCHANGED_PLUS_CURRENT_AFFECTED2_GREEN'
proof['checks']['ruff10'] = 'PRIOR8_UNCHANGED_PLUS_CURRENT_AFFECTED2_GREEN'
proof['checks']['format10'] = 'PRIOR8_UNCHANGED_PLUS_CURRENT_AFFECTED2_GREEN'
proof['shortcircuit'] = {'prior': PRIOR, 'prior_current_PG': 'GREEN171/CLEAN_STATIC_ONLY_SUPERSEDED_SOURCE', 'whole_source_inverse_only_unknown_If_early_return': 'EXACT', 'all_prior20_new_controls_AST': 'EXACT', 'new_getter0_cases': ['no-store', 'closed'], 'native': 'ALL22_UNRUN'}
proof['preparation_failures'].append('Self preflight found optional clock lookup before absent Store return; corrected only early return and added real no-store/closed donated-clock-getter0 controls. No native failure invented; original609/PG GREEN retained.')
proof_path.write_text(json.dumps(proof, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
sha = hashlib.sha256(proof_path.read_bytes()).hexdigest()
hf = W / 'docs/HANDOFF.md'
before = hf.read_bytes()
text = before.decode('utf-8')
previous = next(line for line in text.splitlines() if line.startswith('E11 / e11_takeover / win-naji CURRENT STORE_HEALTH '))
now = previous.replace('SOURCE_FROZEN_STATIC10_GREEN_NATIVE20_UNRUN', 'SOURCE_FROZEN_STATIC_GREEN_NATIVE22_UNRUN').replace('967ea7a0ab02170a2e92d73161d64c293018bd3af27fd344ddde744d4edef34a', sha).replace('New20 genuine controls', 'New22 genuine controls')
now += ' Self-source preflight609 found unneeded Clock lookup on missing snapshot; early unknown return now precedes it, with 2 genuine no-store/closed getter0 controls and exact whole-source/prior20-test inverse. Prior609 PG GREEN171/CLEAN retained static-only; current affected Ruff/format/mypy2 GREEN with other8 inputs unchanged. Original S1 test-only causal branch from0d6 next during this freeze, no source/new native acceptance before Root witness.'
assert text.count(previous) == 1
text = text.replace(previous, now, 1)
old_row = next(line for line in text.splitlines() if line.startswith('| P5 native Store integrity and audit operating facts |'))
row = old_row.replace('967ea7a0', sha[:8]).replace('NEW20native', 'NEW22native').replace('Ruff/format/strict mypy10 GREEN', 'Prior8 unchanged+current2 Ruff/format/strict mypy GREEN')
assert text.count(old_row) == 1
text = text.replace(old_row, row, 1)
text = text.replace('عشرون ضابطًا فعليًا جاهزة', 'اثنان وعشرون ضابطًا فعليًا جاهزة', 1)
assert hf.read_bytes() == before
hf.write_text(text, encoding='utf-8', newline='\n')
(Q / 'UNKNOWN_SHORTCIRCUIT_INVERSE_E11.json').write_text(json.dumps({'prior': PRIOR, 'source_proof_sha256': sha, 'whole_source_inverse': 'EXACT', 'old20_whole_test_nodes_inverse': 'EXACT', 'new2': 'UNRUN', 'statics_affected2': 'GREEN', 'prior_other8_files': 'EXACT'}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'source_proof_sha256': sha, 'native22': 'UNRUN'}))
