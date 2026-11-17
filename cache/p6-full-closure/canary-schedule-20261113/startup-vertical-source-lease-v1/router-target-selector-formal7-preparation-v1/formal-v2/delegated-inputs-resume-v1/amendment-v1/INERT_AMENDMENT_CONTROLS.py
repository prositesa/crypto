from pathlib import Path
from unittest.mock import patch
import ast
import base64
import csv
import hashlib
import importlib.util
import io
import json
import marshal
import os
import struct
import sys
import tempfile

D = Path(__file__).parent
raw = (D / 'PROPOSED_DELEGATED_INPUTS.py').read_bytes()
spec = importlib.util.spec_from_file_location('amendment_public_test', D / 'PROPOSED_DELEGATED_INPUTS.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
checks = []


def passed(name):
    checks.append({'control': name, 'pass': True})


node = next(node for node in ast.parse(raw).body if isinstance(node, ast.If) and isinstance(node.test, ast.Compare))
main = compile(ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[])), '<inert main>', 'exec')
calls = []
scope = {**m.__dict__, '__name__': '__main__',
         'capture': lambda *args, **kwargs: calls.append(('capture', args, kwargs)),
         'load_resume': lambda *args: calls.append(('load', args)) or {'resume': 'sentinel'}}
args = ['--execute', '--worktree', 'C:/public/work', '--output', 'C:/public/out.json']
with patch.object(sys, 'argv', ['helper.py', *args]):
    exec(main, scope)
assert len(calls) == 1 and calls[0][2] == {'resume': None}
passed('no_resume_options_explicitly_run_full_capture')
calls.clear()
with patch.object(sys, 'argv', ['helper.py', *args, '--resume-contract', 'C:/public/contract.json', '--resume-contract-sha256', '0' * 64]):
    exec(main, scope)
assert len(calls) == 2 and calls[0][0] == 'load' and calls[1][2] == {'resume': {'resume': 'sentinel'}}
passed('paired_resume_options_call_only_reviewed_resume')
for extra, name in [(['--resume-contract', 'C:/public/contract.json'], 'resume_path_without_sha_refused'),
                    (['--resume-contract-sha256', '0' * 64], 'resume_sha_without_path_refused')]:
    calls.clear()
    with patch.object(sys, 'argv', ['helper.py', *args, *extra]):
        try:
            exec(main, scope)
        except SystemExit:
            pass
        else:
            raise AssertionError('partial pair accepted')
    assert not calls
    passed(name)

scratch = '\\\\?\\' + str(D.resolve()) if os.name == 'nt' else str(D.resolve())
with tempfile.TemporaryDirectory(dir=scratch) as temp:
    root = Path(temp)
    assert root.parent == Path(scratch)
    v = root / 'venv'; site = v / 'Lib/site-packages'; package = site / 'core'
    package.mkdir(parents=True)
    source = package / '__init__.py'; source.write_bytes(b'x = 1\n')
    pyc = package / '__pycache__' / ('__init__.' + sys.implementation.cache_tag + '.pyc')
    pyc.parent.mkdir()
    pyc.write_bytes(importlib.util.MAGIC_NUMBER + struct.pack('<I', 3) + importlib.util.source_hash(source.read_bytes()) + marshal.dumps(compile(source.read_bytes(), str(source), 'exec')))
    info = site / 'core-1.dist-info'; info.mkdir()
    pin = base64.urlsafe_b64encode(hashlib.sha256(source.read_bytes()).digest()).rstrip(b'=').decode()
    buf = io.StringIO(); csv.writer(buf, lineterminator='\n').writerows([['core/__init__.py', 'sha256=' + pin, str(source.stat().st_size)], ['core-1.dist-info/RECORD', '', '']])
    (info / 'RECORD').write_text(buf.getvalue(), encoding='utf-8')
    with patch.object(m, 'P', root), patch.object(m, 'V', v), patch.object(m, 'SITE', site), patch.object(m, 'PACKAGES', ('core',)):
        original = m.input_metadata_stamp
        seen = []
        def record_paths(paths):
            seen.append(set(paths))
            return original(paths)
        with patch.object(m, 'input_metadata_stamp', side_effect=record_paths):
            m.distribution_capture(m.entries(site, v))
        assert pyc not in seen[0] and pyc in seen[1] and pyc not in seen[2] and pyc in seen[3]
        passed('unrecorded_selected_pyc_in_both_metadata_fences')
        count = 0
        def drift(paths):
            global count
            count += 1
            result = original(paths)
            if count == 4:
                result[str(pyc)] = (0, 0, 0, 0)
            return result
        with patch.object(m, 'input_metadata_stamp', side_effect=drift):
            try:
                m.distribution_capture(m.entries(site, v))
            except RuntimeError as error:
                assert 'selected cached bytecode metadata drift' in str(error)
            else:
                raise AssertionError('selected cache drift accepted')
        passed('unrecorded_selected_pyc_metadata_drift_refused')
assert (D / 'PROPOSED_DELEGATED_INPUTS.py').read_bytes() == raw
result = {'status': 'PASS_PUBLIC_INERT_ONLY', 'helper_sha256': hashlib.sha256(raw).hexdigest(), 'count': len(checks), 'checks': checks, 'actual_capture': False, 'actual_git': False, 'actual_package_imports': False}
(D / 'INERT_AMENDMENT_RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'count': len(checks), 'helper_sha256': result['helper_sha256']}))
