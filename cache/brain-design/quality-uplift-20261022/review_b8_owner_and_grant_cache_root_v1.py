"""Root design review and cache-only NEW5 prototype grant, never actual phase opening."""
import ast
import hashlib
import json
from pathlib import Path
H = Path(__file__).resolve().parent; ROOT = H.parents[2]
assert ROOT.name == 'CRYPTO'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
cp = H / 'actual-b8-owner-integration-contract-linux-01a16039-v1.json'
assert sha(cp) == '8c7e13c31b4745b9dd7d13479b058db679d329ddbe47e76d960ac98f1b8c73ab'
c = read(cp); assert len(c['source_preimage_pins']) == 35
for name, row in c['source_preimage_pins'].items(): assert sha(ROOT / name) == row['sha256'] and (ROOT / name).stat().st_size == row['bytes']
anchors = 0
for name, values in c['fresh_AST_anchors'].items():
 tree = ast.parse((ROOT / name).read_bytes())
 for label, a in values.items():
  matches = [n for n in ast.walk(tree) if getattr(n, 'lineno', None) == a['line'] and getattr(n, 'end_lineno', None) == a['end_line'] and hashlib.sha256(ast.dump(n, include_attributes=False).encode()).hexdigest() == a['ast_sha256']]
  assert len(matches) == 1, (name, label)
  anchors += 1
for name, row in c['accepted_basis_no_reexecution'].items():
 path = ROOT / name if name.startswith('.cache/') else H / name
 assert sha(path) == row['sha256']
paths = [row['path'] for row in c['minimum_future_source_scope']['NEW5']]
assert len(paths) == 5 and all(not (ROOT / name).exists() for name in paths)
review = H / 'actual-b8-owner-contract-root-review-v1.json'; assert not review.exists()
review.write_bytes((json.dumps({'status': 'ROOT_B8_OWNER_SOURCE_DESIGN_REVIEW_CLOSED_CACHE_PROTOTYPE_ONLY', 'contract_sha256': sha(cp), 'source35_and_basis7_raw_exact': True, 'AST_anchor_count': anchors, 'accepted_directions': ['Exact future trader.agent.brain child and AR-B-10 only; no L0 callback or diagnostic-ctl shortcut', 'Full pack canonical bytes embedded and text-pair binding differs from market hash; self-review-only change must alter offered prompt/frame', 'One attempt, held canonical context, bounded CALL_RESULT, original cancellation, truthful local attempt and no fabricated ABSTAIN', 'Core hashes prove offered bytes only; effective attestd/provider bytes and B6/B7/L8 original ownership remain prerequisites'], 'phase_order': 'Actual early package opening would need explicit engineering schedule reconciliation with original M84/M85 dependencies and actual gate; no such opening or waiver granted here.', 'journal_limit': 'No-result attempt needs original B7 schema/version/durable follow-up; fake test sink proves ordering only. Do not invent AiCallRecord/UTC/event fields.', 'implementation_choice': 'Cache prototype within existing authorized quality build; no new user product decision or routine permission needed.', 'actual_CFE_S01_B7_B8_READY_nativeUTC_financial_or_provider_activation': False}, indent=2) + '\n').encode())
grant = H / 'actual-b8-owner-cache5-root-grant-v1.json'; assert not grant.exists()
grant.write_bytes((json.dumps({
 'status': 'ROOT_CACHE_ONLY_NEW5_B8_PROMPT_AND_BOUNDARY_PROTOTYPE_SOURCE_STATIC_GRANT',
 'contract_sha256': sha(cp), 'root_design_review_sha256': sha(review),
 'candidate_directory': 'actual-b8-owner-cache5-v1', 'exact_NEW5': paths,
 'scope': [
  'Create only these five candidate files under private cache, with original necessary import closure raw exact. Actual main/source/HF/SAME2/architecture/plan files stay frozen during whole. No actual package creation or policy edits.',
  'prompts.py deterministic private plan factory uses original exact EvidencePack/Request/CallPolicy/canonical context. Same captured full pack is embedded using original pack_bytes semantics; market SHA remains original. Define prospective core-text-pair-v1 and per-text/fullpack/frame hashes separately. No invented account/project/news/lesson/currentness facts.',
  'Existing reviewed role cards remain supplied immutable versioned/hash-pinned inputs, no copied or rewritten card prose, no default model/provider/STRONG/readiness inference. Synthetic test text is labelled and does not claim active prompts.',
  'check.py one-attempt core owner over trusted explicit link/deadline/journal interfaces defined here, never callbacks in pure L0. Hold original canonical context/result validator and exact same outbound frame before external effects; no caller-donated validator, identity/error reason or recapture after callbacks.',
  'Use original B1 codec/types/caps and existing C9 limits as supplied configuration; no new timeout defaults, wire/record enums, retries, parser or risk rules. Preserve active BaseException identity through cleanup; ordinary refusals fresh fixed and release owned sensitive refs.',
  'Journal fake sink can observe BEGIN/local-refusal/real validated result facts and ordering. Do not implement durable schema/versioning or fabricate AI_CALL/CYCLE_SKIPPED/ABSTAIN/timestamps when no real result. If real AiCallRecord requires absent-owner fields, keep separate private CheckedCallFacts for future B7 construction instead of zero/derived UTC.',
  'NEW tests require original canonical positive roundtrip, selfreview-only same marketSHA but changed fullpack/prompt/frame, single exact bytes handoff, callback mutation, genuine response/parsing/NO_TRADE distinctions, refusal before begin/handoff, timeout/cancel/duplicate/late response, truthful journal order/failure and active control identity. No model/API/router/account calls.',
  'Source/static only: Ruff/format/strict private closure, whole original dependency byte conservation, original HYG/scope inspection with CFE-S01 expected nonclear package opening explicit. No source scanner relaxation or hidden alias to pass current package law. No product imports, pytest collection or functional execution until paired source/static review and separate root runtime release.'
 ],
 'deferred_outside_grant': ['Actual exact child/AR-B-10/scope/pyproject/ARCH/PLAN/ROADMAP opening', 'CALL_ATTEMPT durable B7 schema/version/replay', 'B6 runner/attestd/BR-AUTH/L8 real service/readiness/actual provider delivery', 'Full R11/phase acceptance/nativeUTC/source sufficiency/risk/admission/economics'],
 'extra_path_or_original_test_edits_require_root_scope_review_first': True}, indent=2) + '\n').encode())
print(json.dumps({'review_sha256': sha(review), 'grant_sha256': sha(grant), 'anchors': anchors, 'actual_opening': False}))
