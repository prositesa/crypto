from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
tree=root/'.claude/worktrees/codex-phase4-integration'
out=root/'.cache/continuation-20261024/phase4-acceptance-97e'
out.mkdir(exist_ok=True)
p=tree/'docs/HANDOFF.md';before=p.read_text(encoding='utf-8')
lines=before.splitlines(keepends=True);result=[];i=0;blocks=[]
while i<len(lines):
 if not lines[i].startswith('<<<<<<< '):result.append(lines[i]);i+=1;continue
 mid=next(j for j in range(i+1,len(lines)) if lines[j].rstrip('\n')=='=======')
 end=next(j for j in range(mid+1,len(lines)) if lines[j].startswith('>>>>>>> '))
 left=lines[i+1:mid];right=lines[mid+1:end]
 blocks.append({'left':len(left),'right':len(right)})
 if len(blocks)==1:
  assert len(left)==len(right)==1
  result.append('- 2026-10-24، اكتملت بوابتا الرابعة على المصدر97e وإحصاءات40خاصية ×10000نجاح. المراجعة النهائية والتقرير وتسجيل القبول ثم دمجPR9 هي الخطوة الحالية. الخامسة: IDs94ناجحة وتصحيحE0 وطفراته الخمس موثقة؛ السادسة:145و97و70نجاحًا محفوظًا وتحضيرattestdمجمّد. لا إعادة للأعمال المغلقة.\n')
 else:result.extend(right)
 i=end+1
assert blocks==[{'left':1,'right':1},{'left':0,'right':259},{'left':0,'right':1},{'left':1,'right':2}],blocks
after=''.join(result)
assert not any(x.startswith(('<<<<<<< ','=======','>>>>>>> ')) for x in after.splitlines())
block='''
- 2026-10-24, Codex01a16a93 ROOT / win-naji: final Phase4 native requirements TERMINAL GREEN.
  P4-CLOSE-V1 and P4-CLOSE-V2 authoritative unchangedgate both EXIT0 on source97e;
  eachleg33493PASS/5knownFAIL/3knowncollect/115knownskip, ledgerexact and findings[].
  RawV1f5a687e0710bd6422819ed6aa5cd0a1f05b0041e04e3a791d2707bf3ea9d0a1c;
  RawV256b6f71b97352c9503b2b9f268ebf8eca802849ec15e6a4493684ca050591433.
  Actual40unique properties x10000passing/0failing each:37new97e +3qualifiedR14 reused,
  seal2cafb852a5756aa98a5ba38eae93f69d740f89b8876670087435187a47ccf48f.
  ARM1102 historicalA70 applicability CLOSED by independent5a239c4c84240fe2f470d50e5fc09c7007a9f2ae5aa5f46d2673a78b024c91c0;
  H4original1031/source-bound7a64518b remainsCLOSED withoutcampaign replay ornewkillcredit.
  Ordinarymergecanonicalad9cf22be brings ONLYHANDOFF/readme4-6scope16lines; conflict4docblocks
  resolved retaining newclaims/oldPR9records, with all3rawpreimages preserved+hashed in cache.
  Finalreportcandidate written; finalindependentbatch+fiveBooleanAPI+expectedHEADready/merge
  are NEXT and have NOT happened at this checkpoint. All production/tests/locks/scripts remain
  exact97e; onlyHANDOFF/readme/report are metadata deltas, no new fullgate warranted.
'''
marker=next(x for x in after.splitlines() if x.startswith('## Now ('))+'\n'
after=after.replace(marker,marker+block,1)
for prefix,new in [
 ('| P4 actual property-count completion |','| P4 actual property-count completion | win-naji; Codex01a16a93 / handoff_audit; PR9 | CLOSED actual40x10000passing/0failing;37new97e+3qualifiedR14, seal2cafb852; no replay. |'),
 ('| Coherent phase4/venue integration review |','| Coherent phase4/venue integration review | win-naji; Codex01a16a93 ROOT; PR9 | Bothfinal97e gates ledger-exactGREEN and all40properties complete. Finalreport/evidencepeer/API then expectedHEADagentmergeNEXT; boundedwork reused. |')]:
 old=next(x for x in after.splitlines() if x.startswith(prefix));after=after.replace(old,new,1)
assert p.read_text(encoding='utf-8')==before
p.write_text(after,encoding='utf-8',newline='\n')
report=tree/'docs/evidence/phase-4/report.md';old=report.read_text(encoding='utf-8')
assert hashlib.sha256(report.read_bytes()).hexdigest()=='f440b72d20518280ed48ed3e9c02bfcafcc56c11cef38ec8df8f837a77182f90'
def replace_once(before,after):
 global old
 assert old.count(before)==1,before[:90]
 old=old.replace(before,after,1)
start=old.index('2026-10-24 verification checkpoint:')
end=old.index('## What is implemented')
old=old[:start]+'''2026-10-24 verified product and test source: `97e636807182ccfc19058232b848c98509e4faf6`,
1279 pinned files, archive SHA256 `6957b2f92d0960a31b8b7c155364e985c6fcc7364d8c865366160a7085d4e6b7`.
All 330 production files match repair checkpoint `6d8ed76a85e13ef929e2555a122c38b305b0094e`.
**Required native verification is complete; formal acceptance awaits the final evidence review.**
Both authoritative gates and all 40 properties have terminal results. Metadata publication changes
only HANDOFF, the recorded later user decision and this report; production, tests, locks and gate
scripts remain the tested bytes. This candidate does not turn a pending review into acceptance.

'''+old[end:]
replace_once('''The lead accepted the earlier DDD-source obligation closure in receipt `96821046...`;
its H4 gate/full-acceptance and whole-phase flags remain false. The new repair delta requires
qualified source applicability and the final integrated review, with no new mutation credit.''','''The original DDD-source receipts retain their historical flags. Final source applicability is
closed in `h4-execution/acceptance/source-bound-obligations-final-97e.json`, SHA256
`7a64518b99e48d14aadf35b97f63f62a1729914cb3883802af428122a4d96814`. It binds the accepted
payloads and unchanged oracles through the repair and property-grid delta, without a new campaign
or new execution/kill credit. Final combined evidence review precedes formal publication.''')
replace_once('''ARM64 passed **1102 cases on A70**; it remains historical source-bound evidence. Applicability
to the replay/R8/package repair delta is under review; this is not a fresh final-tree execution.''','''ARM64 passed **1102 cases on A70**, with zero failures/skips. Independent source applicability
to 97e is closed in `final-integrated-batch-review/dddaf3b505/arm64-applicability-97e/review.json`,
SHA256 `5a239c4c84240fe2f470d50e5fc09c7007a9f2ae5aa5f46d2673a78b024c91c0`.
Twelve of its 13 selected test files are byte-identical; the remaining mathematical oracle and
physical bounds are unchanged, with a denser price grid. Selected consumers do not execute the
new replay, flow-delegator or meter paths. This reuses the actual A70 ARM evidence; it claims no
fresh ARM execution or current expanded-grid draws on ARM.''')
replace_once('''The isolated catalog pass
does not resolve the old full-load cause; its dedicated retry-contract fixture is being separated
from end-to-end readiness, retaining the unpatched PAPER/SIM positive controls.''','''The isolated catalog pass
does not prove the old full-load cause. Source 97e separates the direct native retry contract
from full-command readiness; its **7 native cases passed** in 27.02 s, including unchanged
PAPER/SIM positive commands and full-command refusals. The contract fixture has an explicit
10 s test window; product deadlines, retry budgets and freshness rules remain unchanged.''')
replace_once('Run from the project root; public diagnostics require no API key:','''These are the official command interfaces used from the committed archive; public diagnostics
require no API key. Reuse the saved results while the qualified source is unchanged.''')
replace_once('--label P4-V1-FINAL','--label P4-CLOSE-V1')
replace_once('--label P4-V2-FINAL','--label P4-CLOSE-V2')
replace_once('C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- --hypothesis-profile=thorough --hypothesis-show-statistics tests/unit/risk/test_risk_math_properties.py tests/unit/risk/test_engine_limit_properties.py tests/unit/risk/test_engine_gate_properties.py\n','')
start=old.index('## Remaining formal exit evidence')
end=old.index('## Phase 5 handoff')
old=old[:start]+'''## Terminal verification and formal exit

`P4-CLOSE-V1` and `P4-CLOSE-V2` both finished **GREEN / exit 0** on the same immutable 97e
archive, using the unchanged authoritative gate. Each run's A and B legs recorded **33493
passes, 5 known failures, 3 known collection entries and 115 known skips**. The expected ledger
matched exactly with no new findings; GREEN does not mean those historical debts disappeared.
Their raw wrapper logs have SHA256
`f5a687e0710bd6422819ed6aa5cd0a1f05b0041e04e3a791d2707bf3ea9d0a1c` and
`56b6f71b97352c9503b2b9f268ebf8eca802849ec15e6a4493684ca050591433`.
Both used Python 3.14.8 on Linux x86_64. All 1279 source pins remained unchanged. The native
inner summary honestly reports HEAD unknown because a Git archive contains no .git; the outer
committed manifest and file hashes bind the results to 97e.

All **40 current properties** have actual terminal statistics of **10000 passing, 0 failing
examples each**: 22 math, 12 limits and 6 gates. The 37 new per-property processes used the
official pytest-B interface with `--hypothesis-profile=thorough --hypothesis-show-statistics`
and one exact node per process, retaining the existing timeout and every raw result. Three
prior R14 terminal proofs are reused through exact source/helper/fixture qualification.
Invalid generated trials remain recorded and are not counted as passing examples. This is
400000 recorded passing examples across 40 properties, not 40 new executions on one tree.
The final map is `thorough-A70-diagnosis/thorough40-final-evidence.json`, SHA256
`2cafb852a5756aa98a5ba38eae93f69d740f89b8876670087435187a47ccf48f`.

The older DDD-source final jobs both finished naturally RED, as requested: V1 leg A and V2
leg B each had 33439 passes and 22 failures; their other legs exited -9 without reports.
Measured RSS near 4 GiB does not establish a kill cause. Those jobs tested the older source.
The older A70 thorough process timed out at its unchanged 7200 s wall limit and contributes
no numeric sampling credit. These failures remain preserved rather than relabelled GREEN.

The final evidence review covers the source-bound mutation dispositions, scoped repair proofs,
ARM applicability, gate pair, actual property statistics and the existing INV-02/05/06/17 and
GUARD-FENCE obligations. No passed campaign is repeated for this publication.

The existing pure `evaluate_phase_exit(4, results)` API consumes exactly five boolean results:
`invariants_green`, `property_cases`, `regression_green`, `docs_updated`, `user_approval`.
Detailed counts and raw pins belong in `.cache/continuation-20261024/phase4-acceptance-97e/`;
numeric 10000 is not substituted for a boolean. The final `phase-exit.json` records the actual
API verdict after the independent review and report update. Existing user authorization covers
verified closure/publication and agent merging. This API writes no runtime database and grants
no LIVE unlock; the existing later-phase Store/Sys ownership remains unchanged.

'''+old[end:]
replace_once('''Evidence indexes: `.cache/continuation-20261024/phase4-report-proposal/final-delivery-claims.json`,
`gate-closure-A70/checkpoint13/receipt.json`, and the pinned `P4-REPAIR13-6D8` native results.
One combined final batch closes delivery after the actual exit evidence is complete;
the cancelled per-slice review blocking is not reintroduced. No future safe-box publisher,
router deployment, LIVE runtime or Phase 5 acceptance is claimed.''','''Evidence root: `.cache/continuation-20261024/`; the accepted source remains in ordinary Git and
ignored evidence travels through `sync-state`. The final acceptance directory binds the pair,
40-property map, independent reviews, report and literal phase-exit verdict. Earlier scoped
proofs, unsuccessful trials and checkpoint13 remain preserved under their original labels.
No future safe-box publisher, router deployment, LIVE runtime or Phase 5 acceptance is claimed.''')
report.write_text(old,encoding='utf-8',newline='\n')
manifest=json.loads((root/'.cache/continuation-20261024/linux-archives/P4-CLOSE-97E/manifest.json').read_text(encoding='utf-8'))
allowed={'docs/HANDOFF.md','docs/spec/readme-answers.md','docs/evidence/phase-4/report.md'}
for name,digest in manifest['files'].items():
 if name not in allowed:assert hashlib.sha256((tree/name).read_bytes()).hexdigest()==digest,name
subprocess.run(['git','-c','core.fsmonitor=false','add','--',*sorted(allowed)],cwd=tree,check=True)
assert subprocess.check_output(['git','-c','core.fsmonitor=false','diff','--name-only','--diff-filter=U'],cwd=tree,text=True).strip()==''
pins={name:hashlib.sha256((tree/name).read_bytes()).hexdigest() for name in sorted(allowed)}
with (out/'candidate-documents.json').open('x',encoding='utf-8') as f:json.dump({'report_sha256':pins['docs/evidence/phase-4/report.md'],'document_pins':pins,'other1276_entries_exact97e':True,'merge_conflicts_resolved':blocks,'formal_acceptance':False},f,indent=2)
print(json.dumps({'document_pins':pins,'phase_acceptance':False,'next':'independentfinalreview then literalphaseexit then commit/expectedheadmerge'}),flush=True)
