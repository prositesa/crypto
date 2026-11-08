from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
p = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime/docs/HANDOFF.md'
lines = p.read_text(encoding='utf-8').splitlines()
now = ('SOURCE156 CURRENT / ABSENCE_CAPTURED_CUT_SOURCE_REMEDY_WIP_NATIVE_AFTER_UNRUN. recon_takeover / Root01a187fc / win-naji SAME156 afterbeforeCODE091120473/Root039a one-nodeimportrelease. ONLY position_absence_pending rawhostclockdomaincomparison replaced by strictnativeSQLCount type/range0..existingMAX_SQL_INT; originalproof.body exactintnonnegativeas_of/rowcut equality, originalWriter/owner/FULL/physicalbeforeCAS/adjacentproof-effectrefs/fullmarker replay allheld. No freshclock/deadline/boot reinterpretation/SourceauthorityfromDATA. ABSENCE_FIX_PROOF18c6f1b374f8c8383e2dd51c35c68087a57cdba3c4b2d8ddd1fedc88d56f4160 wholemoduleSOURCE+ASTinverse exact/allotherproductfiles/ALLoriginaltestfiles/exact6selectorsandbytesheld. Rule62 SAMEfix capturedclockdomain/strictCount lesson; Ruff/format/mypy1GREEN. Initialabsentworktreevenv staticinvocation ran no tool; correctedexistingcanonicalvenv all3GREEN, notproductfailure. Actual965cause e278fd48 CLEANRED1FAIL0PASS3.39s originalconsumer1121 withgenuineownedcorrected>rawcut retained; original915pairedbooksetupRED distinct. Nativeafterremedy6UNRUN/currentdefaultPGpending; Rootresource release6positiveoffsetFIRST/-x afterPG+concreteUIDreadonlyfindingaddressed. Query8PASS/E11CLOSED08b238 plusearly5PASS/Rootcd9d/supplier28+20PASS/Root3b52 boundedretained/no5/20/28/8replay. Freshownerinventory34openheads/30registeredtrees targetclean53e9; inheriteddiffsnotnewgrant. All159owneraffected/H1-H5/full/ARM/default/PAPER/fullSource/STREAMboot/SYSTEMstartup/FOLLOWeffects/verifiedmerge/deploy/phase5+6 OPEN. Normal97215ongoing/nooverride/mirrorunconfirmed. NEXTfreeze/push/qualifyactualinputs/normalarchitecture/currentdefaultPG thenreleased6only; sendexactsourceproofbeforelaunch.')
updates = {
    'SOURCE156 CURRENT /': now,
    'E13/E17 remains SOURCE_WIP on PR156.': 'E13/E17 remains SOURCE_WIP on PR156. After091claim/Root039a conditionalrelease, exactoneconsumer/import rawhost-to-strictSQLCount remedy sourcecomplete/nativeafter6UNRUN; wholemoduleinverse18c6/allotherproducts+ALLtests/original6bytes exact/Rule62/static1GREEN. Actual965consumerRED1/0/3.39 and915setupRED separate. Nextfreeze/currentPG/released6positiveFIRST plusUIDsafetyfindings; priorQuery8/5/20/28PASS+reviews retained/fullphaseOPEN.',
    '| E13/E17 native reconciliation runtime |': '| E13/E17 native reconciliation runtime | recon_takeover / Root01a187fc / win-naji; Root supplier owner/reviewer | After091claim/Root039a: oneabsenceconsumer/import capturedSQLCount remedy sourceWIP, proof18c6 wholemoduleinverse/otherproduct+ALLtests/original6bytes exact, Rule62/static1GREEN. Actual965consumerRED1/0/3.39 e278 retained; nativeafter6UNRUN/currentPGnext/UIDsafetyreviewconcurrent. Full159/Source/default/ARM/phase5+6 OPEN/no passedreplay. |',
}
for prefix, value in updates.items():
    found = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(found) == 1, prefix
    lines[found[0]] = value
for i, line in enumerate(lines):
    if line.startswith('P6 native publisher CURRENT / NOT READY:'):
        lines[i] = line.replace('P6 native publisher CURRENT / NOT READY:', 'P6 native publisher HISTORICAL checkpoint / NOT READY (current Source156 Now and row above supersede counts):', 1)
    elif line.startswith('E13/E17 remains NOT READY. Current source/receipts'):
        lines[i] = 'E13/E17 HISTORICAL retained checkpoint (current Source156 Now and row above supersede counts). ' + line
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
