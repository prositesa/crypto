"""Retain one immutable source so all four independent qualifications use the same head."""
from pathlib import Path
import importlib.util
import json
import subprocess

canon = Path('C:/Users/NSDAA/CRYPTO')
repo = Path(__file__).resolve().parents[2] / '.cache/market-data-recorder-20261124'
head = 'e0ce52a4b9d2f83c0e3f04f853b7b63eeacb02b1'
base = 'c84cf24ac8766e7c8b123b5e10aac08493abeff8'
source = canon / '.cache/integration/qualification-sources/public-release-e0ce52a4'
plan = canon / '.cache/integration/public-market-20261124/final-qualification-source.json'


def git(where: Path, *args: str) -> str:
    return subprocess.run(['git', '-C', str(where), *args], check=True, capture_output=True,
                          text=True, encoding='utf-8', timeout=90).stdout.strip()


assert git(repo, 'rev-parse', 'HEAD') == head and not git(repo, 'status', '--porcelain')
assert not source.exists() and not plan.exists()
git(repo, 'merge-base', '--is-ancestor', base, head)
source.parent.mkdir(parents=True, exist_ok=True)
git(canon, 'worktree', 'add', '--detach', str(source), head)
git(canon, 'worktree', 'lock', '--reason', 'Root immutable public release input; four shared qualifications pending', str(source))
spec = importlib.util.spec_from_file_location('receipt', canon / '_wf/claude-85437152/run_with_receipt.py')
assert spec and spec.loader
receipt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(receipt)
identity = receipt.ident(source)
assert identity['head'] == head and identity['detached'] and not identity['status_porcelain']
data = {'status': 'PINNED_SOURCE_NOT_QUALIFIED', 'head': head, 'base': base,
        'source': str(source), 'identity': identity,
        'purpose': 'Each qualifier creates its own frozen run; owner HANDOFF results may advance docs on the branch without changing this source.',
        'labels': {'x86_B': 'QUAL-PUBLIC-RELEASE-X86-B', 'x86_A': 'QUAL-PUBLIC-RELEASE-X86-A',
                   'native_B': 'QUAL-PUBLIC-RELEASE-NATIVE-B', 'native_A': 'QUAL-PUBLIC-RELEASE-NATIVE-A'},
        'native_target': 'test3'}
plan.write_text(json.dumps(data, indent=2), encoding='utf-8')
print(json.dumps(data), flush=True)
