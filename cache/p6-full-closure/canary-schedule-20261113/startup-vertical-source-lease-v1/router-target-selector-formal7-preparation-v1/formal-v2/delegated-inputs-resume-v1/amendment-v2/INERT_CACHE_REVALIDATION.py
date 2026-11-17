"""Public bytes only. Verify refreshable bytecode without trusting cache immutability."""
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
spec = importlib.util.spec_from_file_location('cache_revalidation_public', D / 'PROPOSED_DELEGATED_INPUTS.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
checks = []


def passed(name):
    checks.append({'control': name, 'pass': True})


def pyc(source, body, flags=3, code_body=None):
    return importlib.util.MAGIC_NUMBER + struct.pack('<I', flags) + importlib.util.source_hash(body) + marshal.dumps(compile(body if code_body is None else code_body, str(source), 'exec'))


def saved_state(path):
    frames = [json.loads(row) for row in path.read_bytes().splitlines()]
    return {'manifest': frames[0]['data']['record_manifest'],
            'packages': {x['data']['distribution']: {k:v for k,v in x['data'].items() if k != 'distribution'} for x in frames if x['kind'] == 'STATIC_PACKAGE_COMPLETE'},
            'compiled': {x['data']['path']: {k:v for k,v in x['data'].items() if k != 'path'} for x in frames if x['kind'] == 'EXECUTED_BYTECODE_COMPLETE'},
            'outside': {x['data']['path']: {k:v for k,v in x['data'].items() if k != 'path'} for x in frames if x['kind'] == 'OUTSIDE_EXECUTED_NAMESPACE'},
            'contract_sha256': '0'*64, 'contract': {'journal_sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'journal_frames': len(frames)}}


assert b'"no_intervening_delegate_or_project_execution"' not in raw
assert b'"venv_and_rsrc_unchanged_since_prior_capture"' not in raw
assert b'"rsrc_and_venv_nonbytecode_unchanged_since_prior_capture": True' in raw
passed('contract_requires_static_body_lease_not_global_execution_or_cache_immutability')
scratch = '\\\\?\\' + str(D.resolve()) if os.name == 'nt' else str(D.resolve())
with tempfile.TemporaryDirectory(dir=scratch) as temp:
    root = Path(temp)
    assert root.parent == Path(scratch)
    v = root / 'venv'; site = v / 'Lib/site-packages'; package = site / 'core'
    package.mkdir(parents=True)
    source = package / '__init__.py'; body = b'x = 1\n'; source.write_bytes(body)
    cached = package / '__pycache__' / ('__init__.' + sys.implementation.cache_tag + '.pyc')
    cached.parent.mkdir(); cached.write_bytes(pyc(source, body))
    info = site / 'core-1.dist-info'; info.mkdir()
    pin = base64.urlsafe_b64encode(hashlib.sha256(body).digest()).rstrip(b'=').decode()
    buf = io.StringIO(); csv.writer(buf, lineterminator='\n').writerows([['core/__init__.py', 'sha256='+pin, str(len(body))], ['core/__pycache__/'+cached.name, '', ''], ['core-1.dist-info/RECORD', '', '']])
    (info / 'RECORD').write_text(buf.getvalue(), encoding='utf-8')
    with patch.object(m, 'P', root), patch.object(m, 'V', v), patch.object(m, 'SITE', site), patch.object(m, 'PACKAGES', ('core',)):
        candidates = m.entries(site, v)
        m.distribution_capture(candidates, root/'prior.jsonl')
        resume = saved_state(root/'prior.jsonl')
        safe = m.safe_file
        reads = []
        def only_record_and_cache(path, boundary):
            reads.append(path)
            assert path.name == 'RECORD' or path == cached, 'unchanged-cache resume reread a static package body'
            return safe(path, boundary)
        with patch.object(m, 'safe_file', side_effect=only_record_and_cache), patch.object(m, 'authenticate_pyc', side_effect=AssertionError('compile proof must be reused for exact bytes')):
            _, proof, _ = m.distribution_capture(candidates, root/'same.jsonl', resume)
        assert reads.count(cached) == 1 and proof[cached.relative_to(v).as_posix()]['sha256'] == hashlib.sha256(cached.read_bytes()).hexdigest()
        passed('exact_current_cache_bytes_reuse_prior_compile_proof_after_sha_check')
        passed('unchanged_cache_reuse_does_not_rehash_static_bodies')
        cached.write_bytes(pyc(source, body, flags=1))
        authenticate = m.authenticate_pyc
        with patch.object(m, 'authenticate_pyc', wraps=authenticate) as calls:
            _, proof, _ = m.distribution_capture(candidates, root/'refreshed.jsonl', resume)
            assert calls.call_count == 1 and calls.call_args.args[0] == cached
        assert proof[cached.relative_to(v).as_posix()]['sha256'] == hashlib.sha256(cached.read_bytes()).hexdigest()
        events = [json.loads(row)['kind'] for row in (root/'refreshed.jsonl').read_bytes().splitlines()]
        assert events.count('EXECUTED_BYTECODE_COMPLETE') == 1 and 'EXECUTED_BYTECODE_REUSED' not in events
        passed('changed_valid_cache_reauthenticates_only_that_cache')
        passed('refreshed_cache_is_reported_newly_authenticated_not_reused')
        cached.write_bytes(pyc(source, body, code_body=b'x = 999\n'))
        try:
            m.distribution_capture(candidates, root/'bad.jsonl', resume)
        except RuntimeError as error:
            assert 'compiled body differs' in str(error)
        else:
            raise AssertionError('changed malicious bytecode accepted')
        passed('changed_cache_with_forged_source_header_and_different_code_is_refused')
        frames = [json.loads(row) for row in (root/'bad.jsonl').read_bytes().splitlines()]
        assert frames[-1]['kind'] == 'ERROR' and frames[-1]['data']['path'] == cached.relative_to(v).as_posix()
        passed('changed_cache_failure_preserves_exact_path_and_primary_error')
        assert (root/'prior.jsonl').is_file() and resume['compiled'][cached.relative_to(v).as_posix()]['sha256'] != hashlib.sha256(cached.read_bytes()).hexdigest()
        passed('prior_journal_and_saved_proof_preserved_after_changed_cache_failure')
assert (D / 'PROPOSED_DELEGATED_INPUTS.py').read_bytes() == raw
result = {'status': 'PASS_PUBLIC_INERT_ONLY', 'helper_sha256': hashlib.sha256(raw).hexdigest(), 'checks': checks,
          'count': len(checks), 'actual_capture': False, 'actual_package_or_project_import': False, 'actual_git': False}
(D / 'INERT_CACHE_RESULT.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
print(json.dumps({'count': len(checks), 'helper_sha256': result['helper_sha256']}))
