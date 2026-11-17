"""No actual package body, capture, Git, or project execution: public scratch only."""
from pathlib import Path
from unittest.mock import patch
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

P = Path(__file__).parent
source = (P / 'PROPOSED_DELEGATED_INPUTS.py').read_bytes()
compile(source, str(P / 'PROPOSED_DELEGATED_INPUTS.py'), 'exec')
spec = importlib.util.spec_from_file_location('public_resume_proposal', P / 'PROPOSED_DELEGATED_INPUTS.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
checks = []


def passed(name):
    checks.append({'control': name, 'pass': True})


def reject(name, callback):
    try:
        callback()
    except RuntimeError:
        passed(name)
    else:
        raise AssertionError('did not refuse ' + name)


def cache(path, data, filename=None):
    return importlib.util.MAGIC_NUMBER + struct.pack('<I', 3) + importlib.util.source_hash(data) + marshal.dumps(compile(data, str(filename or path), 'exec', dont_inherit=True))


def record(info, site, sources, caches):
    rows = []
    for path in sources:
        data = path.read_bytes()
        pin = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b'=').decode()
        rows.append([Path(os.path.relpath(path, site)).as_posix(), 'sha256=' + pin, str(len(data))])
    rows += [[Path(os.path.relpath(path, site)).as_posix(), '', ''] for path in caches]
    rows.append([info.name + '/RECORD', '', ''])
    text = io.StringIO()
    csv.writer(text, lineterminator='\n').writerows(rows)
    (info / 'RECORD').write_bytes(text.getvalue().encode('utf-8'))


def state(journal):
    frames = [json.loads(row) for row in journal.read_bytes().splitlines()]
    return {'manifest': frames[0]['data']['record_manifest'],
            'packages': {x['data']['distribution']: {k:v for k,v in x['data'].items() if k != 'distribution'} for x in frames if x['kind'] == 'STATIC_PACKAGE_COMPLETE'},
            'compiled': {x['data']['path']: {k:v for k,v in x['data'].items() if k != 'path'} for x in frames if x['kind'] == 'EXECUTED_BYTECODE_COMPLETE'},
            'outside': {x['data']['path']: {k:v for k,v in x['data'].items() if k != 'path'} for x in frames if x['kind'] == 'OUTSIDE_EXECUTED_NAMESPACE'},
            'contract_sha256': '0' * 64,
            'contract': {'journal_sha256': hashlib.sha256(journal.read_bytes()).hexdigest(), 'journal_frames': len(frames)}}


try:
    scratch = '\\\\?\\' + str(P.resolve()) if os.name == 'nt' else str(P.resolve())
    with tempfile.TemporaryDirectory(dir=scratch) as temp:
        root = Path(temp)
        assert root.is_absolute() and root.parent == Path(scratch)
        v = root / 'venv'
        site = v / 'Lib/site-packages'
        core = site / 'core'
        core.mkdir(parents=True)
        scripts = v / 'Scripts'
        scripts.mkdir()
        core_source = core / '__init__.py'
        body = b"raise RuntimeError('public sentinel never execute')\n"
        core_source.write_bytes(body)
        core_cache = core / '__pycache__' / ('__init__.' + sys.implementation.cache_tag + '.pyc')
        core_cache.parent.mkdir()
        core_cache.write_bytes(cache(core_source, body))
        utility = scripts / 'utility.py'
        utility.write_bytes(body)
        utility_cache = scripts / '__pycache__' / ('utility.' + sys.implementation.cache_tag + '.pyc')
        utility_cache.parent.mkdir()
        compiler_name = site / '../../Scripts/utility.py'
        utility_cache.write_bytes(cache(utility, body, compiler_name))
        typed = site / 'typed.py'
        typed.write_bytes(b'value = 1\n')
        shared = site / '__pycache__'
        shared.mkdir()
        typed_cache = shared / ('typed.' + sys.implementation.cache_tag + '.pyc')
        typed_cache.write_bytes(b'outside sentinel must not read')
        core_info, typed_info = site / 'core-1.dist-info', site / 'typed-1.dist-info'
        core_info.mkdir(); typed_info.mkdir()
        record(core_info, site, [core_source, utility], [core_cache, utility_cache])
        record(typed_info, site, [typed], [typed_cache])
        with patch.object(m, 'P', root), patch.object(m, 'V', v), patch.object(m, 'SITE', site), patch.object(m, 'PACKAGES', ('core',)):
            proof = m.authenticate_pyc(utility_cache, v, {utility: hashlib.sha256(body).hexdigest()})
            assert proof['source_sha256'] == hashlib.sha256(body).hexdigest()
            passed('legitimate_dotdot_compiler_filename_exact_compiled_body')
            reject('different_source_filename_refused', lambda: m.require_source_filename(str(site / '../../Scripts/other.py'), utility, v))
            reject('lexical_escape_before_same_filename_refused', lambda: m.require_source_filename(str(v / '../venv/Scripts/utility.py'), utility, v))
            reject('protected_component_even_cancelled_refused', lambda: m.require_source_filename(str(site / 'bootstrap.toml/../x.py'), site / 'x.py', v))
            reject('relative_compiler_filename_refused', lambda: m.require_source_filename('utility.py', utility, v))
            selected = {'core-1.dist-info'}
            owners = {utility: selected}
            assert m.classify_bytecode(utility_cache, owners, selected, {core}, {'core'})[0] == 'OUTSIDE_EXECUTED_NAMESPACE'
            passed('recorded_scripts_utility_outside_fixed_import_roots')
            reject('unknown_non_site_root_refused', lambda: m.classify_bytecode(v / 'unknown/__pycache__/utility.cpython-314.pyc', owners, selected, {core}, {'core'}))
            reject('scripts_inserted_as_execution_namespace_refused', lambda: m.classify_bytecode(utility_cache, owners, selected, {scripts}, {'core'}))
            actual_classify = m.classify_bytecode
            def old_classify(path, owners, selected, dirs, names):
                if path == utility_cache:
                    return 'EXECUTED_NAMESPACE', utility, set(owners[utility])
                return actual_classify(path, owners, selected, dirs, names)
            candidates = m.entries(site, v)
            with patch.object(m, 'classify_bytecode', side_effect=old_classify):
                m.distribution_capture(candidates, root / 'prior.jsonl')
            resume = state(root / 'prior.jsonl')
            assert len(resume['packages']) == 2 and len(resume['compiled']) == 2
            safe = m.safe_file
            reads = []
            def only_records(path, boundary):
                reads.append(path)
                assert path.name == 'RECORD', 'replayed already authenticated package or pyc body'
                return safe(path, boundary)
            with patch.object(m, 'safe_file', side_effect=only_records):
                packages, compiled, namespace = m.distribution_capture(candidates, root / 'resume.jsonl', resume)
            assert len(packages) == 2 and len(compiled) == 1 and len(namespace['outside_executed_namespace']) == 2
            assert set(reads) == {core_info / 'RECORD', typed_info / 'RECORD'}
            passed('resume_reuses_all_static_and_prior_execution_facts_without_body_replay')
            passed('prior_scripts_execution_fact_reclassified_without_executing_or_reading_body')
            events = [json.loads(x)['kind'] for x in (root / 'resume.jsonl').read_bytes().splitlines()]
            assert events.count('STATIC_PACKAGE_REUSED') == 2 and events.count('EXECUTED_BYTECODE_REUSED') == 1
            passed('new_progress_explicitly_identifies_reused_facts')
            old_record = (typed_info / 'RECORD').read_bytes()
            (typed_info / 'RECORD').write_bytes(old_record + b'\n')
            reject('changed_record_context_refused_before_resume', lambda: m.distribution_capture(candidates, resume=resume))
            (typed_info / 'RECORD').write_bytes(old_record)
            fact = resume['packages']['typed-1.dist-info']['files'][typed.relative_to(v).as_posix()]
            original_pin = fact['sha256']; fact['sha256'] = '0' * 64
            reject('saved_static_pin_must_match_record_declaration', lambda: m.distribution_capture(candidates, resume=resume))
            fact['sha256'] = original_pin
            rogue = core / 'rogue.py'; rogue.write_bytes(b'value = 1\n')
            reject('new_unrecorded_namespace_input_refused', lambda: m.distribution_capture(candidates, resume=resume))
            rogue.unlink()
            saved_core = resume['compiled'].pop(core_cache.relative_to(v).as_posix())
            with patch.object(m, 'safe_file', wraps=safe) as seen:
                m.distribution_capture(candidates, resume=resume)
                assert core_cache in [call.args[0] for call in seen.call_args_list]
            passed('only_missing_execution_fact_is_authenticated')
            resume['compiled'][core_cache.relative_to(v).as_posix()] = saved_core
            stamps = m.input_metadata_stamp
            count = 0
            def drift(paths):
                global count
                count += 1
                result = stamps(paths)
                if count == 2: result['drift'] = (0, 0, 0, 0)
                return result
            with patch.object(m, 'input_metadata_stamp', side_effect=drift):
                reject('current_before_after_metadata_drift_refused', lambda: m.distribution_capture(candidates, resume=resume))
            # A modified authenticated source must still fail exact body comparison.
            changed_cache = cache(utility, b'value = 55\n', compiler_name)
            utility_cache.write_bytes(changed_cache)
            reject('normalized_name_does_not_bypass_source_hash_or_code_authentication', lambda: m.authenticate_pyc(utility_cache, v, {utility: hashlib.sha256(body).hexdigest()}))
    assert (P / 'PROPOSED_DELEGATED_INPUTS.py').read_bytes() == source
    result = {'status': 'PASS_PUBLIC_INERT_CONTROLS_ONLY', 'source_sha256': hashlib.sha256(source).hexdigest(),
              'checks': checks, 'count': len(checks), 'actual_capture': False, 'actual_package_body_hashes': 0,
              'actual_git': False, 'actual_package_or_project_execution': False}
    (P / 'INERT_RESUME_RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'status': result['status'], 'count': result['count'], 'sha256': result['source_sha256']}))
except BaseException as error:
    (P / 'INERT_RESUME_FAILURE.json').write_text(json.dumps({'completed': checks, 'type': type(error).__name__, 'error': str(error)}, indent=2) + '\n', encoding='utf-8')
    raise
