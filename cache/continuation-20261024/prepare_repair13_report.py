from pathlib import Path
import hashlib
import json
root=Path('C:/Users/NSDAA/CRYPTO')
base=root/'.cache/continuation-20261024/phase4-report-proposal'
p=base/'final-delivery-draft.md'
assert hashlib.sha256(p.read_bytes()).hexdigest()=='5ca194d222002bf26c587ce34ce79d583ba0b6b77ebe470bced52d5fe7b1551f'
old=p.read_text(encoding='utf-8')
new=old.replace('2026-10-24 final delivery draft: frozen source `dddaf3b50576d68acd9c160b73c90c92e42835b2`,\n1278 files, manifest `3a0e759ca4216fdabd94b5f36f4d25c686b3275f38448981c6934e0450e0f783`.','2026-10-24 verification checkpoint: repaired product source `6d8ed76a85e13ef929e2555a122c38b305b0094e`,\n1279 pinned files, archive SHA256 `5c89faab9da2119df82fe499ca7c4b1e523ea04d7b76d9bd4228ce3fe84cc1b8`.')
new=new.replace('The lead accepted this final-source obligation closure in receipt `96821046...`;\nits H4 gate/full-acceptance and whole-phase flags remain false pending final exit evidence.','The lead accepted the earlier DDD-source obligation closure in receipt `96821046...`;\nits H4 gate/full-acceptance and whole-phase flags remain false. The new repair delta requires\nqualified source applicability and the final integrated review, with no new mutation credit.')
new=new.replace('ARM64 passed **1102 cases on A70**; reuse is explicitly bound to unchanged financial/guard\nsources and the reviewed clock/meter delta, not relabelled as a fresh final-tree execution.','ARM64 passed **1102 cases on A70**; it remains historical source-bound evidence. Applicability\nto the replay/R8/package repair delta is under review; this is not a fresh final-tree execution.\n\nThe A70 whole gate finished RED with 33429 passes and 22 failures per leg: five retained\nfailures and 17 new distinct failures. The scoped repairs now pass **76 native Linux cases**:\n53 replay/schema/import controls, 18 R8/scanner/native-flow controls, four package/MANIFEST\ncontrols and one catalog case. All 1279 source pins remained unchanged. The replay producer\nnow preserves both independently optional typed settlement-policy operands in V2; unsupported\nconfigured V1 captures refuse explicitly, while literal legacy V1/V2 bytes remain exact.\nR8 owns the pre-flow ledger update without changing working limits. The isolated catalog pass\ndoes not resolve the old full-load cause; its dedicated retry-contract fixture is being separated\nfrom end-to-end readiness, retaining the unpatched PAPER/SIM positive controls.')
before='''At this checkpoint, `P4-V1-FINAL`, `P4-V2-FINAL` and the final thorough run have no adopted
terminal result in this report. V requires two authoritative gates on one coherent frozen
tree and actual statistics for **40 current properties** (22 math, 12 limits, 6 gates),
10,000 passing examples each. Earlier thorough/ARM evidence keeps its original source labels.
The combined final source/evidence review has no source issues or unresolved original
mutation rows; its formal batch close, current report and phase-exit publication await the
required gate/statistics outcomes, including INV-02/05/06/17 and GUARD-FENCE evidence.'''
after='''The older DDD-source `P4-V2-FINAL` finished RED: leg B had 33439 passes and 22 failures,
including the same 17 new findings; leg A exited -9 without a report. Its measured maximum
RSS was about 4 GiB, but no memory-kill cause is proven. `P4-V1-FINAL` is still running and
is left to finish naturally, as the user requested. Neither job tests the new repaired source.
The A70 thorough process hit the unchanged 7200 s wall timeout and exited 3; no terminal
per-property statistics survived. Its progress dots earn no 10000-example credit.

V still requires two authoritative gates on one coherent accepted tree and actual statistics
for **40 current properties** (22 math, 12 limits, 6 gates), 10000 passing examples each.
The three earlier terminal R14 proofs may be reused only with exact source applicability.
Two new KR12 price grids had fewer than 10000 possible tuples; their claimed repair refines
price resolution within the same bounds and preserves every oracle. Remaining runs will save
actual statistics per completed case, using the existing timeout. The affected source/evidence
review is reopened by the real whole-gate findings. Final integrated closure, report and formal
phase-exit publication await all required results, including INV-02/05/06/17 and GUARD-FENCE.'''
assert before in new
new=new.replace(before,after)
new=new.replace('Evidence index: `.cache/continuation-20261024/phase4-report-proposal/final-delivery-claims.json`.','Evidence indexes: `.cache/continuation-20261024/phase4-report-proposal/final-delivery-claims.json`,\n`gate-closure-A70/checkpoint13/receipt.json`, and the pinned `P4-REPAIR13-6D8` native results.')
for start,end in [('## Limit label and shipped values','## Ceiling authority and bounded proof'),('## Phase 5 handoff','Evidence index')]:
 assert old[old.index(start):old.index(end,old.index(start))]==new[new.index(start):new.index(end, new.index(start))]
out=base/'repair13-open-draft.md'
with out.open('x',encoding='utf-8',newline='\n') as f:f.write(new)
print(json.dumps({'draft':str(out),'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'phase':'OPEN','adopted':False,'limits_and_h5_exact':True}),flush=True)
