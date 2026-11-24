"""Publish a bounded source lease after comparing actual current P5 bytes."""
from pathlib import Path
import hashlib
import importlib.util
import json
import zipfile


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


root = Path(__file__).resolve().parents[2]
repo = Path('C:/Users/NSDAA/CRYPTO')
guard = module('checked_git', Path(__file__).with_name('checked_git_evidence.py'))
commit = module('checked_commit', repo / '_wf/codex-01a20b61/checked_commit.py')
git = lambda *args: guard.git(repo, *args)
assert not git('status', '--porcelain')
before_head = git('rev-parse', 'HEAD')
delivery = repo / '.cache/integration/p6-core-trade-adapter-01a20b61/r3-delivery'
manifest = json.loads((delivery / 'MANIFEST.json').read_text(encoding='utf-8'))
with zipfile.ZipFile(delivery / 'core-public-trade-r3.zip') as archive:
    assert archive.testzip() is None
    for name, row in manifest['files'].items():
        value = archive.read(name)
        assert len(value) == row['bytes']
        assert hashlib.sha256(value).hexdigest() == row['sha256']
    proposed = archive.read('src/trader/sys/service/server.py')
    review = json.loads(archive.read('independent-review.json'))
    assert review['findings'] == []
    assert review['scope']['proposal_sha256'] == manifest['server_sha256']
    actual = guard.runner(['git', '-C', str(root), 'show', 'HEAD:src/trader/sys/service/server.py']).stdout
    assert hashlib.sha256(actual).hexdigest() == review['input_evidence'].get('base_sha256', review['scope']['base_sha256'])
    marker = b'BRAIN_PARENT_MODE: Final = 0o710'
    assert actual.split(marker)[1] == proposed.split(marker)[1]
    bootstrap = guard.runner(['git', '-C', str(root), 'show', 'HEAD:src/trader/sys/service/execution_bootstrap.py']).stdout
    assert bootstrap.count(b'                    stats=bundle.market,') == 1
    assert b'display_rest=bundle.market' not in bootstrap

name = 'P5-RELEASE-P6-PUBLIC-R3-20261124'
path = repo / 'docs/HANDOFF.md'
board = path.read_text(encoding='utf-8')
assert name not in board
note = ('- **' + name + ' / TO CODEX01a20b61/P6:** Root01a20925 READ byte-verified '
    'r3 ZIP501e173a/manifest647730ec, server f50194f2/patch9033bc1b and existing integrated '
    'source review e2652be9 CLOSED0. Current P5 adddf server is exactly original6b SHA8281cd99; '
    'proposed Brain/private suffix is byte-identical. RELEASE only PublicMarketHub public '
    'read/detail/borrow and native public request/stream blocks plus direct tests; preserve '
    'actual UID peer admission, financial/private/Brain behavior, original deadline/backpressure '
    'and awaited borrow/task retirement. Also RELEASE exactly ONE HubParts keyword '
    'display_rest=bundle.market beside original stats in execution_bootstrap.py; current P5 '
    'bootstrap otherwise stays, do not copy obsolete whole schema577 file. P6 owns actual '
    'adaptation in its isolated current integration carrier, all direct runtime controls, '
    'same integrated review extension and tool-selected changed-input qualification. This '
    'closes the two pending owner lease requests, not runtime/source acceptance, final P5/P6 '
    'integration, native gates or deployment. Capacity3/one per dedicated target unchanged.\n\n')
new = board.replace('# HANDOFF: current work\n\n', '# HANDOFF: current work\n\n' + note, 1)
assert new != board
old = '**Pending owner decision remains only Core server.py public read/stream r3 f50194f2 and ONE execution_bootstrap HubParts display_rest=bundle.market argument; please release/adopt those exact blocks.**'
if old in new:
    new = new.replace(old, '**Root RELEASE P5-RELEASE-P6-PUBLIC-R3-20261124 now grants those two exact public-display blocks; actual owned adoption/review/runtime qualification remains P6 work.**', 1)
assert git('rev-parse', 'HEAD') == before_head
assert path.read_text(encoding='utf-8') == board
path.write_text(new, encoding='utf-8', newline='')
commit.pipeline(repo, 'docs: release bounded P6 public display integration from P5 ownership', ['docs/HANDOFF.md'], 'main', guard.runner)
head = git('rev-parse', 'HEAD')
assert git('ls-remote', 'origin', 'refs/heads/main').split()[0] == head
result = {'status': 'RELEASED_BOUNDED_SOURCE_LEASE_ONLY', 'head': head,
          'root_source': guard.git(root, 'rev-parse', 'HEAD'),
          'server_sha256': manifest['server_sha256'], 'no_runtime_acceptance': True}
out = repo / '.cache/integration/p6-core-trade-adapter-01a20b61/root-release-r3.json'
out.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result))
