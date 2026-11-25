"""Metadata-only preparation of a normal funding/log reader, separate from owner admission."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

WF = Path(__file__).parent
VEN = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/okx-funding-batch-20261125')
original = WF / 'venues_runtime_observation.py'
caller = WF / 'capture_venues_runtime.py'
raw = original.read_bytes()
caller_raw = caller.read_bytes()
assert hashlib.sha256(raw).hexdigest() == 'a21f033a68b3c644741412ce7b025f93b7845e09a466dbc71fb340a203028e39'
assert hashlib.sha256(caller_raw).hexdigest() == '398e2a16b84e0bac893aa4cf1399f7baa6bc1e0a9bafe981757bf00527c6f3ff'
old_source = raw.decode('utf-8')
prefix = old_source.split('if not isinstance(BINDINGS, dict):\n', 1)[0]
entry = '''if not isinstance(BINDINGS, dict):
    raise RuntimeError('Host must bind the actual original fullvenues-before packet and SSH0receipt')
started = dt.datetime.now(dt.UTC).isoformat()
before = BINDINGS['venues_before']
try:
    funding = funding_data(before['funding'])
except (OSError, ValueError, KeyError, TypeError) as exc:
    funding = {'status': 'UNVERIFIED_BOUNDED_METADATA_ERROR', **error(exc)}
packet = {'format': 1, 'kind': 'VENUES_FUNDING_BOUNDED_READONLY',
          'observed_started_utc': started, 'observed_ms': time.time_ns() // 1000000,
          'uid': os.getuid(), 'loadavg': Path('/proc/loadavg').read_text().strip(),
          'funding': funding, 'venues_log': known_log(before['venues_log']),
          'input_bindings': BINDINGS['evidence'],
          'read_finished_utc': dt.datetime.now(dt.UTC).isoformat(),
          'known_worker_slots_observed': 0,
          'not_observed': ['source_payloads', 'venues_owners', 'venues_enabled',
                           'tape_worker', 'public_workers', 'XV_workers'],
          'admission_kind_eligible': False,
          'scope': 'NORMAL bounded funding/logdata only. Full original funding result including checkpoints, monthlykeys, samples and metadata retained. No owner/source/enabled observation; not an admissionpacket, test or qualification. No provider calls, writes, processcensus or signals. Samples are not all-history100%.'}
print(json.dumps(packet))
'''
new_source = prefix + entry
new_tree, old_tree = ast.parse(new_source), ast.parse(old_source)
old_functions = {node.name: node for node in old_tree.body if isinstance(node, ast.FunctionDef)}
new_functions = {node.name: node for node in new_tree.body if isinstance(node, ast.FunctionDef)}
held = {}
for name, node in old_functions.items():
    before = ast.get_source_segment(old_source, node).encode('utf-8')
    after = ast.get_source_segment(new_source, new_functions[name]).encode('utf-8')
    assert before == after and ast.dump(node) == ast.dump(new_functions[name])
    held[name] = hashlib.sha256(before).hexdigest()
assert len(held) == 12
active_calls = [call.func.id for node in new_tree.body if not isinstance(node, (ast.FunctionDef, ast.ClassDef))
                for call in ast.walk(node) if isinstance(call, ast.Call) and isinstance(call.func, ast.Name)]
assert active_calls.count('funding_data') == active_calls.count('known_log') == 1
assert not any(name in active_calls for name in ('process', 'venues_owner', 'snapshot', 'small', 'jsonlines'))
observer = WF / 'venues_funding_observation.py'
with observer.open('xb') as stream:
    stream.write(new_source.encode('utf-8'))

# Retain the original host load/SSH-success helpers and capture/error/write tail.
old_caller_source = caller_raw.decode('utf-8')
old_caller_tree = ast.parse(old_caller_source)
helpers = '\n\n\n'.join(ast.get_source_segment(old_caller_source, node) for node in old_caller_tree.body
                          if isinstance(node, ast.FunctionDef) and node.name in ('digest', 'load', 'bound_packet'))
tail = old_caller_source[old_caller_source.index("        command = ['C:/Windows/System32/OpenSSH/ssh.exe'"):]
assert tail.count("'VENUES_BOUNDED_READONLY_RUNTIME'") == 1
tail = tail.replace("'VENUES_BOUNDED_READONLY_RUNTIME'", "'VENUES_FUNDING_BOUNDED_READONLY'")
head = '''"""Prepare or capture normal bounded funding/log data; cannot serve owner admission."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

CANON = Path('C:/Users/NSDAA/CRYPTO')
AREA = CANON / '.cache/integration/okx-funding-batch-20261125/funding-observations'
TEMPLATE = Path(__file__).with_name('venues_funding_observation.py')
EXPECTED_ORIGINAL_FULL_BEFORE = '514ec8a50024caa8e18da64824e6d9ea4222e0997f34ad4c88da85e63f6e76a6'


'''
main = '''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('label')
    parser.add_argument('--venues-before', type=Path, required=True)
    parser.add_argument('--venues-before-ssh-status', type=Path, required=True)
    parser.add_argument('--capture', action='store_true', help='Only after review and qualified officialsuccess; default prepares metadata withoutSSH.')
    args = parser.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,79}', args.label):
        parser.error('label must be1–80ASCII letters/digits/hyphens')
    AREA.mkdir(parents=True, exist_ok=True)
    status_path = AREA / (args.label + '-ssh-status.json')
    script_path = AREA / (args.label + '-observer.py')
    output_path = AREA / (args.label + '.json')
    stdout_path = AREA / (args.label + '.stdout.txt')
    stderr_path = AREA / (args.label + '.stderr.txt')
    for path in (status_path, script_path, output_path, stdout_path, stderr_path):
        if path.exists():
            raise FileExistsError('preserve existing observation; choose a newlabel: ' + str(path))
    record = {'capture_attempted': False, 'capture_executed': False, 'code': None,
              'remote_mutation_or_product_test': False, 'provider_requests': False,
              'label': args.label, 'admission_kind_eligible': False,
              'observed_owner_slots': 0}
    try:
        before, before_binding, before_status_binding = bound_packet(
            args.venues_before, args.venues_before_ssh_status)
        if before_binding['sha256'] != EXPECTED_ORIGINAL_FULL_BEFORE:
            raise ValueError('this comparison is bound to actual original fullr16 before packet514ec8a5')
        if before.get('kind') != 'VENUES_BOUNDED_READONLY_RUNTIME':
            raise ValueError('before must be originalfullpacket, not owner-onlyNOTOBSERVED')
        funding, log = before.get('funding'), before.get('venues_log')
        required = ('checkpoint', 'summary', 'candle_manifest', 'funding_manifest',
                    'funding_ledger', 'monthly_manifest_keys', 'samples')
        if not isinstance(funding, dict) or not all(name in funding for name in required) or not isinstance(log, dict):
            raise ValueError('originalfull funding/log baseline missing; no syntheticemptybaseline')
        evidence = {'venues_before': before_binding, 'venues_before_ssh_status': before_status_binding}
        bindings = {'venues_before': {'funding': funding, 'venues_log': log}, 'evidence': evidence}
        template = TEMPLATE.read_bytes()
        source = template.decode('utf-8')
        needle = 'BINDINGS = None'
        if source.count(needle) != 1:
            raise ValueError('observer has no singledata-binding insertionpoint')
        source = source.replace(needle, 'BINDINGS = ' + repr(bindings), 1).encode('utf-8')
        ast.parse(source)
        with script_path.open('xb') as stream:
            stream.write(source)
        record.update({'observer_sha256': digest(source), 'template_sha256': digest(template),
                       'input_bindings': evidence, 'observed_owner_slots': 0})
        if not args.capture:
            record['status'] = 'PREPARED_ONLY_NO_SSH'
            with status_path.open('x', encoding='utf-8') as stream:
                json.dump(record, stream, indent=2)
                stream.write('\\n')
            print(json.dumps(record))
            return 0
'''
new_caller_source = head + helpers + main + tail
capture_path = WF / 'capture_venues_funding.py'
with capture_path.open('xb') as stream:
    stream.write(new_caller_source.encode('utf-8'))
compile(new_source, str(observer), 'exec')
compile(new_caller_source, str(capture_path), 'exec')
proof = {'status': 'PREPARED_ONLY_NORMAL_FUNDING_LOG_READER_NO_SSH',
         'kind': 'VENUES_FUNDING_BOUNDED_READONLY', 'admission_kind_eligible': False,
         'observed_owner_slots': 0, 'not_observed': ['source3', 'owners2', 'knownprocess13', 'enabled'],
         'original_template_sha256': hashlib.sha256(raw).hexdigest(),
         'original_caller_sha256': hashlib.sha256(caller_raw).hexdigest(),
         'all12_original_functions_byte_AST_held': held,
         'full_original_funding_data_result_retained': True,
         'funding_and_log_calls_only_once': True,
         'actual_required_full_before_sha256': '514ec8a50024caa8e18da64824e6d9ea4222e0997f34ad4c88da85e63f6e76a6',
         'files': {path.name: {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                               'bytes': path.stat().st_size} for path in (observer, capture_path)},
         'normal_capture_tail_diff': '\n'.join(difflib.unified_diff(
             old_caller_source[old_caller_source.index("        command = ['C:/Windows/System32/OpenSSH/ssh.exe'"):].splitlines(),
             tail.splitlines(), fromfile='original398capturetail', tofile='normalfundingcapturetail', n=0)),
         'bounds_seconds': {'connect': 20, 'remote': 35, 'host': 60},
         'transport': 'Originalnormalpython-I-stdin protocol; no -cdriver, traces, compression or newframing.',
         'output_contract': 'Only actualSSH0 plus exactnewkind writes normalpacket/output_sha256. Rawstdout/stderr/nonzero/124/invalidJSON remain failures. ValiddataJSON is not owner/source/admission or qualificationproof.',
         'local_preparation_only': True, 'remote_execution_performed': False,
         'usage_after_review_and_official_success_only': 'C:/Python314/python.exe -I ' + str(capture_path) +
             ' after-repair --venues-before ' + str(VEN / 'runtime-observations/official-deploy-r16.json') +
             ' --venues-before-ssh-status ' + str(VEN / 'runtime-observations/official-deploy-r16-ssh-status.json') + ' --capture'}
out = WF / 'funding-observer-preparation.json'
with out.open('x', encoding='utf-8', newline='\n') as stream:
    json.dump(proof, stream, indent=2)
    stream.write('\n')
with (VEN / 'funding-observer-preparation.json').open('x', encoding='utf-8', newline='\n') as stream:
    json.dump(proof, stream, indent=2)
    stream.write('\n')
print(json.dumps({'proof': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'files': proof['files'], 'SSH': False}))
