"""Share the internal union and preserve current exact continuation state."""
from pathlib import Path
from datetime import datetime, timezone
import importlib.util
import json

root = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
canon = Path('C:/Users/NSDAA/CRYPTO')
coord = root / '.cache/market-data-recorder-20261124'
def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
guard = module('guard', root / '.cache/p5-closure-20261123/checked_git_evidence.py')
commit = module('commit', canon / '_wf/codex-01a20b61/checked_commit.py')
assert guard.git(root, 'rev-parse', 'HEAD') == 'ee05750bfe1078b8bce462c4900438214456d9d4'
assert not guard.git(root, 'status', '--porcelain')
assert not guard.git(coord, 'status', '--porcelain')
guard.git(coord, 'fetch', 'origin', 'main')
guard.git(coord, 'merge', '--ff-only', 'origin/main')
before = guard.git(coord, 'rev-parse', 'HEAD')
path = coord / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
assert text.count('Released separate Core4e03/prodb20') == 1
text = text.replace('Released separate Core4e03/prodb20', 'Ordinarily integrated Core4e03/prodb20 in ee05750b', 1)
note = ('- **P5-CURRENT-UNION-EE05750-20261124:** Clean pushed carrier ee05750bfe1078b8bce462c4900438214456d9d4 ordinarily joins Rootb2ee +releasedCore4e03. Sole ledger conflict resolved by keeping all Root corrections and complete incoming append; exact incoming protection_source/newtest bytes and every other Root source held, canonical core4e03-union-source-proof.json. Financial9615/C0bb30, c5af controlledcross and actual71GREEN guard correction all retained. Core claimed2c53, normal pre-edit syncLOCK_HELD preserved; ONLY new liquidation_metadata baseline test staticGREEN, actual single frozen codec baseline not yet terminal/credited. Before product writes it must complete that baseline and contextually adopt ee05750, preserving its literal capture. Exact approved five-source/seven-test transient-NONE scope stays; no native/phase/release acceptance. Existing byte-level Source b20 C0 is reused, whole integrated review remains OPEN.\n\n')
assert '**P5-CURRENT-UNION-EE05750-' not in text
text = text.replace('# HANDOFF: current work\n\n', '# HANDOFF: current work\n\n' + note, 1)
path.write_text(text, encoding='utf-8', newline='\n')
commit.pipeline(coord, 'docs: publish current P5 carrier for protection correction', ['docs/HANDOFF.md'],
                'HEAD:main', guard.runner, expected_head=before)
head = guard.git(coord, 'rev-parse', 'HEAD')
path = canon / '.cache/integration/p5-continuity-20261124/current-v7.json'
data = json.loads(path.read_text(encoding='utf-8'))
data.update(p5_root_head='ee05750bfe1078b8bce462c4900438214456d9d4', main_pointer_head=head,
    p5_last_actual_diagnostic='Exact5aa RED1/29.90 archivec2d19e08: firstE2_INVALID_PROTECTION_TRIGGER; matched saved1x fullycollateralized long no-positive-root facts. EmergencyREJECTED400/-2010 innercauseunknown; checkpointdeadline later, olderb20READTimeout separate.',
    p5_current_block='Approved PROTECTION-KNOWN-NONE-TRANSIENT with five-source/seven-test lease; old codec baseline+Rootee join before productedits, explicit realNONE metadata otherwiseunknown refusal. No normalcover/accepted safetywrite yet. All18/fullgates/currentP6join/mutations/review/release/deploy OPEN.',
    p5_next_source='Core claimed2c53/currentbaselinecapture test staticGREEN only; await ONE frozen baselinecodeccapture terminal then ordinaryRootee adoption and approved sourceimplementation. Reuse same reviewer, no new mapper/native.',
    last_normal_sync='Root48872 terminalLOCK_HELD preserved; Core10224/27990 same no bypass',
    next='Continue authorized Core baseline→Rootee join→transientstatus implementation; actual Codec oldbytes, current numeric roots, unknown/knownNONE and genuine normalcover cases before final combined qualifications.',
    phase_acceptance=False, updated_utc=datetime.now(timezone.utc).isoformat())
path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
for name in ('claim_known_none_20261124.py', 'finish_core4e03_union.py', 'record_core_union_pointer.py'):
    blob = (root / '.cache/p5-closure-20261123' / name).read_bytes()
    (canon / '.cache/p5-closure-20261123' / name).write_bytes(blob)
print(json.dumps(dict(main_head=head, root_head=data['p5_root_head'], full_phase5=False)))
