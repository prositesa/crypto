"""Review the five-unstarted classifier repair without importing or running it."""
import ast
import hashlib
import json
from pathlib import Path
H = Path(__file__).resolve().parent; F = H.parent; B = F.parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
fixed = {'preparation-packet-v2.json': '358cba7551abcee67d9baca8e3508d373b1c82362c1d2b7b47f31027e64073bd',
 'host-whole-inverse-proof-v2.json': '55aea60dcfa993d697edfd4264bb5ce0157318cf111a37cd2e371672743ebd4d',
 'declared-assertion-source-contracts-v2.json': '5854369ea3034ac8eba644a0eeaf5bd2c4ad174eab201de297e3fbd01cd42529'}
assert all(sha(H / n) == d for n, d in fixed.items())
p = load(H / 'preparation-packet-v2.json')
evidence = load(F / p['evidence_manifest']['path'])
assert len(evidence) == p['evidence_count'] == 40
assert sha(F / p['evidence_manifest']['path']) == p['evidence_manifest']['sha256']
assert all(sha(F / n) == d['sha256'] and (F / n).stat().st_size == d['bytes'] for n, d in evidence.items())
assert sha(F / 'run_causal5_continuation_host_worker_v2.py') == '103ed0298e0bd9caa8d5fa2c2860cb4e96582a01e831b8003ac8143484437ade'
assert sha(F / 'run_causal5_continuation_inner_worker_v2.py') == sha(F / 'run_causal6_inner_r11_v1.py') == '629fbffe127acfeef6c638e54a55f448ab77bf0a77f4283cd509e083484ac0d4'
proof = load(H / 'host-whole-inverse-proof-v2.json')
recovered = (F / 'run_causal5_continuation_host_worker_v2.py').read_bytes().decode()
for change in reversed(proof['transforms']):
 assert recovered.count(change['after']) == change['count'], change['label']
 recovered = recovered.replace(change['after'], change['before'])
assert recovered.encode() == (F / 'run_causal6_host_r11_v1.py').read_bytes()
assert sha(F / 'run_causal6_host_r11_v1.py') == '765e86729d74c86ea39a66318a87aeb04d2cfcf0d2afbf32e2990fcbff173088'
plan = load(F / 'runtime-continuation-plan-v2.json')
assert sha(F / 'runtime-continuation-plan-v2.json') == '1e223d1fd7b2981416873fc98de7a5e3653089297987851aa69cdbd3b62d8125'
assert plan['future_release_required']['status'] == 'ROOT_RELEASE_B8_FINITE_CAUSAL5_CONTINUATION_AMD_A'
assert [c['id'] for c in plan['cases']] == ['BC02', 'BC03', 'BC04', 'BC05', 'BC06']
assert plan['hard_timeout_seconds'] == 300 and plan['owned_kill_timeout_seconds'] == plan['owned_exact_name_query_timeout_seconds'] == 30
assert all(sha(B / n) == d for n, d in plan['immutable_basis'].items())
old = {c['id']: c for c in load(F / 'runtime-plan-v1.json')['cases']}
for c in plan['cases']:
 unchanged = {k: v for k, v in c.items() if k != 'assertion_source_contract'}
 assert unchanged == old[c['id']]
 if c['id'] in ('BC03', 'BC06'):
  contract = c['assertion_source_contract']; source = F / c['source_relative'] / contract['path']
  raw = source.read_bytes(); assert sha(source) == contract['sha256']
  nodes = [n for n in ast.walk(ast.parse(raw)) if isinstance(n, ast.Assert) and n.lineno == contract['line']]
  assert len(nodes) == 1 and hashlib.sha256(ast.dump(nodes[0], include_attributes=False).encode()).hexdigest() == contract['assert_AST_sha256']
  assert ast.get_source_segment(raw.decode(), nodes[0]) == contract['statement'] == c['first_oracle_rules']['statement_fragment']
 else:
  assert 'assertion_source_contract' not in c
assert plan['prior_BC01']['recorded_credited_kills'] == 0 and not plan['prior_BC01']['BC01_or_baseline_rerun']
out = H / 'preparation-completed-root-source-harness-review-v2.json'; assert not out.exists()
result = {'status': 'ROOT_FIVE_UNSTARTED_CONTINUATION_METADATA_CLEAR_PENDING_PEER_AND_FRESH_RELEASE',
 'fixed_basis_pins': fixed, 'evidence40_raw_exact': True,
 'whole_old_host_inverse_raw_and_AST_including_locations_exact': True,
 'inner_rawexact_and_source_mutants_tests_config_unchanged': True,
 'only_five_original_unstarted_cases': True, 'old_BC01_RED_zero_preserved_no_transfer_or_rerun': True,
 'root_review': 'Full host diff and frozen assert contracts read. BC03/06 require exact original test SHA and ast.Assert hash/line/statement, final actual traceback frame and following source statement, matching XML failure text/message beginning assert, while prior outer phases/exit/vv/XML/absence guards remain. BC02/04/05 retain literal DIDNOTRAISE fragment matcher. This is a finite trusted fixture rule, not observed exception-class telemetry or hostile traceback authentication.',
 'metadata_fix': 'Stale future-release SIX status corrected to FIVE only; original17/packet6c0d/evidence and one-literal inverse retained in history. Host103e/inner629f unchanged.',
 'runtime_or_actual_guard_freeze': False,
 'root_metadata_STOP_preserved': 'review_preparation_root_pins_STOP_v2.py assumed string pin values; actual manifest40 stores sha256 and bytes objects. Corrected reviewer schema only, candidate untouched; no product/static/runtime rerun.',
 'limits': 'Prospective five outcomes only. Original BC01 official0 stays0, no baseline or actual B8/Clock/CFE/phase acceptance. Separate peer and exact root release required; private MAXONE scheduling remains root responsibility.'}
out.write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'status': result['status']}))
