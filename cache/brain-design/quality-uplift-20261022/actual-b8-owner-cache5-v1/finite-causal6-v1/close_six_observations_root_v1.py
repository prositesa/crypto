"""Join completed once-only observations without relabelling any original score or RED."""
import hashlib
import json
from pathlib import Path
H = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
reviews = {
 'first-runtime-RED-completed-root-review-v1.json': '54840d7b95f85f0c8c563d0d7c9d9858febbb2c78de69de5e99509dc5b558159',
 'completed-execution-independent-peer-linux-01a16039-v1.json': '829a425cb3a1df8b031a696ddf41fca1d661332f27aebc4ef5210108c603880c',
 'continuation-v2/first-runtime-RED-completed-root-review-v2.json': '20102c34c84318836c039fe7279a8758359990e085cced7ce6e8f6512bee8de5',
 'continuation-v2/completed-execution-independent-peer-linux-01a16039-v2.json': 'e441f61b475378b95fdf21443e6f9b40cee691aa6b82a8ef6fbf8c9fb2c96713',
 'continuation-v3/runtime-completed-root-review-v3.json': '974a4092cfe2c409f8685dca360111a4faceedbac7eea415d8195fade0a80788',
 'continuation-v3/completed-execution-independent-peer-linux-01a16039-v3.json': '1fc0725848263912ae592ca95b26294808a7e4b00cb447bae99ec30bc4cab330'}
assert all(sha(H / n) == d for n, d in reviews.items())
epochs = ['runtime/epoch-1792662809654163700', 'continuation-runtime-v2/epoch-1792663879690590200', 'continuation-runtime-v3/epoch-1792664781161521300']
ids = []; credited = []; terminal_pins = {}
for relative in epochs:
 tp = H / relative / 'terminal.json'; t = load(tp); terminal_pins[str(tp.relative_to(H))] = sha(tp)
 assert t['all_owned_names_absent_confirmed']
 for row in t['cases']:
  assert row['executed']; ids.append(row['case_id'])
  if row['kill']: credited.append(row['case_id'])
assert ids == ['BC01', 'BC02', 'BC03', 'BC04', 'BC05', 'BC06'] and len(set(ids)) == 6
assert credited == ['BC03', 'BC04', 'BC05']
out = H / 'six-once-only-first-oracle-observations-root-v1.json'; assert not out.exists()
result = {'status': 'SIX_DISTINCT_ONCE_ONLY_FINITE_OBSERVATIONS_CLOSED_WITH_CLASSIFIER_DEBT',
 'root_and_different_peer_review_pins': reviews, 'terminal_pins': terminal_pins,
 'executed_once_only_cases': ids, 'complete_phase_reports_across_epochs': 18,
 'official_credited_kills': credited, 'official_zero_credit_retained': ['BC01', 'BC02', 'BC06'],
 'observed_planned_first_oracles': {'BC01': 'text-pair inequality Assert154', 'BC02': 'original pytest.raises helper207 DIDNOTRAISE',
  'BC03': 'post-BEGIN budget timeout Assert337', 'BC04': 'original pytest.raises helper207 DIDNOTRAISE',
  'BC05': 'original pytest.raises helper207 DIDNOTRAISE', 'BC06': 'active original control identity Assert485'},
 'formatter_debt': 'BC01 native assert text omits literal AssertionError; BC02 native Failed message omits fully-qualified class repr; BC06 native identity assertion explicitly prefixes AssertionError: assert. Pinned classifiers reject these text variants. Old official zeros and all three RED terminals remain unchanged.',
 'no_remaining_unstarted_case_or_functional_rerun_needed_for_these_observations': True,
 'prohibited_claims': ['six official kills', 'all-classified GREEN', 'baseline65 GREEN', 'later assertions reached', 'actual B8/CFE/phase/Clock/provider/financial authority'],
 'next': 'Keep scorer-format debt explicit. Any future artifact-only matcher repair must preserve these raw results and get separate review; do not spend runtime rerunning these completed cases.'}
out.write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'executed_once': 6, 'official_credited_kills': 3}))
