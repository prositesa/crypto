from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

Q = Path(__file__).parent
GH = 'C:/Program Files/GitHub CLI/gh.exe'
HEAD = '014b8459e9b384401fedcabf9b83794f8a7974c0'


def view() -> dict[str, object]:
    return json.loads(subprocess.check_output([GH, 'pr', 'view', '156', '--repo', 'prositesa/crypto', '--json', 'body,headRefOid,isDraft,state']).decode('utf-8'))


before = view()
assert before['headRefOid'] == HEAD and before['isDraft'] is True and before['state'] == 'OPEN'
(Q / 'PR_BODY_BEFORE_014B.json').write_text(json.dumps(before, indent=2) + '\n', encoding='utf-8')
body = '''Native reconciliation retains the actual Source read/pass, native census, Cover locks and original reducers through one Writer FULL, linked financial roots/audit/outbox, then physical COMMIT and loop installation/retirement. The existing five-field full-pass codec and PRIMARY/ALGO policies are preserved. PR134 and Root159 supply development dependencies; complete default-factory acceptance remains open.

Fresh B2 close authenticates current SYSTEM query/fill effects in the same first subsequent FULL, original reception separately, the retained Cover beforeimage and the composed final image. The original trade reducer runs once. Source publication uses one fixed ReconPublicationData schema with guarded original declarations and fresh fallback when metadata changes; every strict value/byte/hash/owner check and original 30-second publication budget still runs. This addresses the measured repeated schema-construction cost without caching values or validation results.

Preserved native ARM evidence qualifies 14 distinct cases across separate runs:

- Genuine PRIMARY -> Source -> SYSTEM -> B2 `[none]`: PASS1/CLEAN, ROOT-SOURCE-COST7F-ARM.
- Fixed-schema controls: PASS11 within the retained original physical/schema run.
- Original rollback and post-COMMIT cancellation controls: PASS2/CLEAN, ROOT-RECON-FAULT2-D916-ARM. The exact injected cause, retained quiescence failure, actual physical lease/receipt/root/completion and sticky observer debt are verified. All 100 original assertions remain, with 123 assertions after the test-only correction.

Product source remains 7f08ec0b0 and the qualified physical correction remains d916e8da6. Current head 014b8459e additionally appends one test for a real partial SYSTEM fill committed in an earlier financial FULL followed by a complete current flat packet with old and new fills. It reuses the original native producer/Source/Desk path and checks original fill identities, physical FULL sequence, financial lineage, original FSM/deadlines and retirement. The entire previous test module AST and all product source remain exact. Focused Ruff/format/mypy and current default pregate are GREEN (static159/CLEAN); the new test's independent source review is CLOSED0_SOURCE_ONLY. This new one-case functional scope is native UNRUN and changes no historical producer or permission.

Remaining acceptance includes the new prior-FULL causal case and its producer if required, sixteen Store B2 protocol controls, unknown STREAM reception boot, unresolved SYSTEM/ALGO effects, current affected integration/full gates, whole Source/default factory, verified main integration and required deployment/release. Phase5/6 remain open. Earlier native timeouts, original physical-oracle failures and diagnostic limitations stay preserved in the evidence.

Evidence: existing `.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1/`, including `HISTORICAL_CAUSAL_TEST_READY.json` and retained `b2wait/meaningful/leaf/remedy/` packets. HANDOFF carries the owner and exact next step; Root owns official native dispatch.
'''
body_path = Q / 'PR_HISTORICAL_PENDING_BODY.md'
body_path.write_text(body, encoding='utf-8', newline='\n')
subprocess.run([GH, 'pr', 'edit', '156', '--repo', 'prositesa/crypto', '--body-file', str(body_path)], check=True)
after = view()
assert after['headRefOid'] == HEAD and after['isDraft'] is True and after['state'] == 'OPEN'
assert after['body'].replace('\r\n', '\n') == body
result = {'head': HEAD, 'draft': True, 'state': 'OPEN', 'body_sha256': hashlib.sha256(body.encode('utf-8')).hexdigest(), 'source_or_HF_HEAD_changed': False}
(Q / 'PR_BODY_014B.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result, indent=2))
