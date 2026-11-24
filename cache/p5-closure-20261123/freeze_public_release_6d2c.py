"""Create the next immutable input only after complete integrated review closes."""
from pathlib import Path
import hashlib
import importlib.util
import json
import zipfile

root = Path(__file__).resolve().parents[2]
canon = Path('C:/Users/NSDAA/CRYPTO')
repo = root / '.cache/market-data-recorder-20261124'
head = '6d2cc2f86d69ca88bdee832cd83d2179f5131562'
base = 'e2acdd4a9d9459f09990b6cb58e00fa6bb648538'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result

guard = module('checked_git', Path(__file__).with_name('checked_git_evidence.py'))
receipt = module('receipt', canon / '_wf/claude-85437152/run_with_receipt.py')
git = lambda *a: guard.git(repo, *a)
assert git('rev-parse', 'HEAD') == head and not git('status', '--porcelain')
git('merge-base', '--is-ancestor', base, head)
review_relative = '.cache/p5-closure-20261123/review/public-market-final-review-6d2c.json'
review_path = root / review_relative
review_bytes = review_path.read_bytes()
review = json.loads(review_bytes)
assert review['head'] == head and review['status'] == 'CLOSED0_SOURCE_REVIEW_ONLY' and review['findings'] == []
copy = canon / review_relative
if copy.exists():
    assert copy.read_bytes() == review_bytes
else:
    copy.parent.mkdir(parents=True, exist_ok=True)
    copy.write_bytes(review_bytes)
source = canon / '.cache/integration/qualification-sources/public-release-6d2cc2f8'
plan_path = canon / '.cache/integration/public-market-20261124/final-qualification-source-v2.json'
archive = source.with_suffix('.zip')
assert not source.exists() and not plan_path.exists() and not archive.exists()
source.parent.mkdir(parents=True, exist_ok=True)
guard.git(canon, 'worktree', 'add', '--detach', str(source), head)
guard.git(canon, 'worktree', 'lock', '--reason', 'Root immutable public6d2c release input; four qualifications pending', str(source))
identity = receipt.ident(source)
assert identity['head'] == head and identity['detached'] and not identity['status_porcelain']
guard.runner(['git', '-C', str(repo), 'archive', '--format=zip', '--output=' + str(archive), head])
tracked = guard.runner(['git', '-C', str(source), 'ls-files', '-z']).stdout.decode().split('\0')
tracked = [name for name in tracked if name]
with zipfile.ZipFile(archive) as saved:
    assert saved.testzip() is None
    for name in tracked:
        assert saved.read(name) == (source / name).read_bytes(), name
data = {'status': 'PINNED_REVIEW_CLOSED_NOT_QUALIFIED', 'head': head, 'base': base,
        'source': str(source), 'identity': identity,
        'labels': {'x86_B': 'QUAL-PUBLIC-6D2C-X86-B', 'x86_A': 'QUAL-PUBLIC-6D2C-X86-A',
                   'native_B': 'QUAL-PUBLIC-6D2C-NATIVE-B', 'native_A': 'QUAL-PUBLIC-6D2C-NATIVE-A'},
        'native_target': 'test3',
        'review': {'path': str(copy), 'sha256': hashlib.sha256(review_bytes).hexdigest()},
        'input_archive': {'path': str(archive), 'sha256': hashlib.sha256(archive.read_bytes()).hexdigest(), 'readback_files': len(tracked)},
        'reuse': 'Prior e0ce actual positives preserved. These four changed-helper qualifications use separate frozen runs of this one input.'}
plan_path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
print(json.dumps(data))
