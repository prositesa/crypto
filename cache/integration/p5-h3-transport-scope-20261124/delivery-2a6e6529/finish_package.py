"""Publish a byte-verified bounded H3 source/static package, never a gate pass."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import importlib.util
import json
import zipfile

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
WORK = ROOT / '.cache/p5-workers/h3-transport-scope'
CANON = Path('C:/Users/NSDAA/CRYPTO')
AREA = WORK / '.cache/h3-transport-scope'
DEST = CANON / '.cache/integration/p5-h3-transport-scope-20261124/delivery-2a6e6529'
SOURCE = '2a6e6529704d4894d242893cf6341e70d2ee875e'
TARGET = 'tests/hardening/h3/test_write_paths.py'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

guard = module('guard', ROOT / '.cache/p5-closure-20261123/checked_git_evidence.py')
commit = module('commit', CANON / '_wf/codex-01a20b61/checked_commit.py')
assert guard.git(WORK, 'rev-parse', 'HEAD') == SOURCE and not guard.git(WORK, 'status', '--porcelain')
selection = json.loads((AREA / 'affected-selector-passive-final/result.json').read_text(encoding='utf-8'))
assert selection['head'] == SOURCE and selection['exit'] == 0 and selection['runtime'] is False
path = WORK / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
anchor = 'Root owns official full selected Linux B/A and any causal mutant/native disposition.'
assert text.count(anchor) == 1
text = text.replace(anchor, 'Actual shared selector2a6 terminal0 chooses ALL three H3 files B/A (gate_adversary, secret_canary, write_paths), fence0; scope-only, not a qualifying gate. ' + anchor, 1)
path.write_text(text, encoding='utf-8', newline='\n')
commit.pipeline(WORK, 'docs: record exact H3 selector and bounded source delivery', ['docs/HANDOFF.md'],
                'HEAD:codex/p5-h3-transport-scope-20261124', guard.runner, expected_head=SOURCE)
head = guard.git(WORK, 'rev-parse', 'HEAD')
assert not guard.git(WORK, 'status', '--porcelain')
assert not guard.git(WORK, 'diff', SOURCE, head, '--', 'src', 'tests', 'scripts')
assert not guard.git(WORK, 'diff', '2861f0a7c098f6673dd6b0edc0e08d7bc967f2e6', head, '--', 'src', 'scripts')
assert guard.git(WORK, 'diff', '--name-only', '2861f0a7c098f6673dd6b0edc0e08d7bc967f2e6', head, '--', 'tests').splitlines() == [TARGET]
raw = (WORK / TARGET).read_bytes()
assert hashlib.sha256(raw).hexdigest() == '25754e7580bfa8cf039a343bf37a50d0d521349e7a068a48b95e2671ac5abd57'
(AREA / 'test_write_paths.py').write_bytes(raw)
(AREA / 'README.md').write_text(
    '# Bounded H3 scanner delivery\n\n'
    'Source2a6e6529704d4894d242893cf6341e70d2ee875e; later delivery commit is documentation only. '
    'Apply H3-SCANNER-ONLY.full-index.patch contextually to the exact Schema13/38851996 H3 base. '
    'Do not merge the unrelated Phase6 source from base2861.\n\n'
    'Static preparation: project Ruff/format and fresh strictMypy1 GREEN. Original112 assertion ASTs, '
    'imports/nondefinition statements and the entire original fixture/test suffix are held. '
    'Twenty-six tiny parsed-AST controls and two source-seam mutations are authored UNRUN. '
    'No helper product/test execution, Docker job, native job or router change occurred.\n\n'
    'The shared official selector on exact2a6 chose test_gate_adversary.py, test_secret_canary.py and '
    'test_write_paths.py for BOTH B and A. Selector0 is not the full static gate or runtime qualification. '
    'Root runs the official frozen full pre-gate and complete selected Linux scope, and any required causal mutant. '
    'All phase acceptance remains OPEN.\n', encoding='utf-8')
artifacts = []
for source in sorted(AREA.rglob('*')):
    if not source.is_file() or '__pycache__' in source.parts or source.suffix == '.pyc':
        continue
    relative = source.relative_to(AREA)
    if relative.name in {'delivery.json', 'canonical-publication.json'}:
        continue
    if source.is_symlink() or source.is_junction():
        raise RuntimeError('Linked evidence refused')
    data = source.read_bytes()
    artifacts.append({'name': relative.as_posix(), 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()})
manifest = {'status': 'STATIC_PREPARED_BYTE_FROZEN_NOT_RUNTIME_QUALIFIED', 'utc': datetime.now(timezone.utc).isoformat(),
            'source_head': SOURCE, 'delivery_head': head, 'base': '2861f0a7c098f6673dd6b0edc0e08d7bc967f2e6',
            'claim': '7203f611e10b23259b7795ce4fc2796f491ae82d', 'branch': 'codex/p5-h3-transport-scope-20261124',
            'target': TARGET, 'target_sha256': hashlib.sha256(raw).hexdigest(),
            'old_assertion_ASTs_held': 112, 'cheap_AST_controls_UNRUN': 26, 'source_seam_controls_UNRUN': 2,
            'official_scope': ['tests/hardening/h3/test_gate_adversary.py', 'tests/hardening/h3/test_secret_canary.py', TARGET],
            'legs': ['B', 'A'], 'selector_exit': 0, 'selector_only': True,
            'product_source_changed': False, 'runtime': 'UNRUN', 'phase_acceptance': False, 'artifacts': artifacts}
manifest_bytes = (json.dumps(manifest, indent=2) + '\n').encode('utf-8')
(AREA / 'delivery.json').write_bytes(manifest_bytes)
DEST.mkdir(parents=True, exist_ok=False)
assert DEST.resolve().parent == (CANON / '.cache/integration/p5-h3-transport-scope-20261124').resolve()
for entry in artifacts:
    relative = Path(entry['name'])
    assert not relative.is_absolute() and '..' not in relative.parts
    data = (AREA / relative).read_bytes()
    assert len(data) == entry['bytes'] and hashlib.sha256(data).hexdigest() == entry['sha256']
    target = DEST / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    assert target.read_bytes() == data
(DEST / 'delivery.json').write_bytes(manifest_bytes)
archive = DEST / 'H3-STATIC-DELIVERY.zip'
all_files = [*artifacts, {'name': 'delivery.json', 'bytes': len(manifest_bytes), 'sha256': hashlib.sha256(manifest_bytes).hexdigest()}]
with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as saved:
    for entry in all_files:
        saved.write(DEST / entry['name'], entry['name'])
with zipfile.ZipFile(archive) as saved:
    assert saved.testzip() is None and set(saved.namelist()) == {entry['name'] for entry in all_files}
    for entry in all_files:
        assert hashlib.sha256(saved.read(entry['name'])).hexdigest() == entry['sha256']
        assert hashlib.sha256((DEST / entry['name']).read_bytes()).hexdigest() == entry['sha256']
publication = {'status': 'CANONICAL_COPY_AND_ARCHIVE_BYTE_VERIFIED', 'source_head': SOURCE, 'delivery_head': head,
               'manifest_sha256': hashlib.sha256(manifest_bytes).hexdigest(), 'archive': str(archive),
               'archive_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(), 'files': len(all_files),
               'runtime': 'UNRUN', 'phase_acceptance': False}
(DEST / 'canonical-publication.json').write_text(json.dumps(publication, indent=2) + '\n', encoding='utf-8')
(AREA / 'canonical-publication.json').write_text(json.dumps(publication, indent=2) + '\n', encoding='utf-8')
print(json.dumps(publication))
