"""Keep completed checks, retire their superseded input, and leave the real review debt open."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess

root = Path(__file__).resolve().parents[2]
repo = root / '.cache/market-data-recorder-20261124'
canon = Path('C:/Users/NSDAA/CRYPTO')
plan_path = canon / '.cache/integration/public-market-20261124/final-qualification-source.json'
original_plan = plan_path.read_bytes()
plan = json.loads(original_plan)
head = plan['head']
assert head == 'e0ce52a4b9d2f83c0e3f04f853b7b63eeacb02b1'


def git(where: Path, *args: str) -> str:
    return subprocess.run(['git', '-C', str(where), *args], check=True, capture_output=True,
        text=True, encoding='utf-8', timeout=90).stdout.strip()


spec = importlib.util.spec_from_file_location('qualify', canon / '_wf/claude-85437152/qualify.py')
assert spec and spec.loader
qualify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qualify)
results = {}
for leg in ('A', 'B'):
    label = plan['labels']['x86_' + leg]
    result = json.loads((canon / '.cache/integration/qualifications' / label / 'result.json').read_bytes())
    assert result['head'] == head and result['status'] == 'GREEN' and result['gate_exit'] == 0
    assert result['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and result['worktree_removed'] is True
    results[leg] = {'label': label, 'archive_sha256': result['archive_sha256']}
review_name = '.cache/p5-closure-20261123/review/public-market-final-review-e0ce.json'
review = json.loads((root / review_name).read_bytes())
assert review['head'] == head and review['status'].startswith('OPEN') and len(review['findings']) == 1
target = canon / review_name
assert not target.exists()
target.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(root / review_name, target)
assert target.read_bytes() == (root / review_name).read_bytes()
source = Path(plan['source'])
identity = qualify.receipt.ident(source)
assert qualify.receipt.unchanged(plan['identity'], identity)
gitdir = Path(git(source, 'rev-parse', '--absolute-git-dir'))
assert (gitdir / 'locked').read_text(encoding='utf-8').strip() == 'Root immutable public release input; four shared qualifications pending'
assert not any((canon / '.cache/integration/qualifications' / plan['labels']['native_' + leg]).exists() for leg in ('A', 'B'))
assert hashlib.sha256(Path(plan['input_archive']['path']).read_bytes()).hexdigest() == plan['input_archive']['sha256']
git(canon, 'worktree', 'unlock', str(source))
qualify.cleanup(source, source.parent, repo, plan['identity'])
plan.update(status='SUPERSEDED_BY_OPEN_REVIEW_FIX', x86_results=results,
    review={'path': str(target), 'status': review['status']}, source_worktree_removed=True,
    native_status='NOT_LAUNCHED_KNOWN_REVIEW_DEBT',
    reuse='Actual e0ce x86 positives remain at their exact input; no release or whole-phase credit.')
assert plan_path.read_bytes() == original_plan
plan_path.write_text(json.dumps(plan, indent=2), encoding='utf-8')
assert git(repo, 'rev-parse', 'HEAD') == head and not git(repo, 'status', '--porcelain')
path = repo / 'docs/HANDOFF.md'
before = path.read_bytes()
lines = before.decode().splitlines(keepends=True)
seen = set()
for i, line in enumerate(lines):
    if line.startswith('- **PUBLIC-DATA-FINAL-CANDIDATE-20261124:**'):
        seen.add('now')
        lines[i] = '- **PUBLIC-DATA-FINAL-CANDIDATE-20261124:** e0ce52a4b9 full sharedPGGREEN, x86B1726PASS/A502PASS; exactclean unchanged receipts/archives c27dfbda/b5f8035a, both run trees removed. Final integrated review stillOPEN1: before first worker ownership datagram an already-detached supervisor can outlive cancellation/reader close. Authorretakes same fixture ownership; no business/UTF8/lockfree regression finding. Nativee0ce legs deliberately NOTlaunched, no release credit. Immutable input archivedce9aa531/readback2518files then owned source tree removed via sharedcleanup; original passes preserved, futurechangedfixture qualifies anew after repair. No newcollector deployed.\n'
    elif line.startswith('| DATA-QUICK-SOURCE-20261124 |'):
        seen.add('row')
        lines[i] = '| DATA-QUICK-SOURCE-20261124 | Root Codex01a20925 | PR215 e0ce fullPGGREEN/x86B1726+A502GREEN, archivesc27dfbda/b5f8035a/clean trees removed; finalreviewOPEN1 early detached-supervisor cancellation before nativeFD admission. Same author reopened fixture OS custody; sourcebusiness unchanged. Native notlaunched on knownreviewgap; final newsource qualification/review/officialdeploy pending. Sourceinputce9aa531archived and owned pinnedworktree removed; originals remain. |\n'
assert seen == {'now', 'row'} and path.read_bytes() == before
path.write_text(''.join(lines), encoding='utf-8', newline='')
git(repo, 'add', 'docs/HANDOFF.md')
git(repo, 'diff', '--cached', '--check')
git(repo, 'commit', '-m', 'docs: retain both public x86 passes and unresolved early-cancel review gap')
git(repo, 'push', 'origin', 'codex/market-data-recorder-20261124')
print(git(repo, 'rev-parse', 'HEAD'))
