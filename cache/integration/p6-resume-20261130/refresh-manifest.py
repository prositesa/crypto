import hashlib
import re
import subprocess
import sys
import tomllib
from pathlib import Path

root = Path(sys.argv[1]).resolve()


def git(*args):
    return subprocess.check_output(['git', '-C', str(root), *args], text=True, encoding='utf-8').splitlines()


changed = set(sys.argv[2:])
if not changed:
    changed = set(git('diff', '--name-only'))
    changed.update(git('ls-files', '--others', '--exclude-standard'))
manifest = root / 'src/trader_safebox/data/MANIFEST.toml'
raw = manifest.read_text(encoding='utf-8')
known = {row['path'] for row in tomllib.loads(raw)['file']}
updated = []
for name in sorted(changed):
    safe = name.startswith(('src/trader_safebox/', 'tests/safebox/', 'tests/invariants/'))
    if not (safe or name == 'deps/locks/safebox.lock') or name.endswith('/MANIFEST.toml'):
        continue
    if re.search(r'(?:^|/)bootstrap[^/]*[.]toml$', name):
        raise RuntimeError('protected name refused')
    path = root / name
    if not path.is_file():
        raise RuntimeError('deleted row needs explicit disposition: ' + name)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if name in known:
        pattern = r'(?m)(^path = "' + re.escape(name) + r'"\nkind = "[^"]+"\nsha256 = ")[0-9a-f]{64}(")'
        raw, count = re.subn(pattern, lambda match: match.group(1) + digest + match.group(2), raw)
        if count != 1:
            raise RuntimeError('manifest row shape refused: ' + name)
    else:
        raw += '\n\n[[file]]\npath = "' + name + '"\nkind = "FILE"\nsha256 = "' + digest + '"\n'
    updated.append(name)
manifest.write_text(raw, encoding='utf-8')
print('manifest rows updated:', len(updated))
