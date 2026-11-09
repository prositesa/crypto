from pathlib import Path
import json
import hashlib

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/entry-cost-v1'
W = R / '.claude/worktrees/p5-entry-cost-frontier'
raw_path = W / '.cache/linux-gate/ROOT-ENTRY-ANNOT93A-DIAG-ARM/run-0001/router-pytest-A.log'
receipt_path = R / '.cache/integration/receipts/ROOT-ENTRY-ANNOT93A-DIAG-ARM.json'
raw = raw_path.read_text(encoding='utf-8')
receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit'] == 1
assert receipt['before']['head'] == receipt['after']['head'] == '93aacbf414f6253377b05836700de6ea5ec2a714'
prefix = 'E       Failed: PAPER-ENTRY-ANNOTATION-DIAGNOSTIC '
markers = [json.loads(line[len(prefix):]) for line in raw.splitlines() if line.startswith(prefix)]
assert len(markers) == 1
marker = markers[0]
gate = json.loads(next(line.removeprefix('LINUX-GATE-RESULT ') for line in raw.splitlines() if line.startswith('LINUX-GATE-RESULT ')))
assert gate['complete'] is True and gate['steps']['pytest-A']['report']['outcomes'] == {'failed': 1}
assert not marker['return_mismatch'] and not marker['unmatched_schema_frame']
host = json.loads((Q / 'HOST_FIXED_METADATA_CATEGORY_COST_E11.json').read_text(encoding='utf-8'))
declarations = json.loads((Q / 'CLOSED_60_DECLARATION_PATHS_E11.json').read_text(encoding='utf-8'))
lookup = next(row for row in marker['rows'] if row['target'] == 'schema_adapter')
assert sum(row['completed'] for row in marker['annotation_rows']) == lookup['completed']
assert sum(row['completed_inclusive_ns'] for row in marker['annotation_rows']) == lookup['completed_inclusive_ns']
joined = []
for row in marker['annotation_rows']:
    if row['index'] == 'UNKNOWN':
        assert row['started'] == row['completed'] == 0
        continue
    source = declarations['rows'][row['index']]
    measured = host['rows'][row['index']]
    fresh = measured['timings']['fresh']['median_ns']
    checked = measured['timings']['eligible']['median_ns']
    joined.append({**row,
                   'source_declaration_path': source['source_declaration_path'],
                   'annotation_text': source['annotation_text'],
                   'category': measured['category'],
                   'dependencies': measured['dependencies'],
                   'native_completed_mean_ns': row['completed_inclusive_ns'] / row['completed'] if row['completed'] else None,
                   'host_fresh_median_ns': fresh,
                   'host_checked_median_ns': checked,
                   'host_weighted_fresh_ns': fresh * row['completed'],
                   'host_weighted_checked_ns': checked * row['completed'],
                   'host_weighted_potential_saving_ns': (checked - fresh) * row['completed']})
active = [row for row in joined if row['completed']]
winners = [row for row in active if row['host_weighted_potential_saving_ns'] > 0]
result = {
    'status': 'ACTUAL_NATIVE_BOUNDED_METADATA_MEASUREMENT_INTENTIONAL_RED_NO_ORIGINAL_ACCEPTANCE',
    'source_head': receipt['before']['head'],
    'raw': {'path': str(raw_path), 'sha256': hashlib.sha256(raw_path.read_bytes()).hexdigest()},
    'receipt': {'path': str(receipt_path), 'sha256': hashlib.sha256(receipt_path.read_bytes()).hexdigest(), 'value': receipt},
    'gate': gate,
    'actual_marker': marker,
    'joined_rows': joined,
    'top_native_lookup_costs': sorted(active, key=lambda x: x['completed_inclusive_ns'], reverse=True),
    'host_weighting': {
        'interpretation': 'Actual native completed frequency multiplied by HOST3.14.6 medians, not native speed prediction or recommendation to change every target. Fresh and checked costs are metadata construction/eligibility only, no value operations.',
        'active_annotation_count': len(active),
        'hot_host_fresh_winners': winners,
        'weighted_fresh_ns': sum(row['host_weighted_fresh_ns'] for row in active),
        'weighted_checked_ns': sum(row['host_weighted_checked_ns'] for row in active),
        'weighted_positive_potential_saving_ns': sum(max(0, row['host_weighted_potential_saving_ns']) for row in active),
        'conclusion': 'NONE of the active ordinals is a HOST fresh-compiler winner. All four direct-BaseModel entries have zero actual calls. The requested finite fresh-fallback performance patch is not supported by these measurements.'
    },
    'limits': '30s checkpoint cutoff, original case incomplete1; no mismatch/unknown schema frame/UNKNOWN annotation, eventcount below cap. Schema lookup7.946s is inclusive within overlapping encode/decode/source operations. It is not the whole30s cause, an unprofiled baseline, or a product/ENTRY/ACTIVE pass. No product metadata/value/freshness/Root guard changes.'
}
p = Q / 'ANNOTATION_NATIVE_JOINED_RESULT_E11.json'
p.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(p)
print(hashlib.sha256(p.read_bytes()).hexdigest())
print(json.dumps(result['host_weighting'], indent=2))
print(json.dumps([{k: row[k] for k in ('index', 'source_declaration_path', 'completed', 'completed_inclusive_ns', 'host_weighted_potential_saving_ns')} for row in result['top_native_lookup_costs'][:8]], indent=2))
