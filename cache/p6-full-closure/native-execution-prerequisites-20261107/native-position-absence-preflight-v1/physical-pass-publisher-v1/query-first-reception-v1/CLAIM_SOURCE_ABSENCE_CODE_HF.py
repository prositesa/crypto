import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime'
P = Path(__file__).parent.parent
assert not (WT / 'tests/unit/service/test_native_recon_absence_receiver.py').exists()
proposal = json.loads((P / 'SOURCE_ABSENCE_PRODUCER_PROPOSAL.json').read_text(encoding='utf-8'))
assert proposal['status'].startswith('PRE_EDIT')
p = WT / 'docs/HANDOFF.md'
lines = p.read_text(encoding='utf-8').splitlines()
scope = 'Root59286 explicitapproved3source+newwholeactualtest: Sysrecon_runtime privateNativePositionAbsence capture/validation/lease+capture_pass/publish_pass/_prepare_native_algo_batch/_validate_full_pass/_publish_full_owned/_complete_native_algo_publication exactadditivehooks/ownercapture; Storerecon_runtime closedNativePositionAbsenceData/_position_absences_pending+optionaloldemptyABI finalmarkerrefs; Protection privateabsenceCoverguard+prepare/check/abort/retire, no algorithm moves. NEWdiscoveredabsenttests/unit/service/test_native_recon_absence_receiver.py wholeactualSourceTask/Store/FULL controls. No executionprimitive/recon_positions/OMS/Domain/runtime_inputs/UIDPAPER sourceedit.'
updates = {
    'SOURCE156 CURRENT /': 'SOURCE156 CURRENT / ACTUAL_SOURCE_ABSENCE_PRODUCER_EXACT_CLAIM_BEFORE_CODE. recon_takeover / Root01a187fc / win-naji SAME156 oncbf3514ad productf33. '+scope+' ScopeauthorityactualSource/passTask/readreceipt/correctedcut/account/root/nativecensus andcompleteCLOSED native trade/order/fill/Guard/quarantine/effect obligations; unifiedsortedactualCoverlocks once acrossALGO/absence, sameoriginalretainedTask/Writer/FULL/actualtypedrow+auditseq lookup/allproofprevalidation/adjacentprimitive/final5fieldmarkerrefs andCOMMITreceipt beforeloopinstall. Existingfinancial/FILL/TERMINAL policy/oldemptyABI/alloriginalcallees remainexact; no fakeVenuePosition/donatedsequence/missingarrayorCountauthority/newclock/bootrestamp/egress/cacheRootReady. ExistingReportedPositions116rawhostpredicate separatecause-first/no bypass/speculativefix. P5d89/brain0b/AM5/closedobligation+mandatorycomponentexit unchanged. Rootfullpacketreviewconcurrent/notpersliceblock; independentbatchreview beforemerge/newnativeafterselector/helper/static/currentPG+RootUIDresources. Completedstorage6qualified2+4/3fc92a, Source8/5/20/28+reviews retained/noGREENreplay/allREDs preserved. Allnewsource/nativeUNRUN/fullrealabsence/default/PAPER/159/H1-H5/full/ARM/Source/System/STREAM/FOLLOW/merge/deploy/phase5+6 OPEN. Normal97215terminal1LOCK_HELD/nooverride/mirrorunconfirmed. NEXTimplementapprovedactualproducercoherently, exactoldnodeinverses andgenuineoriginalSource fixturequalifications; routeconcretemissingABI ratherthandonateauthority.',
    'E13/E17 remains SOURCE_WIP on PR156.': 'E13/E17 remains SOURCE_WIP on PR156. BEFORECODE Root59286 exact3source/newwholeabsence receiver claim; actualSource/capturedread/cut/root/closedobligations/onceCoverlocks/SAMEFULL/actualrefs/physicalCOMMIT required. Originalfinancial/FILL/TERMINAL andoldemptyABI/callees exact; reportedclockseparatecause-first. AllnewnativeUNRUN; storage6qualified2+4 retained/noreplay/fullSource/default/phaseOPEN.',
    '| E13/E17 native reconciliation runtime |': '| E13/E17 native reconciliation runtime | recon_takeover / Root01a187fc / win-naji; Root supplier owner/reviewer | BEFORECODE Root59286 exactSource+Store recon_runtime/Protectionadditivenodes+NEWwholeactualabsence receiver claim. Actualread/cut/root/completeclosedobligations/oneCoverlockunion/SAMEFULL typedprimitive+refs/COMMITcustody; noDATAauthority/financialpolicychange. AllnewnativeUNRUN/old6+5/20/28/8 noreplay; Source/default/159/H1-H5/ARM/phase5+6OPEN. |',
}
for prefix, value in updates.items():
    found = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(found) == 1, prefix
    lines[found[0]] = value
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
