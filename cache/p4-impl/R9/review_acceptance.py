"""Audit immutable R9 receipts. This never changes the ledger or runner results."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
REVIEW = ROOT / '.cache/p4-impl/R9'
RUN = REVIEW / 'mutations/run-0003'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


checks = []


def check(label, condition):
    checks.append({'check': label, 'passed': bool(condition)})


catalogue = read(RUN / 'catalogue.json')
manifest = read(RUN / 'manifest.json')
results = read(RUN / 'results.json')
original = read(REVIEW / 'mutations/run-0002/catalogue.json')
mutants = {item['id']: item for item in catalogue['mutants']}
old_mutants = {item['id']: item for item in original['mutants']}
proof_files = ['mutation-equivalences.json', 'guard-mutation-equivalences.json']
proofs = {}
for filename in proof_files:
    for item in read(REVIEW / filename)['entries']:
        check('unique proof ' + item['id'], item['id'] not in proofs)
        check('equivalence is never a kill ' + item['id'], item['credited_as_killed'] is False)
        proofs[item['id']] = item
check('exact142 original mutant identities', len(mutants) == 142 and mutants.keys() == old_mutants.keys())
check('same literal edit for every identity', all(
    (item['path'], item['old'], item['new']) ==
    (old_mutants[ident]['path'], old_mutants[ident]['old'], old_mutants[ident]['new'])
    for ident, item in mutants.items()))
check('fixed catalogue matches manifest', digest(RUN / 'catalogue.json') == manifest['catalogue_sha256'])
check('twelve explicitly reviewed equivalents', len(proofs) == 12 and set(proofs) <= mutants.keys())
check('only superseded cross-wallet planning item', catalogue['planning_gaps'] == [{
    'id':'R9-M19', 'description':'The original cross-wallet estimate is void: all books now require ISOLATED.',
    'replacement_coverage':'R9-M101 separately attempts the forbidden CROSSED choice.',
    'status':'superseded_by_amendment_8'}])
check('every pinned source/test/config byte still current', all(
    (ROOT / name).is_file() and digest(ROOT / name) == sha
    for name, sha in manifest['copied_inputs_sha256'].items()))
check('run finished for review', results['status'] == 'needs_review')
check('source restoration', results.get('snapshot_sources_restored') is True)
check('canonical never changed during mutation run', results.get('canonical_sources_unchanged_during_run') is True)
check('current source matches mutation snapshot', results.get('canonical_matches_snapshot') is True)
check('no canonical write operations', results.get('canonical_write_operations') == 0)
observed = {item['id']: item for item in results['results']}
check('all142 executed once', len(results['results']) == len(observed) == 142 and observed.keys() == mutants.keys())
for ident, item in observed.items():
    baseline = results['baselines'][item['baseline']]
    check('green baseline ' + ident, baseline['status'] == 'passed' and baseline['exit'] == 0
        and baseline['failures'] == baseline['errors'] == 0 and baseline['tests'] > 0)
    check('same test and skip inventory ' + ident, all(
        item.get(key) == baseline.get(key)
        for key in ('tests', 'case_inventory_sha256', 'skipped_inventory_sha256')))
    check('correct fixed mutant hashes ' + ident,
        item['mutant_source_sha256'] == mutants[ident]['mutant_source_sha256']
        and item['mutant_bundle_sha256'] == mutants[ident]['mutant_bundle_sha256'])
    check('disposable target restored ' + ident, item.get('byte_exact_restored') is True)
    if ident in proofs:
        check('equivalent survived without errors ' + ident,
            item['status'] == 'survived' and item['exit'] == 0
            and item['failures'] == item['errors'] == 0)
    else:
        junit = ET.parse(item['junit']).getroot()
        failures = list(junit.iter('failure'))
        check('genuine assertion kill ' + ident, item['status'] == 'killed'
            and item['exit'] == 1 and item['errors'] == 0 and len(failures) > 0
            and all(f.get('type', '') == 'AssertionError'
                or f.get('message', '').startswith(('assert ', 'AssertionError', 'Failed: DID NOT RAISE'))
                for f in failures))
    proof = read(Path(item['import_proof']))
    check('mutated imports stay in isolated snapshot ' + ident,
        all(Path(path).resolve() == (RUN / 'snapshot' / name).resolve()
            for name, path in proof['modules'].items()))

gate_path = ROOT / '.cache/linux-gate/P4-R9/run-0002/summary.json'
gate = read(gate_path) if gate_path.is_file() else None
linux_mutations_path = REVIEW / 'linux-mutation-review.json'
check('Linux-native leg B mutation review (PLAN340) exists', linux_mutations_path.is_file())
if linux_mutations_path.is_file():
    linux_mutations = read(linux_mutations_path)
    check('Linux-native mutation review accepted', linux_mutations.get('status') == 'ACCEPTED')
check('authoritative full Docker receipt exists', gate is not None)
if gate is not None:
    check('full Docker GREEN with no new findings', gate['verdict'] == 'GREEN' and not gate['findings'])
    check('full gate pins current tested checkpoint', gate['head'] == '0e51dc8c976cf2bd6ea911e446dd69eb8f831f0a')
report = {
    'schema': 1, 'task': 'P4-R9', 'source_checkpoint': '0e51dc8c976cf2bd6ea911e446dd69eb8f831f0a',
    'status': 'ACCEPTED' if all(c['passed'] for c in checks) else 'INCOMPLETE',
    'mutation_summary': dict(Counter(item['status'] for item in observed.values())),
    'equivalent_ids': sorted(proofs), 'equivalents_credited_as_kills': 0,
    'proof_review': 'Root reviewed sign partition, unreachable positive movement, dominated liquidation predicate, zero-room floors, zero-net symmetry, preflight deadline implication and buffered=1 algebra. Proofs are manual mathematical reviews; this script checks their pinned receipt identities.',
    'proof_file_sha256': {name: digest(REVIEW / name) for name in proof_files},
    'catalogue_sha256': digest(RUN / 'catalogue.json'),
    'results_sha256': digest(RUN / 'results.json'),
    'gate_summary_sha256': digest(gate_path) if gate is not None else None,
    'planning_gaps': catalogue['planning_gaps'], 'source_aliases': catalogue['source_aliases'],
    'checks': checks,
}
(REVIEW / 'acceptance-review.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print(json.dumps({key: report[key] for key in ('status', 'mutation_summary', 'equivalent_ids')}))
print(json.dumps({'failed_checks': [c['check'] for c in checks if not c['passed']]}))
