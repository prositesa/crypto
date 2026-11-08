"""Read one explicit terminal native log; no source/runtime imports or mutation."""
import hashlib
import json
import sys
from pathlib import Path

path = Path(sys.argv[1]).resolve(strict=True)
raw = path.read_bytes()
assert len(raw) <= 20 * 1024 * 1024
labels = frozenset(('BOOTSTRAP', 'FUNDING_REFRESH', 'FUNDING_CAPTURE', 'FUNDING_VALIDATE', 'OWNED_POINT', 'HISTORY_IO', 'DRAIN', 'MARK_READ', 'FAKE_HISTORY_GATE'))
clauses = (
    'held.source is not BINANCE',
    'not projected.selection_stable',
    'not projected.usable_membership_stable',
    'not projected.state_reasons_stable',
    'not before.usable_for_signing',
    'not after.usable_for_signing',
    'before.offset_ns is None',
    'before.offset_ns != after.offset_ns',
    'current original Clock capture != held',
    'current original controller capture is not root',
)
observations, failures, unique = [], [], set()
for line in raw.decode('utf-8', errors='strict').splitlines():
    marker = 'INITIAL-SETUP-DIAGNOSTIC '
    if marker not in line:
        continue
    payload = line.split(marker, 1)[1].strip()
    try:
        note = json.loads(payload)
    except json.JSONDecodeError:
        failures.append('marker JSON incomplete/unparseable => UNKNOWN')
        continue
    digest = hashlib.sha256(payload.encode('utf-8')).hexdigest()
    if digest in unique:
        continue
    unique.add(digest)
    if len(unique) > 4:
        failures.append('more than4 distinct marker notes => UNKNOWN')
        break
    events = note.get('events')
    valid = (
        type(events) is list and len(events) <= 256
        and type(note.get('catch_ns')) is int
        and note['catch_ns'] >= 0
        and note.get('grade') == 'BOUNDED_DIAGNOSTIC_ONLY'
        and note.get('overflow') is False
    )
    if valid:
        valid = all(
            type(row) is list and len(row) == 4 and row[0] in labels
            and row[1] in {'START', 'RETURN'}
            and type(row[2]) is int and type(row[3]) is int
            and 0 <= row[3] <= note['catch_ns']
            for row in events
        )
    if not valid:
        observations.append({'grade': 'UNKNOWN', 'note_sha256': digest, 'reason': 'invalid/missing/capped original events'})
        continue
    stacks, complete, unmatched = {}, [], []
    for label, phase, thread, when in events:
        stack = stacks.setdefault((label, thread), [])
        if phase == 'START':
            stack.append(when)
        elif stack:
            started = stack.pop()
            complete.append({'label': label, 'thread': thread, 'start_ns': started, 'return_ns': when, 'duration_ns': when-started, 'grade': 'MATCHED_START_RETURN_INCLUSIVE'})
        else:
            unmatched.append({'label': label, 'thread': thread, 'return_ns': when, 'grade': 'UNKNOWN_RETURN_WITHOUT_START'})
    for (label, thread), starts in stacks.items():
        for start in starts:
            unmatched.append({'label': label, 'thread': thread, 'start_ns': start, 'catch_ns': note['catch_ns'], 'upper_bound_ns': note['catch_ns']-start, 'grade': 'START_TO_CATCH_UPPER_BOUND_ONLY'})
    point = note.get('point', {})
    point_disposition = {'grade': 'UNKNOWN', 'reason': 'no correlated original point guard refusal'}
    if point.get('grade') == 'MATCHED_ORIGINAL_FAILED_FRAME':
        index = point.get('clause_index')
        line_number = point.get('clause_line')
        if type(index) is int and 0 <= index < 10 and line_number == index + 218:
            point_disposition = {'grade': 'ORIGINAL_GUARD_SHORT_CIRCUIT_CLAUSE_OBSERVED', 'index': index, 'line': line_number, 'predicate': clauses[index], 'thread': point['thread'], 'call': point['call'], 'stored_original_flags_and_ages': point.get('stored'), 'limits': 'Only original exception+same frame/thread contiguousLINE qualifies clause; no guard reread or authority minted'}
    observations.append({'grade': 'BOUNDED_DIAGNOSTIC_DATA_ONLY', 'note_sha256': digest, 'python': note.get('python'), 'event_count': len(events), 'events': events, 'complete_intervals': complete, 'unmatched_or_upper_bounds': unmatched, 'point': point_disposition, 'limits': 'Inclusive observer timing, not native product performance or proof original deadlines are sufficient'})
result = {'grade': 'DIAGNOSTIC_DATA_ONLY_NOT_REMEDY_OR_ACCEPTANCE', 'raw_path': str(path), 'raw_sha256': hashlib.sha256(raw).hexdigest(), 'distinct_notes': len(unique), 'parse_failures': failures, 'observations': observations, 'no_marker_means': 'No failure-only marker => UNKNOWN cause, never inferred original success or guard clause', 'original_results': 'Read official strict receipt separately; no result/gate judgment by this parser', 'source': 'b36a17b220947ec3daaf71d161c0017d4573e07b fixed9codes; no source imports/run/edits'}
out = Path(__file__).with_name('ACTUAL_SETUP2_DIAGNOSTIC_OBSERVATIONS.json')
assert not out.exists(), 'preserve existing native observation; use separate explicit analysis revision'
out.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'raw_sha256': result['raw_sha256'], 'distinct_notes':len(unique), 'parse_failures':failures, 'point_summaries':[o.get('point') for o in observations], 'intervals': [{'complete':o.get('complete_intervals'), 'upper_bounds':o.get('unmatched_or_upper_bounds')} for o in observations]}))
