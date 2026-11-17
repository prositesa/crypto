"""Bounded source AST check; no product/test imports or historical blobs."""
from pathlib import Path
import ast
import hashlib
import json
import re
import subprocess

HEAD = 'c5028d2cc45e417cda3f160e72505b688f371681'
TREE = '0ba4f7ef7c76b58504d30d04e0dcc36dfddb6159'
OID7 = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
TSHA = '42f09de2ed39fcfc74b8e9bc51a6e4c424839bcb1abd65dec5f89db8a07d2ae9'
HSHA = 'd01b18e0ecee4e6acccbe1c4fc9aa1d50455c3a6d84be1bb0b880a33160acc58'
NAMED = ('tests/unit/scaffold/test_linux_gate_router.py', 'tests/unit/deploy/test_wrappers_static.py')


def check(repository, evidence):
    sha = lambda raw: hashlib.sha256(raw).hexdigest()
    def git(*args):
        return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=repository)
    assert git('rev-parse', HEAD + '^{tree}').decode().strip() == TREE
    metadata = git('ls-tree', '-r', '-z', HEAD)
    rows = {}
    folded = set()
    for record in metadata.rstrip(b'\0').split(b'\0'):
        raw, name_raw = record.split(b'\t', 1)
        mode, kind, oid = raw.decode('ascii').split()
        name = name_raw.decode('utf-8')
        assert kind == 'blob' and mode in ('100644', '100755')
        assert re.fullmatch('[0-9a-f]{40}', oid) and oid != OID7
        assert all(part not in ('', '.', '..') for part in name.split('/'))
        assert not any(c in name for c in ('\\', ':', '\n', '\r'))
        assert name.rsplit('/', 1)[-1].casefold() != 'bootstrap.toml'
        assert name not in rows and name.casefold() not in folded
        rows[name] = {'mode': mode, 'git_blob': oid}
        folded.add(name.casefold())
    assert len(rows) == 2546
    tool = evidence / 'tools/pregate.py'
    helper = evidence / 'tools/self_oracle_guard.py'
    tool_bytes, helper_bytes = tool.read_bytes(), helper.read_bytes()
    assert sha(tool_bytes) == TSHA and sha(helper_bytes) == HSHA
    namespace = {'__name__': 'native201_source_oracle_only', '__file__': str(helper)}
    exec(compile(helper_bytes, str(helper), 'exec'), namespace)
    reads = {}
    def source(name):
        assert name in rows and rows[name]['git_blob'] != OID7
        raw = git('cat-file', 'blob', rows[name]['git_blob'])
        if name == 'tests/unit/scaffold/test_linux_gate_router.py':
            raw = (evidence / 'proposal/tests/unit/scaffold/test_linux_gate_router.py').read_bytes()
            assert sha(raw) == 'a1c0aae8ab49f1a1b102ba4dab6dac0d9754a1e2ec8a8dba0dbc0a0a0f25eae4'
        if name != 'tests/unit/scaffold/test_linux_gate_router.py':
            assert hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest() == rows[name]['git_blob']
        reads[name] = {**rows[name], 'sha256': sha(raw), 'bytes': len(raw)}
        return raw.decode('utf-8')
    def read_module(module):
        assert re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*', module)
        rel = module.replace('.', '/')
        for candidate in (rel + '.py', rel + '/__init__.py', 'src/' + rel + '.py', 'src/' + rel + '/__init__.py'):
            if candidate in rows:
                return source(candidate)
        return None
    base = git('merge-base', 'origin/main', HEAD).decode().strip()
    findings, controls = [], []
    for name in NAMED:
        # --diff only emits textual hunks for these public .py source paths.
        # Their base metadata is screened before Git may load those exact blobs.
        old = git('ls-tree', '-z', base, '--', name)
        if old:
            info, _ = old.rstrip(b'\0').split(b'\t', 1)
            assert info.decode('ascii').split()[2] != OID7
        diff = git('diff', '-U0', base, HEAD, '--', name).decode('utf-8')
        added = set()
        for hunk in diff.splitlines():
            if hunk.startswith('@@'):
                first, _, count = hunk.split('+', 1)[1].split(' ', 1)[0].partition(',')
                added.update(range(int(first), int(first) + (int(count) if count else 1)))
        text = source(name)
        tree = ast.parse(text)
        for call in ast.walk(tree):
            if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == 'parametrize' and call.args:
                arg = call.args[0]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    assert 'request' not in {part.strip() for part in arg.value.split(',')}
                elif isinstance(arg, (ast.List, ast.Tuple)):
                    assert not any(isinstance(x, ast.Constant) and x.value == 'request' for x in arg.elts)
        issues = namespace['findings'](text, name, added, read_module)
        findings.extend(issues)
        controls.append({'path': name, 'added_lines': sorted(added), 'findings': issues})
    assert tool.read_bytes() == tool_bytes and helper.read_bytes() == helper_bytes
    assert git('ls-tree', '-r', '-z', HEAD) == metadata
    assert git('merge-base', 'origin/main', HEAD).decode().strip() == base
    return {'status': 'SOURCE_ORACLE_RED_HOLD' if findings else 'SOURCE_ORACLE_PASS_BOUNDED_NOT_PREGATE', 'head': HEAD, 'tree': TREE, 'overlay': 'CACHE_TEST1_ONLY_NO_PHYSICAL_SOURCE_ACCEPTANCE', 'count': 2546, 'base': base, 'tool_sha256': TSHA, 'helper_sha256': HSHA, 'current_metadata_sha256': sha(metadata), 'named_controls': controls, 'literal_module_source_reads': reads, 'findings': findings, 'product_test_imports': 0, 'historical_5b_executed': False, 'qualification': 'Only new helper findings on the two named current test sources and actual added lines. No project pre-gate or runtime acceptance.'}
