"""Record the existing Git working-tree newline boundary without changing the ledger."""
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=ROOT)


local = (ROOT / 'scripts/linux_ledger.json').read_bytes()
refs = ('HEAD', 'origin/main', '75d065e4', '72cd7338')
blobs = {ref: git('show', ref + ':scripts/linux_ledger.json') for ref in refs}
assert all(raw == blobs['HEAD'] for raw in blobs.values())
assert local != blobs['HEAD'] and local.replace(b'\r\n', b'\n') == blobs['HEAD']
assert json.loads(local) == json.loads(blobs['HEAD'])
assert sha(local) == '0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
assert git('diff', '--', 'scripts/linux_ledger.json') == b''
assert git('hash-object', '--path=scripts/linux_ledger.json', 'scripts/linux_ledger.json').strip() == git('rev-parse', 'HEAD:scripts/linux_ledger.json').strip()
data = {
    'schema': 'same-r11-existing-ledger-publication-newline-boundary-v1',
    'status': 'EXISTING_CRLF_WORKTREE_VS_LF_GIT_ONLY_NO_LEDGER_EDIT',
    'local': {'bytes': len(local), 'sha256': sha(local), 'crlfCount': local.count(b'\r\n')},
    'gitBlob': {'bytes': len(blobs['HEAD']), 'sha256': sha(blobs['HEAD']), 'crlfCount': blobs['HEAD'].count(b'\r\n')},
    'allFourRefsExactSameLedgerBlob': {ref: git('rev-parse', ref + ':scripts/linux_ledger.json').decode().strip() for ref in refs},
    'onlyCRLFtoLFBytesDiffer': True,
    'parsedJSONExact': True,
    'gitCleanFilterMatchesBlob': True,
    'ledgerWorkingTreeDiffEmpty': True,
    'originalGateLocalLedgerDigestUnchanged': True,
    'noMutation': True,
    'boundary': 'The ledger is excluded from the raw byte-exact publication subset. This separate canonical-content proof is not an assertion that the CRLF local bytes equal the LF Git blob. Original failed selected receipt v1 is retained.',
}
with (HERE / 'ledger-publication-newline-root-v1.json').open('x', encoding='utf-8', newline='\n') as stream:
    json.dump(data, stream, indent=2)
    stream.write('\n')
print(json.dumps(data))
