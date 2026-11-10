from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
K = B / 'kit'
HEAD = 'bcfdeb5b693ce5e25fe0ed7d8bd30f6b1b6510b3'
PREFIX = 'KIT_EACH_REMOVE_bcf'


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def dump(name: str, value: object) -> str:
    target = B / name
    assert not target.exists(), ('preserve existing evidence', target)
    raw = (json.dumps(value, indent=2, ensure_ascii=True) + '\n').encode('ascii')
    target.write_bytes(raw)
    return sha(raw)


def checked(command: list[str]) -> bytes:
    done = subprocess.run(command, cwd=R, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if done.returncode:
        raise RuntimeError((command, done.returncode, done.stderr.decode('utf-8', errors='replace')))
    return done.stdout


assert not (B / (PREFIX + '.zip')).exists()
for name in ('render_kit.py', 'kit_controls.py'):
    ast.parse((K / name).read_text(encoding='utf-8'), filename=name)
render = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(K / 'render_kit.py')], cwd=R,
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
(B / (PREFIX + '.render.stdout.txt')).write_bytes(render.stdout)
(B / (PREFIX + '.render.stderr.txt')).write_bytes(render.stderr)
assert render.returncode == 0, ('render failed', render.returncode)

source_packet = json.loads((B / 'UID_RETIRE_NAMES_FIXED_FROZEN.json').read_text(encoding='utf-8'))
assert source_packet['head'] == HEAD
source_files = []
for relative, item in source_packet['files'].items():
    raw = Path(item['path']).read_bytes()
    git_raw = checked(['git', 'show', HEAD + ':' + relative])
    assert raw == git_raw and sha(raw) == item['sha256'], relative
    source_files.append({'path': relative, 'blob': item['blob'], 'sha256': sha(raw), 'git_exact': True})
assert len(source_files) == 5

spec = importlib.util.spec_from_file_location('each_remove_frozen_controls', K / 'kit_controls.py')
assert spec is not None and spec.loader is not None
controls = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = controls
spec.loader.exec_module(controls)
kit = controls.Kit()
before = {p.name: p.read_bytes() for p in K.iterdir() if p.is_file()}
for name, digest in kit.kit['files'].items():
    assert sha(before[name]) == digest, name
assert kit.kit['inputs']['source_head'] == HEAD
assert kit.kit['stage1_sha256'] == sha(before['KIT-STAGE1.json'])
assert kit.kit['transported_rsc'] == controls.native_kit_names(kit.kit['inputs']['native_tables'])
stage1 = json.loads(before['KIT-STAGE1.json'])
assert stage1['stage'] == 'STAGE1' and stage1['transported_rsc'] == ['01-setup.rsc']
assert list(stage1['files']) == ['01-setup.rsc']
for name in ('KIT.json', 'KIT-STAGE1.json'):
    body = json.loads(before[name])
    assert before[name] == (json.dumps(body, sort_keys=True, separators=(',', ':'), ensure_ascii=True) + '\n').encode('ascii')

rows = controls.control_rows_between_removes(kit, kit.text['09-rollback.rsc'])
assert len(rows) == 15 and all(row[2] for row in rows), rows
static_rows = controls.static_rows(kit, kit.text, kit.kit['files'], [x['name'] for x in kit.kit['verify']])
static_rows += controls.native_hash_rows(controls.native_kit_names, kit.kit['inputs']['native_tables'])
assert len(static_rows) == 65 and all(row[2] for row in static_rows), static_rows

old_zip = B / 'KIT_U1_ID_FIELDS_bcf.zip'
assert sha(old_zip.read_bytes()) == '1ffd290b54ef1bc79add910d386feabdb84dce7f045bbc503ad77db39a5c5f16'
with zipfile.ZipFile(old_zip) as saved:
    old = {name.removeprefix('kit/'): saved.read(name) for name in saved.namelist() if name.startswith('kit/')}
    assert len(old) == 26, sorted(old)
old_rows = controls.control_rows_between_removes(kit, old['09-rollback.rsc'].decode('utf-8'))
assert old_rows[0][2], old_rows[0]
old_red = [row for row in old_rows if not row[2]]
assert any('changes only tag' in row[1] for row in old_red), old_red

assert before['01-setup.rsc'] == old['01-setup.rsc']
assert before['10-files.rsc'] == old['10-files.rsc']
changed = [name for name in before if name in old and before[name] != old[name]]
assert set(changed) == {'render_kit.py', 'kit_controls.py', '09-rollback.rsc', 'KIT-SI9-ROUTE-B.md', 'KIT.json', 'KIT-STAGE1.json'}, changed
assert b'partial01 failure' in before['KIT-SI9-ROUTE-B.md']
assert b'not universally runnable rollback' in before['KIT-SI9-ROUTE-B.md']
assert b'immediately before EACH role effect' in before['KIT-SI9-ROUTE-B.md']

body = json.loads((B / 'driver-data-6377513f9/DATA-RETIRE-ACCEPTANCE-NOT-OPERATOR.json').read_text(encoding='utf-8'))
body['stage1_kit_json'] = before['KIT-STAGE1.json'].decode('ascii')
body['kit_json'] = before['KIT.json'].decode('ascii')
modeled_bytes = len(json.dumps(body, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii'))
assert modeled_bytes <= 65536, ('modeled document already exceeds unchanged cap', modeled_bytes)

proof = {
    'format': 'E11_KIT_EACH_REMOVE_FROZEN_CHANGED_SCOPE_PROOF_V1',
    'scope': 'HOST closed finite DATA interpreter/static only; no RouterOS/native/operator act',
    'source_head': HEAD,
    'current_KIT_sha256': sha(before['KIT.json']),
    'current_09_sha256': sha(before['09-rollback.rsc']),
    'rows': rows, 'focused_causal_controls': len(rows), 'failed': 0,
    'static_hash_rows': static_rows, 'static_hash_controls': len(static_rows),
    'old_1ffd_subject': {'archive_sha256': sha(old_zip.read_bytes()),
                        '09_sha256': sha(old['09-rollback.rsc']),
                        'healthy_original_still_passes': old_rows[0][2], 'actual_RED': old_red},
    'actual_effect_truth': 'one legitimate original ws removal retained; changed wsx and later debt retained; exact restoration removes remaining53',
    'prior_247_253_controls_replayed': False,
    'prior_247_validity': 'retained historical evidence; current tiny per-remove body has15 dedicated causal controls and current65 static/hash rows',
    'source5_exact_git_blobs': source_files,
    'oracle': source_packet['native_oracle'],
    'partial01': 'HOLD/debt before genuine original U1 capture; preserve actual original evidence, no adoption; later Root bounded disposition required',
}
proof_sha = dump(PREFIX + '_FOCUSED_PROOF.json', proof)

manifest_rows = []
for name in sorted(before):
    raw = before[name]
    manifest_rows.append({'path': name, 'bytes': len(raw), 'sha256': sha(raw),
                          'byte_exact_1ffd': name in old and raw == old[name]})
manifest = {'format': 'E11_KIT_EACH_REMOVE_CURRENT_MANIFEST_V1',
            'source_head': HEAD, 'source_tree': source_packet['tree'],
            'status': 'IMMUTABLE_SAME_OPEN1_REMEDY_REVIEW_NOT_OPERATOR_ACK', 'files': manifest_rows}
manifest_sha = dump(PREFIX + '_MANIFEST.json', manifest)
archive = B / (PREFIX + '.zip')
with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as saved:
    for row in manifest_rows:
        saved.writestr(row['path'], before[row['path']])
with zipfile.ZipFile(archive) as saved:
    assert set(saved.namelist()) == set(before)
    for row in manifest_rows:
        assert saved.read(row['path']) == before[row['path']]
assert {p.name: p.read_bytes() for p in K.iterdir() if p.is_file()} == before

packet = {
    'format': 'E11_KIT_EACH_REMOVE_SAME_OPEN1_FIXED_REVIEW_PACKET_V1',
    'time_utc': datetime.now(timezone.utc).isoformat(),
    'status': 'FROZEN_CHANGED_SCOPE_HOST_DATA_GREEN_SAME_OPEN1_REVIEW_PENDING_NOT_OPERATOR_READY',
    'source_head': HEAD, 'source_tree': source_packet['tree'],
    'source5_git_blobs_exact': source_files,
    'native_oracle': source_packet['native_oracle'],
    'native_tables_sha256': sha((B / 'UID_FROZEN_bcfdeb5b6/NATIVE_TABLES.json').read_bytes()),
    'probe_sha256': '0d9974cdb6d02127161a631f887f86fab353895fea27ad21787538372fbf462a',
    'driver_sha256': sha((B / 'si9b_judge.py').read_bytes()),
    'archive': {'path': str(archive), 'sha256': sha(archive.read_bytes()), 'KIT_files': len(before)},
    'manifest': {'path': str(B / (PREFIX + '_MANIFEST.json')), 'sha256': manifest_sha},
    'proof': {'path': str(B / (PREFIX + '_FOCUSED_PROOF.json')), 'sha256': proof_sha,
              'focused15_failed': 0, 'static65_failed': 0, 'prior247_253_replayed': False},
    'current_KIT_sha256': sha(before['KIT.json']),
    'current_stage1_sha256': sha(before['KIT-STAGE1.json']),
    'historical_1ffd_archive_sha256': sha(old_zip.read_bytes()),
    'historical_85307_review_packet_sha256': sha((B / 'KIT_U1_ID_FIELDS_bcf_REVIEW_PACKET.json').read_bytes()),
    'review_OPEN1': {'path': 'UID_KIT_EACH_REMOVE_FIELD_DRIFT_OPEN.json',
                     'sha256': sha((B / 'UID_KIT_EACH_REMOVE_FIELD_DRIFT_OPEN.json').read_bytes())},
    'actual_changed_files_vs_1ffd': changed,
    '01_10_byte_exact_1ffd': True,
    'remedy': '09 repeats original current+held CID/root/layer/interface/image/config checks immediately before EACH container remove; first valid effect remains truthful and later changed original/debt remains held',
    'partial01': proof['partial01'],
    'size': {'stage1_bytes': len(before['KIT-STAGE1.json']), 'final_bytes': len(before['KIT.json']),
             'MODELED_NOT_VALID_ACK_retire_bytes': modeled_bytes, 'unchanged_limit': 65536,
             'actual_closed_capture_size': 'UNMEASURED; must measure after actual U1/O6, oversize HOLD'},
    'holds': ['SAME UID/Root final rendered integrated review',
              'actual U0 CLI/getters/log configuration/capacity/counter measurements;4096 design floor only',
              'actual U1 original IDs/fields/file-ID/native protection joins',
              'actual Q3 original IDs/modes/parent0750 currentness; drift HOLD and Root governed restore only',
              'whole-container exit UNMEASURED; CHILD_WAIT_RESULT names owned original child only',
              'partial01 missing original capture remains cleanup debt',
              'current Source gates, actual Root initial/final operator ACK and exclusive .3 reservation',
              'actual closed ACK size after actual captures'],
    'next': 'UID readonly SAME OPEN1 review from immutable archive; Root owns source gates/native/operator/final rendered ACK. No Source/API/operator change here.',
}
packet_sha = dump(PREFIX + '_REVIEW_PACKET.json', packet)
print(json.dumps({'packet': str(B / (PREFIX + '_REVIEW_PACKET.json')), 'sha256': packet_sha,
                  'archive_sha256': packet['archive']['sha256'], 'manifest_sha256': manifest_sha,
                  'focused15': 'GREEN', 'static65': 'GREEN', 'size': packet['size'],
                  'changed_files': changed}, sort_keys=True))
