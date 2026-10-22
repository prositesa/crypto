"""Root four-case source/harness metadata review, no classifier execution."""
import ast
import hashlib
import json
from pathlib import Path
H = Path(__file__).resolve().parent; F = H.parent; B = F.parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
assert sha(H / 'preparation-packet-v3.json') == 'c3cc99337bab41a4dc88d435c2eb2ffcc8c1f4e715ef82368799619fd71e62a2'
p = load(H / 'preparation-packet-v3.json')
assert sha(F / p['evidence_manifest']['path']) == p['evidence_manifest']['sha256']
evidence = load(F / p['evidence_manifest']['path'])
assert len(evidence) == p['evidence_count'] == 10
assert all(sha(F / n) == d['sha256'] and (F / n).stat().st_size == d['bytes'] for n, d in evidence.items())
assert sha(F / p['host']['path']) == p['host']['sha256'] == '15e742852a21399c4a8978900a97c945bc67bfe93149786027c6cdb047df546e'
assert sha(F / p['inner']['path']) == sha(F / 'run_causal5_continuation_inner_worker_v2.py') == '629fbffe127acfeef6c638e54a55f448ab77bf0a77f4283cd509e083484ac0d4'
proof = load(F / p['whole_host_inverse']['path'])
recovered = (F / p['host']['path']).read_bytes().decode()
for change in reversed(proof['transforms']):
 assert recovered.count(change['after']) == change['count'], change['label']
 recovered = recovered.replace(change['after'], change['before'])
assert recovered.encode() == (F / 'run_causal5_continuation_host_worker_v2.py').read_bytes()
plan = load(F / p['plan']['path'])
assert sha(F / p['plan']['path']) == '036a2c6685b302b0ef2f7a084bfb463425e5820bd90526ba91da5160c30c8c5f'
assert [c['id'] for c in plan['cases']] == ['BC03', 'BC04', 'BC05', 'BC06']
assert plan['future_release_required']['status'] == 'ROOT_RELEASE_B8_FINITE_CAUSAL4_CONTINUATION_AMD_A'
assert plan['hard_timeout_seconds'] == 300 and plan['owned_kill_timeout_seconds'] == plan['owned_exact_name_query_timeout_seconds'] == 30
assert all(sha(B / n) == d for n, d in plan['immutable_basis'].items())
old = {c['id']: c for c in load(F / 'runtime-continuation-plan-v2.json')['cases']}
for c in plan['cases']:
 assert {k: v for k, v in c.items() if k != 'raises_source_contract'} == old[c['id']]
 if c['id'] in ('BC04', 'BC05'):
  con = c['raises_source_contract']; raw = (F / c['source_relative'] / con['path']).read_bytes()
  assert hashlib.sha256(raw).hexdigest() == con['sha256']
  tree = ast.parse(raw)
  helper = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'refused')
  with_node = helper.body[0]
  assert isinstance(with_node, ast.With) and with_node.lineno == con['line'] == 207
  assert ast.dump(with_node, include_attributes=False) == ast.dump(ast.parse('with pytest.raises(GroundingContractError) as caught:\n    action()\n').body[0], include_attributes=False)
  assert ast.get_source_segment(raw.decode(), with_node).splitlines()[0] == con['statement'] == c['first_oracle_rules']['statement_fragment']
  assert con['native_exact_message'] == 'Failed: DID NOT RAISE GroundingContractError'
before = ast.parse((F / 'run_causal5_continuation_host_worker_v2.py').read_bytes())
after = ast.parse((F / p['host']['path']).read_bytes())
fn = lambda tree: next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_matches_declared_assertion')
assert ast.dump(fn(before), include_attributes=True) == ast.dump(fn(after), include_attributes=True)
out = H / 'preparation-completed-root-source-harness-review-v3.json'; assert not out.exists()
result = {'status': 'ROOT_FOUR_UNSTARTED_CONTINUATION_METADATA_CLEAR_PENDING_PEER_AND_FRESH_RELEASE',
 'packet_sha256': sha(H / 'preparation-packet-v3.json'), 'host_sha256': p['host']['sha256'],
 'evidence10_raw_exact': True, 'whole_v2_host_inverse_RAW_and_AST_including_locations_exact': True,
 'strict_assert_helper03_06_AST_including_locations_unchanged': True,
 'four_original_case_metadata_unchanged_except_declared_raises_contracts04_05': True,
 'root_review': 'Read entire host diff and contracts. New04/05 matcher binds original full test SHA, selected test/helper/With207 and native imports ASTs, final actual helper frame and header, exact original native XML message plus identical hook/XML failure text and final E line. It does not merely discard missing literal fragments. 03/06 strict assertion helper unchanged. Original runtime/guard/300/kill30/query30/vv/phases/XML/security/survivor0/stop lifecycle recovers byte-for-byte after inverse.',
 'original_BC01_BC02_official_zero_preserved_no_transfer_or_rerun': True,
 'runtime_or_actual_guard_freeze': False,
 'limits': 'Finite trusted frozen fixture classifier only, no observed exception-class authority, general provenance, actual B8/CFE/Clock/phase or financial acceptance. Four prospective jobs require different metadata peer and fresh exact root release; private MAXONE remains root scheduling responsibility.'}
out.write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'status': result['status']}))
