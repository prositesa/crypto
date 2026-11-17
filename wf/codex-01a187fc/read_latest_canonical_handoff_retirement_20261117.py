from pathlib import Path
import hashlib
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
HEAD = '26e25763635393fbf231bfbbd94b194acb3bc5be'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env)
entries = {}
for item in git('ls-tree', '-r', '-z', HEAD).split(b'\0'):
    if not item:
        continue
    meta, name = item.split(b'\t', 1)
    mode, kind, oid = meta.decode('ascii').split()
    assert kind == 'blob' and mode in ('100644', '100755')
    entries[name.decode('utf-8')] = oid
protected = 'deploy/router/bootstrap.toml'
oid = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
aliases = [name for name, value in entries.items() if value == oid]
assert not aliases or aliases == [protected]
print('CANONICAL_METADATA_ONLY', len(entries), 'PROTECTED_NAME_PRESENT', protected in entries, 'PROTECTED_OID_ALIASES', len(aliases))
assert 'docs/HANDOFF.md' in entries and entries['docs/HANDOFF.md'] != oid
raw = git('show', HEAD + ':docs/HANDOFF.md')
lines = raw.decode('utf-8').splitlines()
print('CANONICAL_DOC_SHA256', hashlib.sha256(raw).hexdigest())
for i, line in enumerate(lines):
    if i < 85 and any(word in line for word in ('2%', '98%', '10080', '86%', 'usage', 'limits', 'LIMIT', 'Claude', 'CLAUDE')):
        print(i + 1, line[:15000])
