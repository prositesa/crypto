from pathlib import Path
import ast
import copy
import hashlib
import io
import json
import subprocess
import tarfile

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-stagea-native-account'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/stagea-native-account-v1'
BASE = 'dbe46842bc0cdd140511a66fdea396d096869570'
HEAD = 'ab99e3aaefc4276356f097bfe58bb31dc239247c'
FILES = ['src/trader/risk/paper_config.py', 'src/trader/store/repos/paper.py', 'src/trader/admin/ctl/market_source.py']

def archive(ref):
    raw = subprocess.check_output(['git', 'archive', '--format=tar', ref], cwd=W)
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        return {member.name: archive.extractfile(member).read() for member in archive if member.isfile()}

def normalized(node):
    return ast.dump(node, include_attributes=False)

def named(tree, name):
    found = [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == name]
    assert len(found) == 1, (name, len(found))
    return found[0]

before, after = archive(BASE), archive(HEAD)
inverses = {}
for rel in FILES:
    old = ast.parse(before[rel].decode('utf-8'))
    current = ast.parse(after[rel].decode('utf-8'))
    inverse = copy.deepcopy(current)
    if rel.endswith('paper_config.py'):
        owner = named(inverse, 'NativePaperConfigurationOwner')
        assert len([node for node in owner.body if isinstance(node, ast.FunctionDef) and node.name == 'read_account_keys']) == 1
        owner.body = [node for node in owner.body if not isinstance(node, ast.FunctionDef) or node.name != 'read_account_keys']
        observation = named(inverse, '_NativeConfigurationObservation')
        added = [node for node in observation.body if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == 'source']
        assert len(added) == 1 and normalized(added[0].value) == normalized(ast.Constant(None))
        observation.body.remove(added[0])
        observe = named(inverse, 'observe_native_read')
        target = normalized(ast.parse('proof.source is not result', mode='eval').body)
        changed = 0
        for node in ast.walk(observe):
            if isinstance(node, ast.BoolOp):
                kept = [value for value in node.values if normalized(value) != target]
                changed += len(node.values) - len(kept)
                node.values = kept
        assert changed == 1
        inverses[rel] = {'removed': ['ONE optional observation field', 'ONE new whole account accessor', 'ONE returned-source identity predicate']}
    elif rel.endswith('/paper.py'):
        capture = named(inverse, '_capture_native_work')
        calls = [node for node in ast.walk(capture) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == '_NativeConfigurationObservation']
        assert len(calls) == 1 and len(calls[0].args) == 5 and normalized(calls[0].args[-1]) == normalized(ast.Name(id='result', ctx=ast.Load()))
        calls[0].args.pop()
        inverses[rel] = {'removed': ['ONE exact returned Source2 argument to original READ observation constructor']}
    else:
        required = named(inverse, '_required_keys')
        assert required.args.args[-1].arg == 'repository' and len(required.args.defaults) == 1
        required.args.args.pop()
        required.args.defaults.pop()
        assert isinstance(required.body[1], ast.If)
        assert 'type(repository) is NativePaperRiskRepository' in ast.unparse(required.body[1].test)
        required.body.pop(1)
        collector = named(inverse, '_collect_native_stage_a')
        calls = [node for node in ast.walk(collector) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == '_required_keys']
        assert len(calls) == 1 and len(calls[0].args) == 3 and isinstance(calls[0].args[-1], ast.Name) and calls[0].args[-1].id == 'repository'
        calls[0].args.pop()
        inverses[rel] = {'removed': ['ONE optional repository argument and native PAPER branch', 'ONE collector repository call argument']}
    assert normalized(inverse) == normalized(old), rel
    inverses[rel]['whole_module_AST_inverse'] = 'EXACT'
    inverses[rel]['source_sha256'] = hashlib.sha256(after[rel]).hexdigest()

allowed = set(FILES) | {'AGENTS.md', 'docs/HANDOFF.md'}
common_other = [rel for rel in before if rel not in allowed]
assert all(after.get(rel) == before[rel] for rel in common_other)
new = sorted(set(after) - set(before))
assert new == ['tests/unit/service/test_native_stage_a_account.py'], new
test = ast.parse(after[new[0]].decode('utf-8'))
tests = [node.name for node in test.body if isinstance(node, ast.FunctionDef) and node.name.startswith('test_')]
assert len(tests) == 2
for node in ast.walk(test):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args:
        literal = ast.literal_eval(node.args[0])
        assert 'request' not in (literal.split(',') if isinstance(literal, str) else literal)

out = {'grade': 'INDEPENDENT_SOURCE_INVERSE_ONLY_NO_EXECUTION', 'base': BASE, 'head': HEAD, 'modules': inverses, 'other_original_files_byte_exact': len(common_other), 'metadata_changed': {rel: hashlib.sha256(after[rel]).hexdigest() for rel in ['AGENTS.md', 'docs/HANDOFF.md']}, 'new_whole_module': new[0], 'new_test_functions': tests, 'test_sha256': hashlib.sha256(after[new[0]]).hexdigest(), 'native': 'ALL2_UNRUN', 'no_product_or_test_imports': True}
p = Q / 'E11_INDEPENDENT_INVERSE.json'
p.write_text(json.dumps(out, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(p), 'sha256': hashlib.sha256(p.read_bytes()).hexdigest(), 'other_original_files_byte_exact': len(common_other)}))
