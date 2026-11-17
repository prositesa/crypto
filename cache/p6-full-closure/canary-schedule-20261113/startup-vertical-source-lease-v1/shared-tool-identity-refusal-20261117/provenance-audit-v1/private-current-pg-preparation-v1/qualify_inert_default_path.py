"""Inert qualification of exact private tool bytes; never imports test/product subjects."""
from pathlib import Path
import contextlib
import hashlib
import io
import json
import subprocess
import sys

P = Path(__file__).parent
TOOL = P / 'tools/pregate.py'
HELPER = P / 'tools/self_oracle_guard.py'
assert hashlib.sha256(TOOL.read_bytes()).hexdigest() == '42f09de2ed39fcfc74b8e9bc51a6e4c424839bcb1abd65dec5f89db8a07d2ae9'
assert hashlib.sha256(HELPER.read_bytes()).hexdigest() == 'd01b18e0ecee4e6acccbe1c4fc9aa1d50455c3a6d84be1bb0b880a33160acc58'
BASE = '1' * 40
TEST = 'tests/unit/inert/test_oracle.py'
MODULES = {
    'scripts/deploy/example.py': "IMPORT_EXECUTION_SENTINEL = 1 / 0\nLIMIT = 3\ndef _bundle_limit():\n    return LIMIT\ndef verify(value):\n    return value\n",
    'src/trader_domain/codes.py': "IMPORT_EXECUTION_SENTINEL = 1 / 0\nfrom enum import Enum\nclass Reason(Enum):\n    ERROR = 'error'\n",
}
prefix = 'from scripts.deploy import example as subject\n'
cases = [
    ('unbound_subject_row', prefix + 'rows = [subject.LIMIT]\n', None, 1, 'unpinned subject constant'),
    ('independent_literal_pin', prefix + 'assert subject.LIMIT == 3\nrows = [subject.LIMIT]\n', None, 0, None),
    ('self_derived_private_size', prefix + 'fixture = bytes(subject._bundle_limit())\n', None, 1, 'fixture size derives from subject helper'),
    ('actual_operation_input', prefix + 'def test_input():\n    bound = subject.LIMIT\n    actual = subject.verify(bound)\n', None, 0, None),
    ('unreachable_pin', prefix + 'def test_pin():\n    return\n    assert subject.LIMIT == 3\nrows = [subject.LIMIT]\n', None, 1, 'unpinned subject constant'),
    ('old_unpinned_line_not_added', prefix + 'rows = [subject.LIMIT]\nnew_literal = 1\n', [3], 0, None),
    ('enum_identity_callback', 'from trader_domain.codes import Reason\nassert actual is Reason.ERROR\n', None, 0, None),
    ('serialized_enum_requires_pin', 'from trader_domain.codes import Reason\nrows = [Reason.ERROR.value]\n', None, 1, 'unpinned subject constant'),
    ('original_literal_pass_guard', 'def test_row():\n    assert True\n', None, 1, 'assert of a constant true'),
]
rows = []
original_run, original_argv = subprocess.run, sys.argv
for name, source, added, expected, expected_text in cases:
    wt = Path('\\\\?\\' + str(P / 'inert-data-v2' / name))
    wt.mkdir(parents=True, exist_ok=False)
    values = dict(MODULES, **{TEST: source})
    for path, content in values.items():
        dest = wt / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding='utf-8')
    calls = []
    def inert_git(given_wt, *args, binary=False):
        assert given_wt == str(wt)
        calls.append(('git', list(args)))
        if args == ('status', '--porcelain'):
            value = ''
        elif args == ('merge-base', 'origin/main', 'HEAD'):
            value = BASE + '\n'
        elif args == ('diff', '--name-only', '--diff-filter=AMR', BASE, 'HEAD'):
            value = TEST + '\n'
        elif args == ('ls-files',):
            value = '\n'.join(sorted(values)) + '\n'
        elif args == ('rev-parse', '--short=9', 'HEAD'):
            value = '222222222\n'
        elif args == ('log', '--raw', '--no-abbrev', '--format=', BASE + '..HEAD'):
            value = ''
        elif args == ('diff', '-U0', BASE, 'HEAD', '--', TEST):
            wanted = added if added is not None else list(range(1, len(source.splitlines()) + 1))
            value = '\n'.join('@@ -0,0 +' + str(n) + ',1 @@' for n in wanted) + '\n'
        else:
            raise AssertionError(('unexpected git API', args))
        return value.encode('utf-8') if binary else value
    def inert_run(argv, **kwargs):
        calls.append(('subprocess', list(argv)))
        if argv == ['git', '-C', str(wt), 'rev-parse', BASE + ':' + TEST]:
            return subprocess.CompletedProcess(argv, 1, '', '')
        venv = Path('C:/Users/NSDAA/CRYPTO/.venv/Scripts')
        allowed = [
            [str(venv / 'ruff.exe'), 'check', TEST],
            [str(venv / 'ruff.exe'), 'format', '--check', TEST],
            [str(venv / 'python.exe'), '-m', 'mypy', '--strict', TEST],
        ]
        assert argv in allowed, ('unexpected subprocess API', argv)
        return subprocess.CompletedProcess(argv, 0, '', '')
    ns = {'__name__': 'private_inert_default_path', '__file__': str(TOOL)}
    exec(compile(TOOL.read_bytes(), str(TOOL), 'exec'), ns)
    ns['git'] = inert_git
    sys.argv = [str(TOOL), str(wt)]  # default route: no --check-controls, no bypass switches
    subprocess.run = inert_run
    output = io.StringIO()
    try:
        with contextlib.redirect_stdout(output):
            try:
                ns['main']()
                code = 0
            except SystemExit as exc:
                code = int(exc.code)
    finally:
        subprocess.run = original_run
        sys.argv = original_argv
    text = output.getvalue()
    assert code == expected, (name, code, expected, text)
    if expected_text:
        assert expected_text in text, (name, expected_text, text)
    assert '--check-controls' not in sys.argv
    assert len([c for c in calls if c[0] == 'subprocess' and str(c[1][0]).endswith('ruff.exe')]) == 2
    assert any(c[0] == 'subprocess' and c[1][1:4] == ['-m', 'mypy', '--strict'] for c in calls)
    rows.append({'name': name, 'expected_exit': expected, 'actual_exit': code, 'source': source, 'added_lines': added, 'stdout': text, 'io_calls': calls})
result = {
    'status': 'PASS_INERT_DEFAULT_PATH_9_CONTROLS_NOT_PROJECT_PG_OR_STATIC_SUCCESS',
    'tool_sha256': hashlib.sha256(TOOL.read_bytes()).hexdigest(),
    'helper_sha256': hashlib.sha256(HELPER.read_bytes()).hexdigest(),
    'controls': rows,
    'execution_boundary': 'Only exact reviewed tool code executes. All target source is inert text under this preparation folder with import-time division sentinel; never imported/executed. Git/static subprocess I/O is explicitly intercepted and exact-argv bounded. No real Git repository, git mutation, static tool, project imports or tests are used.',
    'actual_static_mypy': 'UNRUN: inert success stubs only allow the default branch to reach added-line safety; they grant no Ruff/Mypy qualification.'
}
(P / 'INERT_DEFAULT_PATH_RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(result['status'])
