"""Independent RAM reconstruction and normal published-artifact readback."""
import hashlib
import json
from pathlib import Path
import subprocess

here = Path(__file__).resolve().parent
repo = Path('C:/Users/NSDAA/CRYPTO')
security = here.parent
sha = lambda b: hashlib.sha256(b).hexdigest()
expected = {'recipe.json':'0db94689eb09fb0c9c17913670b3536c3bdc96a94ef56f84c06caeb85fdd9a43',
            'restore.py':'d30c2582589291ef5d10b7b286fc627192ffd67a13a91c1c90053b783fd982c0',
            'local-proof.json':'d5572e7324219f0742543cddad97bca59807fb88ac036a5252ec54019db13713'}
publication = json.loads((repo / '.cache/ai-tools/provider-subscription-audit-20261021/selected-checkpoint-publication-01a16039-second.json').read_text())
state = publication['state_ref']
for name, digest in expected.items():
    raw = (here / name).read_bytes()
    assert sha(raw) == digest
    relative = 'cache/' + (here / name).relative_to(repo / '.cache').as_posix()
    published = subprocess.check_output(['git', 'show', state + ':' + relative], cwd=repo)
    assert raw == published
recipe = json.loads((here / 'recipe.json').read_bytes())
commit = recipe['git_commit']
subprocess.run(['git', 'merge-base', '--is-ancestor', commit, publication['code_ref']], cwd=repo, check=True)
blobs = {}
for name, pin in recipe['origins'].items():
    raw = subprocess.check_output(['git', 'show', commit + ':' + name], cwd=repo)
    assert len(raw) == pin['bytes'] and sha(raw) == pin['sha256']
    blobs[name] = raw
rows = {}
for name, row in recipe['files'].items():
    parts = []
    for operation in row['operations']:
        if 'copy' in operation:
            part = blobs[operation['copy']][operation['byte_start']:operation['byte_end']]
            assert sha(part) == operation['span_sha256']
        else:
            part = operation['literal_utf8'].encode()
            assert b'BEGIN ' not in part and b'-----' not in part
            assert set(operation) == {'literal_utf8', 'kind'}
        parts.append(part)
    rebuilt = b''.join(parts)
    assert len(rebuilt) == row['bytes'] and sha(rebuilt) == row['sha256']
    assert rebuilt == (security / name).read_bytes()
    rows[name] = sha(rebuilt)
out = here / 'root-review-01a16039.json'
assert not out.exists()
out.write_text(json.dumps({'status':'EXACT_RESTORATION_AND_NORMAL_GITHUB_ARTIFACT_READBACK_PASS',
 'safe3_raw_exact':expected, 'state_ref':state, 'code_ref':publication['code_ref'],
 'pinned_tracked_base_commit_ancestor_of_published_main':True,
 'four_fixtures_independently_reconstructed_in_RAM_exact':rows,
 'scope':'Only referenced existing public tracked fixture spans plus benign namespace/doc literals. No blocked data encoding or sync-filter change. Raw4 remain intentionally filtered; normal published recipe/helper/proof permit byte-exact recovery in a new cache folder. No generated output, original candidate or tracked file was written by this audit.'},indent=2)+'\n')
print(json.dumps({'receipt':str(out),'sha256':sha(out.read_bytes()),'normal_safe3_readback':True,'four_RAM_exact':len(rows)}))
