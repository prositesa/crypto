import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
area = Path(__file__).resolve().parent
packet = area.parent / 'p7-b6-startup-diagnostic-proposal-20261125'
sha = lambda data: hashlib.sha256(data).hexdigest()
git = lambda *args: subprocess.check_output(['git', *args], cwd=root)
raw = (packet / 'MANIFEST.json').read_bytes()
assert sha(raw) == 'ddc54e216df8cdd5d19d81f500d73ffff64faa1ff0e1c99fba2f0b7d05b612c8'
manifest = json.loads(raw)
archive = packet / 'SOURCE3_WORKER_FAILURE_DELIVERY.zip'
assert sha(archive.read_bytes()) == 'db60141f084c0a22f59c51d68cfbfa260ea0f5f81c0cac9bed0f47b5581c21fb'
with zipfile.ZipFile(archive) as z:
    assert len(z.namelist()) == len(set(z.namelist())) == 55 and z.testzip() is None
    assert z.read('MANIFEST.json') == raw
    for row in manifest['artifacts']:
        data = (packet / row['path']).read_bytes()
        assert sha(data) == row['sha256'] and len(data) == row['bytes'] and z.read(row['path']) == data
    for row in manifest['source_payload']:
        path = row['path'].removeprefix('source/')
        assert z.read(row['path']) == git('show', f"5db8185d1d8c6878578c60db7db053f3e17c8235:{path}")
assert set(git('diff', '--name-only', 'f61aef160395fed4664d93942af875241104dca2', '5db8185d1d8c6878578c60db7db053f3e17c8235').decode().splitlines()) <= {'docs/HANDOFF.md', 'docs/spec/lessons.md', 'docs/spec/mistakes-ledger.md'}
review_raw = (packet / 'independent-source-review.json').read_bytes()
assert sha(review_raw) == '6485d4432b76645c1bfb3169bbbd5eeaec224a39a40334068eebf51d07fbcc84'
assert json.loads(review_raw)['findings'] == []
causal = root / '.cache/integration/run-logs/DIAG-P7-B6-WORKER-FAILURE-F61AEF1-B-20261125.zip'
assert sha(causal.read_bytes()) == 'ae4e3c90cc0bf4246693c2d264c15f1794a40d5243b4e28d969214bb2f6b4a06'
with zipfile.ZipFile(causal) as z:
    assert len(z.namelist()) == len(set(z.namelist())) == 8 and z.testzip() is None
    summaries = [name for name in z.namelist() if name.endswith('/summary.json')]
    assert len(summaries) == 1
    summary = json.loads(z.read(summaries[0]))
    assert summary['head'] == 'f61aef160395fed4664d93942af875241104dca2'
    assert summary['verdict'] == 'GREEN'
    report = summary['steps']['pytest-B']['report']
    assert report['outcomes'] == {'passed': 2} and report['deselected'] == 0 and report['skips'] == {}
observation = area.parent / 'p7-test2-ttl-held-custody-20261125/observation'
record = json.loads((observation / 'observation-record.json').read_bytes())
assert record['exit'] == 0 and record['source_held'] is True
assert not record['native_test_or_qualification_or_cleanup']
obs_archive = root / '.cache/integration/run-logs/READ-P7-TEST2-TTL-28065DCD-20261125.zip'
assert sha(obs_archive.read_bytes()) == 'b9c6d2a0cac2e814b1927aa71400324053a68ba02d3dbfc1d1c286e7f42d64e7'
with zipfile.ZipFile(obs_archive) as z:
    assert len(z.namelist()) == len(set(z.namelist())) and z.testzip() is None
    facts_names = [name for name in z.namelist() if name.endswith('/public-facts.json')]
    assert len(facts_names) == 1
    assert z.read(facts_names[0]) == (observation / 'public-facts.json').read_bytes()
    count = len(z.namelist())
facts = json.loads((observation / 'public-facts.json').read_bytes())
assert facts['original_pid_at_read']['state'] == 'ABSENT_AT_READ'
assert facts['actor_group_session_processes_at_read'] == []
assert facts['unobserved_processes_at_read'] == []
assert all(row['state'] == 'ABSENT' for row in facts['fixed_prefix_metadata_only'].values())
assert facts['flock_state'] == 'FLOCK_STATE_UNOBSERVED'
out = area / 'SOURCE3_AND_OBSERVATION_PARENT.json'
assert not out.exists()
result = {'source3_manifest_sha256': sha(raw), 'source3_ZIP55_CRC_bytes_Git_verified': True,
          'causal_ZIP8_actual2PASS_verified': True, 'same_source3_review_sha256': sha(review_raw),
          'observation_archive_sha256': sha(obs_archive.read_bytes()), 'observation_unique_CRC_members': count,
          'actual_observation_sourceheld_exit0': True, 'facts_at_read_not_disposition': True,
          'Root_unclassified_processes_and_flock_need_fresh_guard': True,
          'source_or_target_cleanup_or_retry': False, 'phase_accepted': False}
out.write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'path': str(out), 'sha256': sha(out.read_bytes()), 'source3_members': 55, 'observation_members': count}))
