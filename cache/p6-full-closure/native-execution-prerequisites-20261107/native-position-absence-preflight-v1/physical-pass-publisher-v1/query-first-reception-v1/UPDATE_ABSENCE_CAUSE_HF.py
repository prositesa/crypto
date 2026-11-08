from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime'
p = WT / 'docs/HANDOFF.md'
lines = p.read_text(encoding='utf-8').splitlines()
now = ('SOURCE156 CURRENT / ABSENCE6_ORIGINAL_CONSUMER_CAUSE_MEASURED_REMEDY_PENDING. recon_takeover / Root01a187fc / win-naji SAME156 product536 held. Exactclean965/currentdefaultPG27996 GREEN STATIC159 and helper98a2 held; Rootresource release afterUID10 led official SOURCE-ABSENCE6B-96538 CLEANRED1FAIL0PASS3.39s positiveoffsetFIRST/-x, other5UNRUN. Actualoriginal owned Clock corrected>raw/type assertions, strictpairedLIVEinsert/proof.body/physicalbeforeCAS reached IntentRepository.position_absence_pending execution1121-1122: rawhostnow comparison incorrectlyrefused genuinecorrectedcut with OWNERSHIP_POSITION_ABSENCE_FUTURE_CLOCK_REFUSED. Actualconsumer cause packet ABSENCE_CAUSE e278fd48 saved; this is nativeStore/ownedClock +syntheticserver/proofDATA, NOTSourcepass/RootREADY/financial/LIVEauthority. Earlier915RED1/0/2.97 ROW_AUDIT_BOOK_REFUSED remains separateBEFOREconsumer; localpairedbook correction/inversebacc/static1GREEN retained. Proposed narrow rawhostfence replacement with strictcapturedSQLCount check/importexistingMAX_SQL_INT ONLY pendingRootscope (ABSENCE_REMEDY_PROPOSAL039a96aa); originalcodec/CAS/FULL/adjacentrefs/marker/owner unchanged, no productedit yet. Docker slotRELEASED immediately forUID7; no5/20/28/8replay. Query8PASS44.37s/E11CLOSED0review8b238ed plusSource5PASS/Rootcd9d/supplier28+20PASS/Root3b52 boundedretained/allRED preserved. All159owneraffected/H1-H5/full/ARM/default/PAPER/fullSource/STREAMboot/SYSTEMstartup/FOLLOWeffects/verifiedmerge/deploy/phase5+6 OPEN. Normal19102terminal1LOCK_HELD/nooverride/cachemirrorunconfirmed. NEXTRootprecisenode release/precodeclaim thenoriginalconsumer-only measuredremedy+sameRule62/proof/static/currentPG, failed1+unrun5 actualnative onlyafterresource release.')
updates = {
    'SOURCE156 CURRENT /': now,
    'E13/E17 remains SOURCE_WIP on PR156.': 'E13/E17 remains SOURCE_WIP on PR156. Absence6B965 actualoriginalconsumer CLEANRED1FAIL0PASS3.39s: corrected>raw ownedcut incorrectlyrefused rawhostfence1121; other5UNRUN. Causee278/proposal039a pending/no productedit; original915booksetupRED distinct/965pairedfixture+PG159STATIC qualified. PriorQuery8/Source5/20/28PASS+reviews boundedretained/fullphaseOPEN; slotreleasedUID7.',
    '| E13/E17 native reconciliation runtime |': '| E13/E17 native reconciliation runtime | recon_takeover / Root01a187fc / win-naji; Root supplier owner/reviewer | Absence6B965 actualconsumer rawhostfence CLEANRED1/0/3.39; genuineownedcorrectedcut reachedoriginal1121; other5UNRUN. Causee278/proposal039a pending/no productedit/product536held. Original915setupRED distinct/pairedfixture+PG159STATIC valid. NextRootboundedremedyclaim/proof/currentPG/failed1+unrun5 afterresources; no passedreplay/full159/Source/default/ARM/phase5+6 OPEN. |',
}
for prefix, value in updates.items():
    found = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(found) == 1, prefix
    lines[found[0]] = value
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
