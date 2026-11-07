import hashlib
import json
from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-query-publication')
q = Path(__file__).parent
parent_q = q.parent
def git(*args):
    return subprocess.check_output(['git', '-C', str(root), *args])
original = json.loads((parent_q / 'PREMOVE_INPUT_QUALIFICATION.json').read_text(encoding='utf-8'))
pins = original['config_package_grant_doc_lock_pins']
assert all(hashlib.sha256((root / name).read_bytes()).hexdigest() == sha for name, sha in pins.items())
incoming = git('diff', '--name-only', 'facd48c5d', 'cb7e4d3bd').decode().splitlines()
for path in incoming:
    if path != 'docs/HANDOFF.md':
        assert (root / path).read_bytes() == git('show', 'cb7e4d3bd:' + path), path
relation = {'incoming': 'cb7e4d3bd9f64a97966384da4f95b3307bfdbc4d', 'incoming_changed_paths': incoming,
            'all_incoming_nonhandoff_bytes_exact': True, 'baseline_config_grant_doc_lock_pins_exact': pins,
            'whole_changed_python9_statics': 'Ruff/check+format+strict mypy PASS',
            'new18': 'UNRUN', 'original1325': 'pre-move d6dc evidence only, not post-remedy current whole GREEN',
            'remaining': 'independent review, actual Source full publisher binding, released affected native/architecture and final gates'}
(q / 'CURRENT_DEPENDENCY_INPUT_RELATION.json').write_text(json.dumps(relation, indent=2) + '\n', encoding='utf-8')
status = ('E11 owns the reservation-bound normal-order QUERY SQL producer, with Root coordination and P6 as its Source consumer. '
          'Effective P5 plan a370c679, E1/E3/E13/E17 and Amendment 5 are unchanged. '
          'Root found a full-evidence consistency gap in historical facd before native: average-price-only changes can preserve OrderRecord while changing SQL. '
          'Claim c1de0c22d preceded the remedy; pending dependency WIP 4c4e7efa2 was preserved. '
          'The ordinary coherent P6 comparator checkpoint cb7e4d3bd is integrated. Only HANDOFF conflicted; all three stages are saved. '
          'OMS now compares complete original selected before/after/evidence tuples and verdicts before any mutation. The new fixture consumes the original sink and actual fill response bytes. '
          'Whole changed nine-file Ruff, format and strict mypy pass. The exact refusal-only inverse, original 222 anchors and 18 literal cases are qualified by source, not execution. '
          'Evidence: native-query-publication-producer-v1/evidence-remedy-v2. All 18 new OMS cases remain UNRUN during TRAIN6E. '
          'Historical facd17/caller remain UNRUN. Actual d6dc pre-move H1-H5 1325 PASS, raw f4aaa5c8b911 and ZIP eecfda34, remains bounded pre-move evidence. '
          'Next: Root reviews the coherent remedy, P6 binds the actual captured Source/full publisher, then a released affected native scope. '
          'No independent full Source, SYSTEM/ALGO, PAPER, absence, ARM, MAIN or Phases 5/6 acceptance is claimed.')
p = root / 'docs/HANDOFF.md'
lines = p.read_text(encoding='utf-8').splitlines()
for prefix, replacement in (
    ('- **ROOT/E11 native QUERY producer CURRENT:**', '- **ROOT/E11 native QUERY producer CURRENT:** ' + status),
    ('| Native QUERY order/fill pending producer |', '| Native QUERY order/fill pending producer | E11 author / Root coordinator / P6 consumer / win-naji | ' + status + ' |'),
    ('- The current pre-move H1-H5 baseline for the QUERY OMS producer', '- QUERY OMS: the coherent full-evidence remedy and original P6 comparator sink are integrated. Changed nine-file statics pass; new18 remain UNRUN. Historical facd17 and current pre-move1325 keep their exact original status. Root review and released affected native checks are next; no phase acceptance.')
):
    found = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(found) == 1
    lines[found[0]] = replacement
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Merge coherent QUERY evidence sink and qualify remedy inputs'], ['push', 'origin', 'codex/p5-native-query-publication']):
    subprocess.run(['git', '-C', str(root), *args], check=True)
print(git('rev-parse', 'HEAD').decode().strip())
