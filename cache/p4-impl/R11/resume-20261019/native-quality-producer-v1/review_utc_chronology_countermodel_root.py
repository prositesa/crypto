"""Source-reading and arithmetic review only; no product import or runtime test."""
import ast
import hashlib
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
proposal = here / 'native-quality-utc-consumer-chronology-next-proposal-01a16039-v1.json'
assert sha(proposal) == '25b5d097f3c300b4bb6384207ae260312d7eb281f22a8a5e3d912c7bb7986d14'
p = load(proposal)
freeze = load(here / 'whole-before.json')
anchors = 0
for row in p['selective_source_pins_and_ast_anchors']:
    file = root / row['path']
    assert sha(file) == row['sha256'] == freeze['pins'][row['path']]
    nodes = {}
    def visit(parent, prefix=''):
        for n in ast.iter_child_nodes(parent):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = prefix + n.name
                nodes[name] = n
                visit(n, name + '.')
            else:
                visit(n, prefix)
    visit(ast.parse(file.read_bytes()))
    for item in row['anchors']:
        node = nodes[item['qualified_name']]
        assert node.lineno == item['line'] and node.end_lineno == item['end_line']
        assert hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest() == item['ast_sha256']
        anchors += 1
for row in p['reference_pins']:
    assert sha(root / row['path']) == row['sha256']
counter = p['negative_evidence_read_only_countermodel']
probe = counter['one_original_probe_possible']
b = counter['next_original_bracket']
resolution = 1_000_000
rtt = probe['finish_mono_ns'] - probe['start_mono_ns']
assert rtt == 2_000_000 == probe['finish_host_utc_ns'] - probe['start_host_utc_ns']
offset = probe['server_time_ms'] * resolution + resolution // 2 - (probe['finish_host_utc_ns'] - rtt // 2)
initial = (rtt + resolution + 1) // 2
assert offset == 0 and initial == 1_500_000
assert probe['anchor_utc_ns'] == probe['finish_host_utc_ns'] and probe['anchor_mono_ns'] == probe['finish_mono_ns']
assert b['M0_ns'] < b['unrecorded_but_admissible_U_mono_position_ns'] < b['M1_ns']
true_utc = lambda mono: probe['anchor_utc_ns'] + mono - probe['anchor_mono_ns']
assert b['U_ns'] == true_utc(b['unrecorded_but_admissible_U_mono_position_ns'])
for which in ['M0', 'M1']:
    age = b[which + '_ns'] - probe['anchor_mono_ns']
    assert age == b['age_' + which + '_ns'] and 0 < age < 300 * 1_000_000_000
    uncertainty = initial + age * 100 // 1_000_000
    assert uncertainty == b['u0_ns' if which == 'M0' else 'u1_ns'] < 500 * resolution
    skew = b['U_ns'] - probe['anchor_utc_ns'] - age
    assert skew == b['fixed_U_skew_before_ns' if which == 'M0' else 'fixed_U_skew_after_ns']
    assert abs(skew) < 20 * resolution + age * 100 // 1_000_000
assert b['T_ns'] == b['U_ns'] + offset
assert true_utc(b['M1_ns']) == b['actual_UTC_M1_in_this_continuous_scenario_ns']
assert true_utc(b['M1_ns']) - b['T_ns'] == 9_000_000 > b['u1_ns']
out = here / 'utc-chronology-countermodel-root-read-review.json'
assert not out.exists()
out.write_text(json.dumps({'status': 'CLOSED_NEGATIVE_SOURCE_READING_EVIDENCE_ONLY', 'reviewer': '/root',
    'proposal_sha256': sha(proposal), 'source14_and_reference9_pins_exact': True, 'AST_anchors_verified': anchors,
    'arithmetic': {'honest_probe_offset_ns': offset, 'initial_uncertainty_ns': initial, 'after_uncertainty_ns': b['u1_ns'], 'true_UTC_M1_minus_sameU_T_ns': 9_000_000},
    'review': 'Read full ClockPlan and source policy/sample/probe/projectbracket/samplecause/estimate contracts directly. The continuous no-step countermodel is admitted by the original probe and fixedU skew/age/health branches with one retained sample; sameU correctedT +/- agedoffsetuncertainty is not a general UTC(M1) enclosure.',
    'scope': 'Disproves only the proposed enclosure under existing source contract. No product import, constructed owned source, test/runtime/model/network call, new clock rule or fullR11 acceptance. No extrapolation against every possible future contract.',
    'disposition': 'Retain nativeUTCconsumer refusal. No historicalU wrapper or new elapsed/midpoint/restamp implementation granted. Future temporal compiler needs explicit chronology/reference and scalar consumer contract.'}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'source_read_only': True}))
