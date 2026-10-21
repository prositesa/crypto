"""Record actual bounded preview implementation and the pending full gate."""
import hashlib
import json
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
proof = here/'focused-root-audit.json'
assert hashlib.sha256(proof.read_bytes()).hexdigest()=='37201e7e110f0032ba5764b8d5d5897959837c74b7ad7d93da28e16c49c08c58'
assert hashlib.sha256((here/'independent-focused-review-01a15df5.json').read_bytes()).hexdigest()=='1a89de215b81e04e70550329ca2234cecaa97054212fe943fc2e57586214419e'
before = json.loads((here/'focused-before.json').read_text())
assert all(hashlib.sha256((root/p).read_bytes()).hexdigest()==h for p,h in before['pins'].items())
hf = root/'docs/HANDOFF.md'
text = hf.read_text(encoding='utf-8')
marker = '## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)'
entry = '''

- SAME R11 actual dry_run facade / focused GREEN / full gate NEXT, 2026-10-21
  Codex01a15df5/win-naji/main SAME chunk-B. Exact four-path claim ae24f5dd ordinarysync published BEFORE actual edits; separate clean HEAD==origin/preimage check retained. Actual engine c06ff8b2 is reviewed frozen50f7 plus ONLY Phase4/AR-P-04 module ownership docstring. Actual test 7f729a40 retains the original30 cases, fixes six test-only strict-typing/import-origin errors without changing their oracles, and adds8 meaningful optionalStageA association controls using the original StageA fixture and actual derive_inputs. Source custody/currentness is not claimed by these synthetic historical originals. New production facade performs no commits/IDs/clock/config/entry writes; minimal own reductions bypass full entry state/H1 reads, private original request/stamp/state/H1 cannot be donated through provider copies, actual root publications refuse, cancellation propagates. Outputs always dry and clear both executable approvals/reservation ID. This is only RiskEngine.dry_run; evaluate/recheck/feasibility are not delivered.
  Actual Linux R11-DRY-RUN/run-0001 GREEN:304 PASS (38 newtest +266 original architecture checks), zero failure/error/skip/deselection, Python3.14.8, pytest35.87s/RSS111920KiB. Root focused-root-audit.json 37201e7e and peer independent-focused-review-01a15df5.json 1a89de21 pin raw log/summary and all963 source bytes/pathset against BEFORE-launch e39f67cf, before documentation edits. Actual editable package imports are used, no cache-module preloader. Snapshot includes one additional ignored settings file whose bytes are not claimed. Actual4 Ruff/check-format/strictmypy PASS. Independent actual-source/adoption review v1 proves frozen-equivalence and the six type-only test fixes; v2 pins appended8-control test and confirms source/grant semantics. PHASE_4_GRANTS and its pin contain ONLY the actual RiskEngine SCOPE-LATER row; no stale Portfolio or new trade/network/credential grant. Original cache prototype infrastructure RED and original map REDs remain preserved; no threshold/ledger/skip/timeout waiver.
  Prior map component stays COMPLETE: whole Linux23866/leg, root b6157937+peer1154ef45, unchanged debt. Selective publication mapped-economics-selected-publication-v1.json proves all22 selected original source/HANDOFF/answers/SAME2 memories/raws/reviews byte-exact at mainae24f5dd/sync-state20513192. Ledger newline equivalence remains separate, not raw equality. NEXT commit actual4 plus this HANDOFF, ordinarysync, verify clean published HEAD separately, then capture fresh963 BEFORE-launch freeze and run ONE authoritative full gate R11-DRY-RUN (expected next run0002), defaulttools/BOTHlegs/unchangedledger. Inspect raw source/failures before docs changes. FullR11/native current FeeSource/effective18P/nonflataccount/durableorders+protection/Linuxvault/email delivery/economic evidence remain INCOMPLETE. Fee-native proposal remains cache-only and unadopted; no inferred exchange fee time/TTL or working-limit increase. No router/account/mail/LIVE action.
'''
assert text.count(marker)==1
text = text.replace(marker,marker+entry,1)
text = text.replace('  التالي واجهة المعاينة؛ بقية R11 والتنفيذ والتخزين الدائم والبريد ما زالت قيد العمل.',
                    '  نجح جزء المعاينة بـ304 فحوصات مركزة؛ بوابته الشاملة وبقية R11 ما زالت قيد العمل.',1)
lines = text.splitlines(keepends=True)
found=0
for i,line in enumerate(lines):
    if line.startswith('| P4 chunk B '):
        cols=line.split('|')
        cols[3]=' ACTIVE SAME R11. Actual bounded RiskEngine.dry_run source4 after claimae24 sync; no executable approval/writes. Linux focused304PASS=38preview+266arch, all963stable (root37201e7e), actual4statics/independent source clear. NEXT commit+ordinarysync, separate cleanpublished check/fresh963freeze, authoritative fullgate R11-DRY-RUN. Prior map23866/leg accepted and22selectedbytes published. FullRiskGate/native FeeSource/effective18P/nonflataccount/durability/Linuxvault/email delivery remain incomplete. '
        lines[i]='|'.join(cols)
        found+=1
assert found==1
hf.write_text(''.join(lines),encoding='utf-8',newline='\n')
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
note=memory/'project_ai-trader-desktop.md'
text=note.read_text(encoding='utf-8')
marker='CURRENT 2026-10-21 SAME R11/Codex01a15df5: mapped economics component COMPLETE.'
assert text.count(marker)==1
text=text.replace(marker,'''CURRENT 2026-10-21 SAME R11/Codex01a15df5: actual bounded read-only RiskEngine.dry_run source4 implemented after publishedclaim ae24f5dd. Linux R11-DRY-RUN/run0001 focused304PASS(38preview+266arch), zero fail/error/skip/deselect, root37201e7e proves963source exact vs BEFORE-launch e39f67cf. Actual4Ruff/checkformat/strictmypy PASS; peer adoptionv1/v2 clear. Sourceengine c06f; test7f72 includes eight optionalStageA historicalassociation controls with real original derive; no nativeauthority claim. Single actualRiskEngine grant only, Portfolio absent/ungranted. Six strict test-only static errors corrected without oracle change, rawprototypeINFRARED retained. NEXT commitactual4+HF, ordinarysync, separately cleanpublished check, fresh963freeze, ONE fullgate R11-DRY-RUN expectedrun0002; inspect raw/freeze before doc edits. FullRiskGate evaluate/recheck/feasibility/currentnativeFeeSource/effective18P/nonflataccount/durability/Linuxvault/emaildelivery/economicproof unfinished. Prior map whole23866/leg accepted; selective publication22/22exact at ae24f5dd/state20513192. Same checkout/main/Claude memory; no routine repeat checks or approval question; no account/mail/deploy/LIVE action.

HISTORICAL completed map checkpoint follows; newer CURRENT/HANDOFF wins:
'''+marker,1)
note.write_text(text,encoding='utf-8',newline='\n')
index=memory/'MEMORY.md'
text=index.read_text(encoding='utf-8')
old='; latest SAME R11 mapped economics 23,866/leg GREEN, preview four-path claim next (2026-10-21)'
new='; latest SAME R11 preview actual304 focused PASS/full gate next, map23,866/leg GREEN (2026-10-21)'
assert text.count(old)==1
index.write_text(text.replace(old,new,1),encoding='utf-8',newline='\n')
print('recorded actual bounded304, original static/infra failures, and pending full gate')
