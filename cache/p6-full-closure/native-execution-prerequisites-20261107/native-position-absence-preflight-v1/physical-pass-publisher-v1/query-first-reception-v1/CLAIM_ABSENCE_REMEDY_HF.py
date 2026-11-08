from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
p = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime/docs/HANDOFF.md'
lines = p.read_text(encoding='utf-8').splitlines()
claim = ('SOURCE156 CURRENT / ABSENCE_CAPTURED_CUT_REMEDY_CLAIM_BEFORE_CODE. recon_takeover / Root01a187fc / win-naji SAME156 underRootexplicit039a conditionalone-node/importrelease reaffirmedafteractualconsumer965cause. ScopeONLY src/trader/store/repos/execution.py IntentRepository.position_absence_pending rawhostfence replacement with strictnativeSQLCount0..MAX_SQL_INT capturedcut check +existingmodelsconstantimport; SAMEfix Rule62 +currentHF. Original PositionAbsenceProof.body exact links capturedas_of/type/equality, actualnativeWriter/owner/FULL/physicalbeforeCAS/adjacentproof-effectrefs/fullmarker replay allheld; no Sourcepermission fromDATA/no deadlineorboot reinterpretation. Existing6testmodule/sharedhelpers/API/clockcuts/Countdefects/alloracles exact. BEFOREnative preservewholemoduleinverse/allothernodes/ALLtestbytes, normalgrant/static/currentdefaultPG andUIDnonauthorsafetyfinding; Rootresource release next6failed1+unrun5 positiveoffsetFIRST/-x, no5/20/28/8replay. SOURCE-ABSENCE6B-96538 CLEANRED1FAIL0PASS3.39s measuredoriginal1121 rawhostcorrectedcut refusal packet e278fd48, remedyproposal039a96aa; original915setupRED1/0/2.97 remainsdistinct. Currentproduct536 unchangedatclaim, sourceWIP/notready; priorQuery8PASS/E11CLOSED0 8b238+early5PASS/Rootcd9d+supplier28/20PASS/Root3b52 retained. Full159/H1-H5/full/ARM/default/PAPER/fullSource/STREAMboot/SYSTEMstartup/FOLLOWeffects/verifiedmerge/deploy/phase5+6 OPEN. Normal97215ongoing/nooverride/no duplicate/mirrorunconfirmed. NEXTexactclaimedsourcefix/proof/static/currentPG thenreleased6onlyafteranyconcreteUIDfindingaddressed; no blindpassedreplay.')
updates = {
    'SOURCE156 CURRENT /': claim,
    'E13/E17 remains SOURCE_WIP on PR156.': 'E13/E17 remains SOURCE_WIP on PR156. BEFORECODE Rootreleased039a exactoneconsumer/import capturedSQLCount remedy after965actualrawhostfenceRED1/0/3.39. Claimallothernodes/original6testbytes/guards exact; Rule62/HF samefix. Other5UNRUN; nextinverse/static/currentPG/released6positiveFIRST. PriorQuery8/5/20/28PASS+reviews retained/fullphaseOPEN.',
    '| E13/E17 native reconciliation runtime |': '| E13/E17 native reconciliation runtime | recon_takeover / Root01a187fc / win-naji; Root supplier owner/reviewer | BEFORECODE Rootreleased039a oneposition_absence_pending rawhost-to-strictSQLCount guard+existingconstantimport only; original6tests/codec/CAS/FULL/adjacentrefs/allothernodes held. Actual965consumerRED1/0/3.39 e278 +other5UNRUN;915setupRED distinct. NextsamefixRule62/proof/static/currentPG/released6positiveFIRST; full159/Source/default/ARM/phase5+6 OPEN. |',
}
for prefix, value in updates.items():
    matches = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(matches) == 1, prefix
    lines[matches[0]] = value
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
