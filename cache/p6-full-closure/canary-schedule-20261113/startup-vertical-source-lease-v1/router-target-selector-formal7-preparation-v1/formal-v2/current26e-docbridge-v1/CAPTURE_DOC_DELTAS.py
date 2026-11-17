from pathlib import Path
import hashlib
import json
import subprocess

P = Path(__file__).parent
R = Path('C:/Users/NSDAA/CRYPTO')
metadata = json.loads((P / 'METADATA.json').read_text(encoding='utf-8'))
assert hashlib.sha256((P / 'METADATA.json').read_bytes()).hexdigest() == '2345cc1e1069af6d271195f228066a848d4d3188ff4a887983120cbb26bac765'
assert metadata['comparisons']['current26e_vs_basec187']['changed_paths'] == ['docs/HANDOFF.md', 'docs/spec/readme-answers.md']
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', '-C', str(R), *args])
def save(name, data):
    path = P / name
    assert not path.exists()
    path.write_bytes(data)
    return {'path': str(path), 'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)}
refs = git('rev-parse', 'HEAD', 'refs/remotes/origin/main')
assert refs.decode().splitlines()[1] == metadata['commits']['current26e']
out = {'status': 'CAPTURED_FIXED_PUBLIC_DOC_DELTAS_REQUIRES_READER_REVIEW', 'metadata': {'path': str(P / 'METADATA.json'), 'sha256': hashlib.sha256((P / 'METADATA.json').read_bytes()).hexdigest()}, 'documents': {}, 'diffs': {}}
for row in metadata['comparisons']['current26e_vs_basec187']['changes']:
    name = row['path']
    assert name in ('docs/HANDOFF.md', 'docs/spec/readme-answers.md')
    assert row['left'][0] == row['right'][0] == '100644'
    out['documents'][name] = {}
    for kind, oid in (('current26e', row['left'][1]), ('basec187', row['right'][1])):
        assert oid != '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
        body = git('cat-file', 'blob', oid)
        assert hashlib.sha1(b'blob ' + str(len(body)).encode() + b'\0' + body).hexdigest() == oid
        body.decode('utf-8')
        out['documents'][name][kind] = save(kind + '-' + Path(name).name, body)
    diff = git('diff', '--no-ext-diff', '--no-textconv', '--no-color', '--unified=3', metadata['commits']['basec187'], metadata['commits']['current26e'], '--', name)
    out['diffs'][name] = save(Path(name).name + '.delta.patch', diff)
assert git('rev-parse', 'HEAD', 'refs/remotes/origin/main') == refs
out['refs_before_after_equal'] = True
out['no_project_or_tool_mutation'] = True
result = save('DOC_DELTAS.json', (json.dumps(out, indent=2)+'\n').encode('utf-8'))
print(json.dumps(result))
