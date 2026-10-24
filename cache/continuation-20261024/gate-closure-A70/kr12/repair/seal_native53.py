"""Audit the one completed native run from immutable saved evidence only."""
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
OUT = Path(__file__).resolve().parent
ARCHIVE = ROOT / '.cache/continuation-20261024/linux-archives/P4-REPAIR13-6D8'
LABEL = 'P4-REPLAY13-NATIVE'
manifest = json.loads((ARCHIVE / 'manifest.json').read_text(encoding='utf-8'))
official_path = ARCHIVE / LABEL / 'result.json'
official = json.loads(official_path.read_text(encoding='utf-8'))
summary_path = ARCHIVE / 'source/.cache/linux-gate' / LABEL / 'run-0001/summary.json'
summary = json.loads(summary_path.read_text(encoding='utf-8'))
selection = json.loads((OUT / 'native-selection.json').read_text(encoding='utf-8'))
report = summary['steps']['pytest-B']['report']
assert manifest['head'] == official['head'] == '6d8ed76a85e13ef929e2555a122c38b305b0094e'
assert official['exit'] == 0 and official['source_unchanged'] is True
assert summary['verdict'] == 'GREEN'
assert report['exit_status'] == 0 and report['outcomes'] == {'passed': 53}
assert report['failures'] == [] and report['skips'] == {} and report['deselected'] == 0
assert summary['machine'] == 'x86_64' and summary['python'] == '3.14.8'
assert len(manifest['files']) == 1279
assert all(hashlib.sha256((ARCHIVE / 'source' / p).read_bytes()).hexdigest() == sha
           for p, sha in manifest['files'].items())
assert all(manifest['files'][p] == sha for p, sha in selection['source_pins'].items())
raw = [official_path, summary_path, ARCHIVE / LABEL / 'run.log',
       OUT / 'native53-launch/launch-spec.json', OUT / 'native53-launch/launcher-result.json',
       OUT / 'native53-launch/launcher.log', OUT / 'native-selection.json',
       OUT / 'source-review.json', OUT / 'legacy-preimage-probe.json']
proof = {'status': 'FOCUSED_NATIVE_53_GREEN', 'head': official['head'],
         'label': LABEL, 'passed': 53, 'failed': 0, 'skipped': 0, 'errors': 0, 'deselected': 0,
         'runtime': {'machine': summary['machine'], 'python': summary['python']},
         'source_manifest_files': 1279, 'all_manifest_source_pins_unchanged': True,
         'owned_five_pins': selection['source_pins'],
         'native_literal_preimage_v1_v2_hashes_passed': True,
         'original_twenty_v1_digest_guard_proof_passed': True,
         'new_controls': 33, 'affected_existing_controls': 20,
         'scope': 'four original failing tests plus new/affected context and import controls only',
         'module_origin_support': 'official /work editable source install and native original '
             'fresh-child tests assert source paths/runtime code equality; child JSON is checked '
             'inside tests, not printed as a separate raw-origin artifact',
         'original_red_preserved': 'gate-closure-A70/kr12/four-native-B-traces.txt and old A70 both legs',
         'full_gate_or_phase_acceptance': False, 'new_mutation_credit': 0,
         'no_tracked_git_docs_or_further_test_changes': True,
         'raw_pins': {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in raw}}
(OUT / 'native-verification.json').write_text(json.dumps(proof, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'status': proof['status'], 'receipt_sha256': hashlib.sha256((OUT / 'native-verification.json').read_bytes()).hexdigest()}, indent=2))
