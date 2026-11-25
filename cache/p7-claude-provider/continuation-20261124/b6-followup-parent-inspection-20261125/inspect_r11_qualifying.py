import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

root = Path('C:/Users/NSDAA/CRYPTO')
label = 'QUAL-P7-ACCOUNT-READER-23D09-B-20261125'
head = '23d09bfdf777745afaf7e385b1282441641af979'
base = '18f92bba19c5e41ef5e85a999b8754b4837258db'
packet = root / '.cache/p7-claude-provider/continuation-20261124/b6-followup-parent-inspection-20261125'
out = packet / 'R11_QUAL_B12_GREEN_PARENT_INSPECTION.json'
assert not out.exists()
sha = lambda data: hashlib.sha256(data).hexdigest()
archive = root / f'.cache/integration/run-logs/{label}.zip'
assert sha(archive.read_bytes()) == '83ca2b74bb929fc95f8a7be198bc26e334e2a49674be4317784be21ce38a147f'
with zipfile.ZipFile(archive) as z:
    names = z.namelist()
    assert len(names) == len(set(names)) == 12 and z.testzip() is None
    source = json.loads(z.read('workflow/source.json'))
    receipt_bytes = z.read('linux-gate/receipt.json')
    receipt = json.loads(receipt_bytes)
    summary = json.loads(z.read('linux-gate/run-0001/summary.json'))
    assert receipt_bytes == z.read(f'receipts/{label}.json')
    assert receipt_bytes == (root / f'.cache/integration/receipts/{label}.json').read_bytes()
    for name in names:
        if name.startswith('receipts/'):
            assert z.read(name) == (root / '.cache/integration' / name).read_bytes()
    for obj in (source, receipt):
        assert obj['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
        for moment in ('before', 'after'):
            assert obj[moment]['head'] == head and obj[moment]['detached']
            assert obj[moment]['status_porcelain'] == []
        assert obj['before']['tracked_index_sha256'] == obj['after']['tracked_index_sha256']
    assert source['head'] == head and source['base'] == base
    assert source['status'] == 'GREEN' and source['pregate_exit'] == source['gate_exit'] == 0
    assert source['leg'] == 'B' and source['target'] == source['scope_platform'] == 'x86'
    assert source['required'] == receipt['scope']['required'] and len(source['required']) == 12
    assert receipt['scope']['x86_only_mutation_policy'] == []
    assert receipt['state'] == 'TERMINAL' and receipt['exit'] == 0
    assert summary['head'] == head and summary['label'] == label
    assert summary['verdict'] == 'GREEN' and summary['findings'] == []
    report = summary['steps']['pytest-B']['report']
    assert report == {'exit_status': 0, 'outcomes': {'passed': 263}, 'deselected': 0, 'failures': [], 'skips': {}, 'skip_ids': {}}
    assert b'263 passed in 151.53s' in z.read('linux-gate/run-0001/pytest-B.log')
    pg = z.read('workflow/pregate.stdout.txt').decode()
    a_lines = [line for line in pg.splitlines() if line.startswith('PREGATE-LEG-A ')]
    assert len(a_lines) == 1 and json.loads(a_lines[0].split(' ', 1)[1]) == []
    frozen = Path(source['frozen'])
    assert not frozen.exists()
    listed = subprocess.check_output(['git','worktree','list','--porcelain'],cwd=root,text=True)
    assert frozen.as_posix().lower() not in listed.replace('\\','/').lower()
    blob = subprocess.check_output(['git','show',f'{head}:tests/unit/brain/test_admin_accounts.py'],cwd=root)
    assert sha(blob) == '8c7a65f7b805a5898f0de61213848d92e09610183252270cbafa6f4e15ca8c4f'
    result = {
        'format':'p7.r11.qualifying-parent-inspection.v1',
        'label':label,'head':head,'base':base,'status':'GREEN_CURRENT_AFFECTED_B12',
        'actual_scope':source['required'],'A':'NOT_REQUIRED_LITERAL_EMPTY',
        'outcomes':report['outcomes'],'skips':{},'deselected':0,
        'archive_sha256':sha(archive.read_bytes()),'CRC_unique_byte_verified_members':len(names),
        'source_and_index_clean_unchanged':True,'owned_frozen_worktree_absent':True,
        'pytest_seconds':151.53,'gate_step_seconds':summary['steps']['pytest-B']['seconds'],
        'machine':summary['machine'],'python':summary['python'],'max_rss_kib':summary['max_rss_kib'],
        'original_B19_RED_preserved':'4306e398e8c723b897d163bbba3a4809a1abc69717db0caa546975aa5303c1c9',
        'current_reader_file_sha256':sha(blob),
        'source_delta_proof_sha256':sha((packet/'R11_LEAF_DELTA_23d09bfdf7.json').read_bytes()),
        'limits':'Current affected x86 B only. No new whole B19, native, vendor, PAPER, prior-phase, release/deploy or phase-acceptance credit.'
    }
out.write_bytes((json.dumps(result,indent=2,ensure_ascii=False)+'\n').encode())
print(json.dumps({'path':str(out),'sha256':sha(out.read_bytes()),'status':result['status'],'passed':263}))
