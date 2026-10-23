import hashlib
import json
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO').resolve()
source=(root/'pytest-of-NSDAA').resolve(strict=True)
target=root/'.cache/continuation-20261024/r12-check/windows-probe-temp'
assert source==root/'pytest-of-NSDAA' and source.is_relative_to(root)
assert target.resolve().is_relative_to(root/'.cache/continuation-20261024/r12-check')
assert not target.exists()
def inventory(folder):
    result={}
    for path in folder.rglob('*'):
        assert not path.is_symlink(), path
        if path.is_file():
            result[path.relative_to(folder).as_posix()]=hashlib.sha256(path.read_bytes()).hexdigest()
        else:
            assert path.is_dir(), path
    return result
before=inventory(source)
assert len(before)==4 and all(name.endswith('/intent.json') for name in before)
source.rename(target)
assert inventory(target)==before and not source.exists()
receipt={'source':str(source),'target':str(target),'files':before,'verified':True,'deleted':False}
(target.parent/'windows-probe-temp-preservation.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
print('Preserved4 synthetic probe files inside project cache, all byte-exact; no deletions.')
