"""Authorize the exact measured two-kind metadata cofactor, with original validators intact."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1/stack-location-v1/output-preserve-v1/DIAG-PAPER-STACK0EAC-ARM-A'
Q=Path('//?/' + Q.as_posix())
p=Q/'UID_P5_MINIMAL_COPY_REPAIR_PROPOSAL.json'
assert hashlib.sha256(p.read_bytes()).hexdigest()=='77da11c20e300326fc026c083f66108957b914ddf34789a70d0a2e10c51852b1'
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
hf=R/'docs/HANDOFF.md'
s=hf.read_text(encoding='utf-8')
marker='## Now (current entries only)\n\n'
assert s.count(marker)==1
entry=f'ANSWER {stamp} RELEASED TO UID P5 SOURCE: ACCEPT finiteproposal77da11c2 asSOURCElease ONLY, no sufficient/solecause/performanceclaim. SAMEqualitybranch0eac authorW; exact src/trader_domain/market_source.py +existing tests/unit/risk/test_market_source_quality_copy.py +branchAGENTS/HF. Explicitnarrowexception old_checked_fields body: selectONLY defining-originalOwnedInstrument/OwnedSchedule beforegetters usingfixeddefining-issued immutable(field,hint) tuple, withfreshfullclass/MRO/namespaces/slots/annotations/virtualannotator/Field/functionCode/globals/closures/defaults ANDactualconsumedannotation globals+builtin-name currentness BEFOREanyfieldgetter. ThisisGUARDEDschema reuse, never uncheckedcache/result/value/permissionregistry. Dispatchagainstcaptured originals, notmutableconsumeraliases; missing/alteredhelper ref/code/closure/defaults orannotationoperands mustrefuse, neverfallthroughgeneric fortwooriginalkinds. Original_typed EVERYvalue/nestedcopy/strictterminalctors stillrun; generic_clone/unknownkindfallback/quality6+oldcopyprepare/Storeindependentcodec/money/Clock/deadline/Root/CAS/61peers/masks/asserts held. Completionorder mustbeproved fromactualmodulecalls; no bootstrapREADYflag/taintedinitialcapture. Existing71testAST/payload/oracles literalheld +newdonor0/metadata/annotationglobal+builtinhelper-damage/restoration/detachment/malformednested/refusal/current-owner controls; real hint-call-reduction observation without replacingfencedhelper. Conditionaltest_order_records PAGEliteral leaseONLYifactual7compileguard requires, sameasserts/helperbodies held. ClaimbranchBEFOREedit/rule/statics/inverse/freezeONLY; no actualtests/PG/nativebyUID. Rootreviews+qualifiescontrols thenoriginalcostOFFfinancialcase; no whole/intermediategate, no investor/usercapital question. OffloopborrowedRetainedJob/Writer explicitlyREJECTED byactualownershipcontract, no newworker.\n\n'
s=s.replace(marker,marker+entry,1)
lines=s.splitlines()
prefix='| P5 current PAPER consumer integration |'
idx=[i for i,v in enumerate(lines) if v.startswith(prefix)]
assert len(idx)==1
lines[idx[0]]=prefix+' UID exacttwo-kindSource repair / Root review+native / win-naji | Actualobserver0eac1FAIL1ERRORcf055/CLEAN/complete+removed;10mainobservations/overflowUNKNOWN1110 identify synchronousmetadata/hints/copy locations, cause notexclusive/noP4PRIMARYfill. Sourcelease77da checked_fields TWOdefiningOwnedctors only guardedissued(field,hint) reuse/freshcurrentness+alloriginaltyped/nestedvalidation/Storeindependentcopies intact; no worker/cacheauthority/budget/61peer changes. Existing71held+new controls/static/freeze first, originalcase next afteractualqualification; E11soleP6transferowner. |'
hf.write_text('\n'.join(lines)+'\n',encoding='utf-8')
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
g=['git','-c','core.fsmonitor=false']
for args in [['add','docs/HANDOFF.md'],['commit','-m','Claim precise witnessed metadata repair on the native PAPER path'],['push','origin','main']]:
    subprocess.run(g+args,cwd=R,env=env,check=True)
