import hashlib
import json
import subprocess
from pathlib import Path

root=Path('C:/Users/NSDAA/CRYPTO')
here=root/'.cache/p4-impl/R11/resume-20261019/stage-a-native-v1'
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
scope=json.loads((here/'claimed-source-preimages.json').read_bytes())
assert len(scope)==22 and all((root/p).is_file() for p in scope)
mapping=json.loads((here/'mapping-actual-result-v1.json').read_bytes())
assert mapping['all15TargetBytesHeldExactDuringFinalLinux']
assert mapping['finalLinux']['steps']['pytest-B']['report']['outcomes']=={'passed':3135}
native=[]
for number,passed in ((4,24),(5,1),(6,1)):
    path=root/f'.cache/linux-gate/R11-STAGE-A-NATIVE/run-{number:04d}'
    data=json.loads((path/'summary.json').read_bytes())
    outcomes=data['steps']['pytest-B']['report']['outcomes']
    assert outcomes.get('passed')==passed
    assert outcomes.get('failed',0)==(1 if number==4 else 0)
    assert data['steps']['pytest-B']['report']['deselected']==0
    native.append({'run':number,'outcomes':outcomes,'summarySha256':sha(path/'summary.json'),'logSha256':sha(path/'pytest-B.log')})
kernel=root/'.cache/linux-gate/R11-STAGE-A-MAPPED/run-0001'
assert json.loads((kernel/'summary.json').read_bytes())['steps']['pytest-B']['report']['outcomes']=={'passed':80}
all_files=subprocess.check_output(['git','-c','core.fsmonitor=false','ls-files','-co','--exclude-standard','-z'],cwd=root).decode().split('\0')
pins={p:sha(root/p) for p in sorted(set(all_files)) if p}
assert len(pins)==960
proof={'scope':'same native StageA source/coin-map integration, whole gate pending; not wholeR11/ENTRY','sourcePins':{p:pins[p] for p in scope},'all960BeforeDocumentation':pins,'mappingLinuxPassed':3135,'kernelLinuxPassed':80,'nativeUniqueCoverage':26,'nativeRuns':native,'originalNative51Methods':json.loads((here/'old-native-methods-exact-v1.json').read_bytes()),'oldMapperRED':{'failed':42,'passed':57},'oldNativeRED':{'run1':'13failed/1passed, fixture never watched beforehistory','run2':'diagnostic1failed same untracked cause','run4':'24passed/1fixture epoch mismatch beforeunitapproval'},'reusedEvidence':'Earlier R11 MarketHub38, USER-RISK-DISSENT/run8 whole gate23583/leg and oldwire epochs retained; whole current-source gate still required','noLimitLedgerOrTimeoutChange':True}
(here/'implementation-focused-root-proof-v1.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
hf=root/'docs/HANDOFF.md'; raw=hf.read_bytes(); text=raw.decode('utf-8')
begin=text.index('- SAME R11 native StageA + genuine CoinMap implementation CLAIM 2026-10-21')
end=text.index('\n\n- SAME R11 genuine MarketHub sibling controls COMPLETE',begin)
entry='''- SAME R11 native StageA/CoinMap IMPLEMENTED; final whole gate NEXT 2026-10-21
  Codex01a15d74/win-naji/main SAME claim75d065e4 committed/synced BEFORE exact22 source paths. Actual restored original MV2 puremapper plus four original class-C map.* values, original fixtures/support/tests, current defaults export/glossary; all225 previous configvalues ANDtypes unchanged, only4 planned additions. Original mapper Decimal abs-context defect proved42RED/57PASS then two copy_abs repairs; full Linux R11-COIN-MAP/run0002 GREEN3135PASS/0fail/skip/deselect. StageA optional instrument_references preserves original None behavior/fullgraph/hash (5old comparisons), one reference CoinSeries percoin/vol/scenario, own actual instrument ATR; full captured context retains copied associations. Linux R11-STAGE-A-MAPPED/run0001 GREEN80PASS/0fail/skip/deselect; all4 paths frozen. Mapper/kernel independent source/AST reviews CLOSED.
  Native acquisition lives in existing admin/ctl/market_source.py to preserve AR-P04; new risk/inputs.py contains historical originals/context association only. Public source.collect_stage_a(intent) uses same actual bundle/repository/MarketHub/SystemClock/config and genuine retained account+reservation keys. Original MV2 map built from owned Binance listings/current configured class-C values; no donated map/method/frame/time/authority flag or duplicated config. Fresh actual native CandleStore coverage/closed/facts observations, held original read functions, precise SOURCE/HANDLER/LISTING_READ/SERIES fences, original clock plan/three real brackets/closure stability and final exact Root/op revisions; statistics/calculation/copiers outside publication lock. Original51 native methods source EXACT; old risk helpers/None branch AST preserved. Native COIN-M->USD reference positive plus actual own-bar ATR, source/config/clock/financial races, actual listing/HANDLER closures and10 class/instance reader replacements covered.
  Actual native normal runs:run0004 24PASS/1fixtureFAIL; only its reservation fixture retimed via existing retimed_entry_case at genuine nativegenesis epoch, run0005 targeted1PASS. New isolated HANDLER actualstale-completion regression run0006 targeted1PASS.26unique native controls covered as union, NOT an invented single26GREEN. Originalrun0001 13FAIL/1PASS and diagnosticrun0002 retained: hub had not watched symbols before native HTTP history loading; fixed only by public hub.watch. No source limit/time/history/ledger waiver. Focused rootproof implementation-focused-root-proof-v1.json records current22/all960 before this docs epoch; all-source fullgate pending.
  Source returns historical data, not ENTRY/admission authority. Current native producer supports Binance PAPER/SIM; real nonflat account lifecycle, downstream multiplier exposure/sizing, full effective18P/FeeSource/engine/admission/durable orders/Linuxvault/e-mail delivery remain other R11/later obligations, not falsely implemented here. Existing real-money-first/mandatoryEMAIL/Linux-only decisions unchanged; no new launch steps, deployment, account, secret or mail action. Router still unreachable; code/state ordinarysync works. Exact next: commit actual22+thisHF, sync and verify clean HEAD==origin; capture fresh960 BEFORE-launch freeze in a separate successful toolcall, then ONE authoritative linux_gate.py gate --label R11-STAGE-A defaulttools+BOTHlegs with UNCHANGED debt ledger. No source/HF/memory/sync edits during gate; inspect actual raws/full source stability and peer review before bounded nativeStageA acceptance; preserve all REDs. Then same HF/shared memory finalcheckpoint+sync/selected publication. FullR11 remains ACTIVE.
'''
text=text[:begin]+entry+text[end:]
old='ACTIVE nativeStageA+CoinMap22path claimed2026-10-21 BEFOREcode;'
assert text.count(old)==1
text=text.replace(old,'ACTIVE nativeStageA+CoinMap22path IMPLEMENTED/3135mapper+80kernel+26uniqueNative focusedPASS; finalWHOLEgate pending;',1)
hf.write_bytes(text.encode('utf-8'))
note='''CURRENT 2026-10-21 SAME R11/Codex01a15d74: native StageA+originalCoinMap22paths IMPLEMENTED at claim75d BEFOREcode/sync. Linux map3135PASS, kernel80PASS, native26unique covered24+1+1 after fixture-only repairs (originalRED retained); strict statics/reviewsclear. All225 oldconfigvalues/types unchanged,4originalMAPclassC added. True native samebundle/SystemClock/HTTP/CandleStore/actualconfig/currentRoot, heldreads+sourceclosures, onecoin/referencevol and owninstrumentATR, optional oldAPI graph/hash exact. FinalWHOLE R11-STAGE-A gate stillPENDING; do not claim fullphase/ENTRY or overwrite known ledger. Native snapshot historical only; nonflataccount producer/downstream multiplier economics/FeeSource/fullengine/durability/vault/email remain debts. Read newest HF and implementation-focused-root-proof-v1.json; next cleancommit+sync, separate960BEFOREfreeze, onefullLinuxgate, raw/sourceidentity verification, finalHF/memory/sync. SAME memory paths only.

'''
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
for name in ('MEMORY.md','project_ai-trader-desktop.md'):
    p=memory/name; before=p.read_bytes(); s=before.decode('utf-8')
    marker='CURRENT 2026-10-21 Codex01a15d74/win-naji SAME R11:'
    assert marker in s and note not in s
    p.write_bytes(s.replace(marker,note+marker,1).encode('utf-8'))
print(json.dumps({'all960Pinned':True,'claimedPaths':22,'focused':{'map':3135,'kernel':80,'nativeUnique':26},'wholeGatePending':True}))
