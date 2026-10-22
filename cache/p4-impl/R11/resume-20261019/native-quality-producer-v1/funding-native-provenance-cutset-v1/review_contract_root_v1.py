"""Source-only pre-grant design review; no product import or runtime exploit claim."""
import ast
import hashlib
import json
from pathlib import Path
H = Path(__file__).resolve().parent; ROOT = H.parents[5]
assert ROOT.name == 'CRYPTO'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
cp = H / 'contract-worker-v1.json'
assert sha(cp) == 'f5f32290b9f250e9a8badfac25a210565c100ce46fbbd613184e2bf5758debc5'
c = read(cp)
for name, digest in c['basis'].items(): assert sha(ROOT / name) == digest
count = 0
for name, row in c['preimage_pins'].items():
    assert sha(ROOT / name) == sha(ROOT / row['preserved_at']) == row['sha256']
    assert (ROOT / name).stat().st_size == row['bytes']
    tree = ast.parse((ROOT / name).read_bytes())
    for label, anchor in c['ast_anchors'][name].items():
        matches = [n for n in ast.walk(tree) if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.lineno == anchor['line'] and n.end_lineno == anchor['end_line']]
        assert len(matches) == 1, (name, label)
        assert hashlib.sha256(ast.dump(matches[0], include_attributes=False).encode()).hexdigest() == anchor['ast_sha256']
        count += 1
assert count == 76 and len(c['preimage_pins']) == 15 and len(c['exact_proposed_production_scope']) == 16
stdlib = c['local_stdlib_support']
assert sha(ROOT / stdlib['preserved_copy']) == stdlib['sha256']
out = H / 'contract-pregrant-root-review-v1.json'; assert not out.exists()
result = {
    'status': 'ROOT_SOURCE_DESIGN_REVIEW_CLOSED_REFINEMENT_BEFORE_IMPLEMENTATION_GRANT',
    'contract_sha256': sha(cp), 'original15_preserved15_raw_exact': True, 'AST_anchors76_exact': True,
    'local_stdlib_copy_exact_not_Linux_runtime_proof': True,
    'accepted_design_directions': [
        'Explicit native-only shared original algorithms and direct factory/wiring/Bundle/Source handoff; no DTO or runtime type capability',
        'Defining-source birth before first caller, original actual raw storage, every protected child held across await/worker/callback, lazy HTTPX kept optional',
        'STD response_class/begin/_read_status and Job abort/write/finally are inside the cutset; source-only discovery does not claim runtime proof',
        'Complete actual response keeps418/429/header/budget effects; late metadata failure never masquerades as NOT_SENT/refundable RequestRefusedError',
        'Same existing Clock operation/identity, one collector end read/Kbody, Kpage only after parse; no UTC/current/risk/publication authority'],
    'pregrant_findings': [{
        'id': 'NCR-G01',
        'severity': 'REQUIRED_SOURCE_CUTSET_DETAIL',
        'location': 'src/trader_domain/clock.py:SystemClock.monotonic_ns lines107-109 and equivalent application-global helpers',
        'finding': 'Holding original unbound method still executes mutable application-module globals. The original method evaluates global time then its monotonic_ns attribute when called. Rebinding trader_domain.clock.time during an allowed await changes that dispatch without replacing SystemClock method or rewriting stdlib/C internals. Current broad prose does not yet state exact held/check roots for this edge.',
        'required': 'Add source-linked per-protected-function inventory of application global/closure dependencies, exact defining-origin reference and validation/held invocation before the next callback-free segment. Explicitly cover Clock module time alias and underlying original host builtin (or a lawful same original operation inside the Clock owner); no new source/probe or blanket exclusion of ordinary application-global replacement.'}, {
        'id': 'NCR-C02',
        'severity': 'PRE_IMPLEMENTATION_PROOF_OBLIGATION',
        'finding': 'The20-path shared-context design is a useful proposed bound, not yet an executable cutset. Birth expressions, per-event Clock reads and safe complete-response consequences need concrete source forms before a large candidate is authorized.',
        'required': 'Provide a finite boundary table: protected next callable/global/storage, held origin, check/hold point, possible callback, error/sent/refund effect, cleanup owner and meaningful late-boundary test oracle. Show proposed defining metadata expressions can obey original HYG/import rules, with no exemptions.'}],
    'implementation_or_runtime_grant': False,
    'actual_native_acquisition_KCF01_status': 'UNRESOLVED_UNQUALIFIED',
    'performed': 'Only original local source/AST/hash reads and this cache review; no offered imports/collection/test/container/router/accounts/source/HF/SAME2 edits.',
    'next': 'Refine contract/global dependency cutset after current selected publication audit; root plus different peer review before any exact cache20 candidate grant. Current actual whole proceeds independently.'}
out.write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'review_sha256': sha(out), 'anchors': count, 'implementation_granted': False}))
