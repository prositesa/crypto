"""Record reviewed preview acceptance and exact SAME R11 fee scope before code."""
import hashlib
import json
from pathlib import Path

root=Path('C:/Users/NSDAA/CRYPTO')
here=Path(__file__).resolve().parent
preview=here.parent/'dry-run-v1'
gate=root/'.cache/linux-gate/R11-DRY-RUN/run-0002'
summary=json.loads((gate/'summary.json').read_text())
assert summary['verdict']=='GREEN' and not summary['findings']
assert all(v=={'collect':3,'failed':5,'passed':23904,'skipped':115} for v in summary['counts'].values())
freeze=json.loads((preview/'fullgate-before.json').read_text())
assert summary['head']==freeze['head']=='b9cfb94305854b3e3137b505a2b6f4b2ac2b3e99'
assert all(hashlib.sha256((root/p).read_bytes()).hexdigest()==s for p,s in freeze['pins'].items())
# The root runs this only after both complete raw/source auditors have returned CLEAR.
root_audit=preview/'full-gate-root-audit.json'
peer_audit=preview/'independent-fullgate-review-01a15df5.json'
assert root_audit.is_file() and peer_audit.is_file()
assert hashlib.sha256(root_audit.read_bytes()).hexdigest()=='1b4f8a765517cee28779de67079a59c75cadd211b26af44523b9f809eeac3d1d'
assert hashlib.sha256(peer_audit.read_bytes()).hexdigest()=='c59cebb857bb40eda589bc5ed79be417c15dcd4596525351ce61d8b66d51eedf'
paths=(
    'src/trader_domain/paper_config.py',
    'src/trader_domain/risk_evaluate.py',
    'src/trader_domain/risk_verify.py',
    'src/trader_domain/risk_replay.py',
    'src/trader/risk/paper_config.py',
    'src/trader/risk/memory_store.py',
    'src/trader/admin/ctl/virtual_account.py',
    'tests/unit/risk/test_paper_fee_model.py',
    'tests/unit/ctl/test_paper_fee_wiring.py',
    'tests/unit/risk/test_owned_account_source.py',
    'tests/unit/ctl/test_stage_a_wiring.py',
)
receipt=here/'actual-elevenpath-claim-before-code.json'
assert not receipt.exists()
preimages={}
for relative in paths:
    path=root/relative
    preimages[relative]=hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
    if path.exists():
        backup=here/'tracked-preimages'/relative
        backup.parent.mkdir(parents=True,exist_ok=True)
        assert not backup.exists()
        backup.write_bytes(path.read_bytes())
receipt.write_text(json.dumps({'schema':'same-r11-exact-fee-before-code-claim-v1','paths':preimages,
                              'previewRootAudit':hashlib.sha256(root_audit.read_bytes()).hexdigest(),
                              'previewPeerAudit':hashlib.sha256(peer_audit.read_bytes()).hexdigest(),
                              'same_task':True,'code_adopted':False},indent=2)+'\n')
hf=root/'docs/HANDOFF.md'
text=hf.read_text(encoding='utf-8')
marker='## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)'
entry='''

- SAME R11 dry_run component COMPLETE / native model-fee eleven-path CLAIM, 2026-10-21
  Codex01a15df5/win-naji/main SAME chunk-B/original checkout/shared Claude memory. Published implementation b9cfb943 passed authoritative R11-DRY-RUN/run-0002: GREEN,23,904 PASS/EACH unfiltered leg,zero deselected,unchanged5failed/3collect/115skip perleg+6mypy. Root full-gate-root-audit.json and independent-fullgate-review-01a15df5.json in dry-run-v1 pin complete raws/fingerprints and all963 source bytes against actual BEFORE-launch e0effcd2, before this documentation update. Actual304 focused and independent source/adoption v1/v2 remain accepted, original cache INFRA RED and map REDs preserved. This completes only the read-only dry_run facade; full RiskGate evaluate/recheck/feasibility and full R11 remain unfinished.
  BEFORE-CODE extend SAME claim by exactly ELEVEN paths: domain paper_config.py/risk_evaluate.py/risk_verify.py/risk_replay.py; application risk/paper_config.py/risk/memory_store.py and admin/ctl/virtual_account.py; NEW tests/unit/risk/test_paper_fee_model.py and tests/unit/ctl/test_paper_fee_wiring.py; existing tests/unit/risk/test_owned_account_source.py and tests/unit/ctl/test_stage_a_wiring.py. Exact before-code hashes and original existing bytes are in fee-model-v1/actual-elevenpath-claim-before-code.json and tracked-preimages/. Root owns actual source edits after claim commit+ordinarysync; peers prepare/review cache only. No other source scope is granted by this claim.
  Engineering contract: explicit existing PAPER/SIM PaperFeeSelection plus original local activation T declares an unchanged configured MODEL until actual native config closes; no invented fee age, exchange observation or favorable currentness flag. Legacy pair-absent math and fee_max_age_ns=None closure stay exact. Initial model table cannot mix numeric observation age or other rates/T. FeeRates/RiskInputs and all20 frozen v1 AST definitions stay unchanged; a single optional outer _PayloadV2 model object (excluded when None) and complete context.evaluation_policy() carry new semantics, inner policy remains explicit legacy projection. V1 is unsupported for new model semantics and grants no new positive native authority. Every NOVEL executable PAPER/SIM increase on any actual virtual leaf (pending/owned) requires the explicit matching model AND actual same-book fixed owner/_ConfigActive through original whole-root CAS; generic virtual=None cannot donate a model. No legacy fallback after closure; entry and widening protection included. Exact duplicates first, valid own reductions and rejected audit remain independent. Native source uses existing original association without rerunning ended loader/clock/network or refreshing T. Rate1 config/history stays valid but cannot create FeeRates; no clamping/limit change. Fixed descriptor/slot machinery is reused off-lock and bounded final identity checks contain no history traversal/hash/copy. Arbitrary mutation of private history rows without tuple replacement during off-lock-to-CAS window is outside this finite proof; public views are deep copies.
  Original PRE-fee baseline is immutable: fee-model-v1/original-compat-b9cfb943 has8contexts/68 exact policy/input/FeeRates/answer/v1/v2/record files, manifest43d5c527 and independent baseline e07c594b; all963 source bytes held before/after. This is actual original Windows development capture, not new-code self-roundtrip or Linux acceptance. New tracked tests must not depend on ignored cache; use a separate after-adoption helper for exact old-byte comparison. Generic genesis-only positive fixture must become honest missing-config negative and retain its complete no-double-debit financial oracle in a genuine configured-factory counterpart; StageA positive reservation must source selection/T/fees from actual same owner and rebuild evaluate/verify/context/H1. Never restamp actual account/fee/frame facts. Real nonflat owned protection producer does not yet exist; pure protection math coverage cannot claim native positive protection lifecycle.
  NEXT commit+ordinarysync this exact claim, review frozen cache domain/app/test candidates and source guard rows, adopt only reviewed deltas, actual statics/original68byte comparison/meaningful focused Linux and final full gate at a clean published freeze. Preserve original v1 candidates/static errors and corrected review hypotheses. Source candidate validation is not acceptance until actually adopted/tested; no fullR11/native18P/nonflataccount/durableorders+protection/Linuxvault/email delivery/economic proof. No router/account/mail/LIVE action.
'''
assert text.count(marker)==1
text=text.replace(marker,marker+entry,1)
text=text.replace('  نجح 23,866 اختبارًا في كل مسار، والديون المعروفة بقيت كما هي بلا إخفاق جديد.',
                  '  نجح 23,904 اختبارًا في كل مسار، والديون المعروفة بقيت كما هي بلا إخفاق جديد.',1)
text=text.replace('  نجح جزء المعاينة بـ304 فحوصات مركزة؛ بوابته الشاملة وبقية R11 ما زالت قيد العمل.',
                  '  اكتمل جزء المعاينة ببوابته الشاملة؛ ربط الرسوم وبقية R11 ما زال قيد العمل.',1)
lines=text.splitlines(keepends=True)
found=0
for i,line in enumerate(lines):
    if line.startswith('| P4 chunk B '):
        cols=line.split('|')
        cols[3]=' ACTIVE SAME R11. Read-only dry_run component COMPLETE wholeLinux23904/leg; unchanged debt and all963 held, root/peer fullrawaudit clear. NEXT exact11path native model-fee scope CLAIMED BEFORE CODE (7production,2newtest,2existingtest). Commit+sync claim then review/adopt cached candidates, old68bytes comparison+focusedLinux+finalgate. All20 V1 AST unchanged; current native model association required for any virtual-leaf positive, no closure fallback. FullRiskGate/18P/nonflataccount/durability/Linuxvault/email delivery incomplete. '
        lines[i]='|'.join(cols)
        found+=1
assert found==1
hf.write_text(''.join(lines),encoding='utf-8',newline='\n')
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
note=memory/'project_ai-trader-desktop.md'
text=note.read_text(encoding='utf-8')
marker2='CURRENT 2026-10-21 SAME R11/Codex01a15df5: actual bounded read-only RiskEngine.dry_run'
assert text.count(marker2)==1
new='''CURRENT 2026-10-21 SAME R11/Codex01a15df5: dry_run component COMPLETE, authoritative R11-DRY-RUN/run0002 at b9cfb943 GREEN23904PASS/EACHleg/0deselected, unchanged5failed/3collect/115skip+6mypy ledger. Root/peer fullraw/fingerprint/source audit dry-run-v1 confirms963 exact against BEFORE-launch e0effcd2;304focused/root37201/peer1a89/sourcev2 reused. SAME next11path fee scope claimed BEFORE CODE in newest HANDOFF; commit+sync required before actual adoption. Engineering local PAPERSIM modelconstantuntilactualconfigclose, originalT notexchangeobservation/no inventedTTL; explicitselection/T, outerV2optionalobject/fullpolicyhelper, ALL20frozenV1 exact. Every actualvirtual-leaf novelpositive requiresactualConfigActive model/owner throughwholeRootCAS, no closedsourcelegacyfallback; duplicates/minimalreductions/rejected independent. Original8context68bytebaseline43d5+peere07 immutable; separate afteradoption comparison, no .cache testdependency. Source/test candidates cache-only until actualreview/adoption/statics/Linux/fullgate. Genericgenesispositive migrates to missingconfignegative+genuineconfiguredfinancialoracle; no fabricatednonflatnativeprotection claim. FullRiskGate/effective18P/nonflataccount/durableorders+protection/Linuxvault/emaildelivery/economic evidence incomplete; no deploy/account/mail/LIVE action. Same original checkout/main/Claude memory, user continueuntilusage, no routine permission stops.

HISTORICAL preview focused checkpoint follows; newer CURRENT/HANDOFF wins:
'''
note.write_text(text.replace(marker2,new+marker2,1),encoding='utf-8',newline='\n')
index=memory/'MEMORY.md'
text=index.read_text(encoding='utf-8')
old='; latest SAME R11 preview actual304 focused PASS/full gate next, map23,866/leg GREEN (2026-10-21)'
new='; latest SAME R11 dry_run23,904/leg GREEN, native model-fee11path claim next (2026-10-21)'
assert text.count(old)==1
index.write_text(text.replace(old,new,1),encoding='utf-8',newline='\n')
print(json.dumps({'same_claim':True,'paths':len(paths),'previewGate':'23904/leg GREEN','claim':str(receipt)}))
