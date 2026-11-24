"""Record the measured cause and the exact bounded producer/consumer design."""
from pathlib import Path
import importlib.util
import hashlib
import json

root = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
canon = Path('C:/Users/NSDAA/CRYPTO')
coord = root / '.cache/market-data-recorder-20261124'
area = canon / '.cache/integration/p5-closure-20261123/fill-protection-20261124/DIAG-P5-FILL-FACTS-5aa201-B'
facts = json.loads((area / 'measured-saved-liquidation-facts.json').read_text())
assert facts['head'] == '5aa201c968599009fcce6b74ae87af7ca158e0fc'
assert facts['original_builder']['message'] == 'E2_INVALID_PROTECTION_TRIGGER'
assert facts['saved_basis']['matching_engines'] == 1 and all(facts['saved_basis']['agreement'].values())
assert hashlib.sha256(Path(facts['archive']['path']).read_bytes()).hexdigest() == facts['archive']['sha256']

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

guard = module('guard', root / '.cache/p5-closure-20261123/checked_git_evidence.py')
commit = module('commit', canon / '_wf/codex-01a20b61/checked_commit.py')
decision = ('- **PROTECTION-KNOWN-NONE-TRANSIENT-20261124 / Root ACK + SOURCE LEASE:** Exact5aa201 diagnosticc2d19e08 preserves FIRST E2_INVALID_PROTECTION_TRIGGER at exec_plan661; unique actual saved MARKET32/audit44 engine matches plan position across quantity/entry/family/leverage/mark. Long0.001*82759.90 equals collateral82.75990 at1x; tier numerators0/-500/-8000 and positive denominators prove the existing synthetic model has no positive liquidation-side root. Report remains UNKNOWN until explicit producer path is implemented. ACCEPT design: one Core liquidation_result(status,price) calculation, old liquidation_price facade byte/numeric-compatible; NONE only fully supported consistent entry/tier/root proof, never generic exhausted-loop/flat/missing/ambiguous/IMMEDIATE/CALC_FAILURE. Optional kw-only ordinary VenueResult metadata defaultsNone and MUST be excluded from serialization even when supplied (Annotated Field(exclude=True), actual pinned Pydantic source support read); no VenuePosition/durable schema change. Existing _read lock/Clock/deadline/genesis/KeyError/classifier flow stays, internal explicit position_facts overload unpacks one existing fetch, one usual VenueResult validation; no second calculation/callback/worker/query. Explicit-key unique position only; Desk preserves metadata into same ReadObservation/optional ProtectionContext. Central planner retains legacy numeric liquidation/mark/declared-stop bounds, accepts absent price only explicit calculated NONE, refuses unknown/inconsistent/IMMEDIATE/CALC. All ownership/slots/FULL/freshness/original5s/6s stay. Lease Core ONLY src/trader_domain/{venue_core.py,venue_models.py,exec_plan.py}, src/trader/adapters/paper/venue.py, src/trader/execution/protection.py, and tests/unit/{sim/test_venue_core.py,execution/test_venue_models.py,execution/test_plan.py,paper/test_venue.py,execution/test_protection.py,execution/test_liquidation_metadata.py,service/test_native_paper_fill_protection.py}. Existing Source b20 remains unchanged. Before product writes: preserve actual old codec bytes through ONE official frozen x86 diagnostic of new liquidation_metadata capture node (no Windows product import); then literal old VenuePosition/VenueResult/nested ReadObservation dump_python+dump_json controls absent and supplied metadata. Claim/sync before edits; same existing reviewer for integrated delta, static/full shared selector and meaningful changed x86 before any native. No native authorized. Current Root925 and released Core4e03 have identical five proposed product-path bytes; Core must contextually adopt Root integration carrier before implementation, preserving financial9615/controlledcrossc5af/guard71. No product source starts before baseline and concrete Root join head.\n\n')
current = ('- **Current P5 source:** Root carrier includes financial9615/C0bb30, controlledcrossc5af and actual71GREEN guard correctionf5fe/archive6694fc1f. Released separate Core4e03/prodb20 C0/014835ab now has actual saved-facts5aa RED1/29.90s/archivec2d19e08: FIRST builder E2_INVALID_PROTECTION_TRIGGER because a real fully collateralized1x long has no positive liquidation root; all5 saved-engine/position coordinates match. Plan3.180s/dispatch1.500s/result382ms before original deadline; fallback REJECTED400/-2010 inner cause unmeasured, then physical checkpoint deadline; earlier b20 READ timeout remains separate. Root approved explicit transient calculated NONE path with unchanged durable bytes and real unknown refusal; exact leases/baseline/source join below. No normal-cover/accepted safety-write or native acceptance yet. Public data source fully qualified/merged/deployed, six OS-FLOCK workers/new Binance/Bybit/ratio/Deribit records observed; full night history/DVOL coverage/monitor remain OPEN. DedicatedP5test3/P6test/P7test2 oneeach; currentP6join/fullgates/mutations/integratedreview/release/deploy/all18exitsOPEN.')
for repo, destination in ((root, 'HEAD:claude/p5-path-merge'), (coord, 'HEAD:main')):
    assert not guard.git(repo, 'status', '--porcelain')
    if repo == coord:
        guard.git(repo, 'fetch', 'origin', 'main')
        guard.git(repo, 'merge', '--ff-only', 'origin/main')
    head = guard.git(repo, 'rev-parse', 'HEAD')
    path = repo / 'docs/HANDOFF.md'
    text = path.read_text(encoding='utf-8')
    assert '**PROTECTION-KNOWN-NONE-TRANSIENT-20261124 / Root ACK' not in text
    lines = text.splitlines(keepends=True)
    index, = [i for i, line in enumerate(lines) if line.startswith('- **Current P5 source:**')]
    lines[index] = current + '\n'
    text = ''.join(lines).replace('# HANDOFF: current work\n\n', '# HANDOFF: current work\n\n' + decision, 1)
    prefix = '| P5-FILL-PROTECTION-20261124 |'
    lines = text.splitlines(keepends=True)
    matches = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(matches) <= 1
    if matches:
        lines[matches[0]] = ('| P5-FILL-PROTECTION-20261124 | Root Codex01a20925 / p5_waveb_core / win-naji | Actual5aa first E2_INVALID_PROTECTION_TRIGGER + matched saved1x collateral/no-positive-root facts, archivec2d19e08; emergencyREJECTED inner cause unknown, priorb20readTimeout separate. Root explicit transient-NONE producer/consumer design accepted with five-source/seven-test lease and mandatory old-codec byte compatibility. ONE baseline codec capture before product writes, currentRoot join/claim/sync, static/sharedPG/changed x86/same review; no native. Normal verified SL/TP/fullphase remainOPEN. |\n')
    path.write_text(''.join(lines), encoding='utf-8', newline='\n')
    commit.pipeline(repo, 'docs: approve measured no-liquidation protection correction', ['docs/HANDOFF.md'],
                    destination, guard.runner, expected_head=head)
    print(json.dumps(dict(repo=str(repo), head=guard.git(repo, 'rev-parse', 'HEAD'), status='CLAIM_PUSHED')))
