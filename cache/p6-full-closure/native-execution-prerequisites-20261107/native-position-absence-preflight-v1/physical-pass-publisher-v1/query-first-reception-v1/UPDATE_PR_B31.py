import json
import subprocess
from pathlib import Path
Q=Path(__file__).parent
gh='C:/Program Files/GitHub CLI/gh.exe'
record=json.loads(subprocess.check_output([gh,'pr','view','156','--repo','prositesa/crypto','--json','body,headRefOid,isDraft,state']).decode('utf-8'))
assert record['headRefOid']=='b31a4cd2c6050544d2e6b5c681a8206f3afa4522'and record['isDraft']and record['state']=='OPEN'
body=record['body'];(Q/'PR_BODY_before_b31.md').write_text(body,encoding='utf-8')
body=body.replace('Current source: `d8628f1846e575566f3770a601e36cfd61bbf7f0`.','Current source: `b31a4cd2c6050544d2e6b5c681a8206f3afa4522`; current product supplier bytes remain exact `421305441`.')
body=body.replace('- For current `d8628f184`,','- For the binding checkpoint `d8628f184`,')
start=body.index('The next existing QUERY prerequisite run')
end=body.index('\n\nEvidence stays',start)
replacement='''The original QUERY prerequisite run `SOURCE-QUERY-FIRST-d8628` remains **RED: 1 failed, 0 passed**: the genuine Query receiver reached an unsupported `OMS_QUERY_ORDER_RECONCILED` ownership action. The supplier now authenticates that original closed five-field successor against its actual prior row, Writer/FULL/Audit owner, contiguous original dispatch evidence, physical fill rows and conditional original outboxes. It supports multiple fresh fills and zero-new-fill nonterminal updates without inventing an outbox. Existing action calls and economic/position/absence algorithms remain unchanged.

Supplier validation preserves all intermediate failures: `SOURCE-QUERY-SUP28-12b5` was **RED: 1 failed, 0 passed** at the new scalar codec; `SOURCE-QUERY-SUP28-42130` was **RED: 1 failed, 0 passed** at a new fixture enum expectation. Their measured source/fixture corrections are retained. On `f1b3ed814`, official `SOURCE-QUERY-SUP28-f1b3` is **GREEN: 28 passed, 0 failed, 0 skipped in 177.60 seconds**, with clean unchanged source/tool/plan inputs. These are four genuine producer paths, 23 rejection controls and the original five-positional-call ABI control. The independent integrated supplier review qualifies the whole product and old test module inverses and retains **OPEN1**: the 18 synthetic-successor controls need guard-specific causal assertions. The current test-only correction adds exact original errors and, for the two repeated-context-error sites, the actual original code object and order-audit sequence. Native verification of these changed 18 remains pending; the prior generic pass does not close that review finding.

The subsequent original Query pair `SOURCE-QUERY-PAIR-f1b3` is **RED: 1 failed, 0 passed in 14.74 seconds**. The partial positive completed the receipt/fill/duplicate joins, then its test abort observer attempted a bounded synchronous wait on its own Writer and correctly hit `BOUNDED_WRITER_CANNOT_WAIT_ON_ITSELF`. The current test-only repair reads the same actual connection directly inside the original Writer callback while keeping the bounded off-thread read and every original rollback, idempotence, restart and financial assertion. Current Ruff, formatting and strict mypy for both changed test modules pass. A fresh default pre-gate and the affected 18 controls plus both original positive parameter cases are pending. The earlier discarded-pass reception causal case remains **UNRUN** until the original positives pass. No earliest-reception product fix or cause is claimed.

Supplier evidence is in the existing canonical `query-first-reception-v1/` directory, including `ROOT_SUP_REVIEW.json`, `SUP4_ACTUAL.json`, `PAIR4_ACTUAL.json` and the whole-module inverse packet `ORACLE_ABORT_PROOF.json` SHA256 `dbf0dbf19f4bcb652c133c8466cc16ca99723ca71e987923001c471c5c3a0683`. The printed 159 affected-owner paths, hardening and required full/ARM acceptance remain open.'''
body=body[:start]+replacement+body[end:]
path=Q/'PR_BODY_b31.md';path.write_text(body,encoding='utf-8')
subprocess.run([gh,'pr','edit','156','--repo','prositesa/crypto','--body-file',str(path)],check=True)
print('Updated same DRAFT156 current exacthead/body; no code/head change')
