import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = Path(__file__).parent

def git(*args):
    return subprocess.check_output(['git', '-C', str(WT), *args]).decode('utf-8').strip()

def report(label):
    path = WT / '.cache/linux-gate' / label / 'run-0001/pytest-A.log'
    line = next(line for line in path.read_text(encoding='utf-8').splitlines() if line.startswith('LINUX-GATE-RESULT '))
    return path, json.loads(line.removeprefix('LINUX-GATE-RESULT '))

prior = json.loads((Q / 'ABSENCE6C_ACTUAL.json').read_text(encoding='utf-8'))
now = json.loads((Q / 'ABSENCE4_ACTUAL.json').read_text(encoding='utf-8'))
assert now['exit_code'] == 0 and now['clean_unchanged'] and now['receipt']['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
oldpath, oldreport = report('SOURCE-ABSENCE6C-f33e9')
newpath, newreport = report('SOURCE-ABSENCE4-84f6c')
assert oldreport['steps']['pytest-A']['report']['outcomes'] == {'failed': 1, 'passed': 2}
assert newreport['steps']['pytest-A']['report']['outcomes'] == {'passed': 4}
assert not git('diff', 'f33e96c5c', '84f6c9527', '--', 'src')
file = 'tests/unit/execution/test_position_absence_cut.py'
oldtree = ast.parse(git('show', 'f33e96c5c:' + file))
newtree = ast.parse(git('show', '84f6c9527:' + file))
names = ['_publish_original_absence', 'test_original_absence_consumer_preserves_actual_owned_corrected_cut']
for name in names:
    old = next(n for n in oldtree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    new = next(n for n in newtree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    assert ast.dump(old, include_attributes=False) == ast.dump(new, include_attributes=False)
assert prior['before']['inputs'] == now['before']['inputs']
data = {
    'grade': 'BOUNDED_SIX_ORIGINAL_STORAGE_CONTROLS_QUALIFIED_ACROSS_ACTUAL_2_AND_4_SCOPES_NOT_ONE_GREEN6_GATE',
    'product_source': 'f33e96c5c9f07e0016d08ab28f9f8ff066e08a24',
    'count_oracle_source': now['before']['head'],
    'actual_scopes': [
        {'label': prior['receipt']['label'], 'whole_run_still_RED': True, 'outcomes': {'passed': 2, 'failed': 1}, 'seconds': 4.42, 'qualified_only': prior['scope']['literal_selectors_in_order'][:2], 'raw_sha256': hashlib.sha256(oldpath.read_bytes()).hexdigest()},
        {'label': now['receipt']['label'], 'whole_run_GREEN': True, 'outcomes': {'passed': 4}, 'seconds': 3.69, 'qualified_only': now['scope']['literal_selectors_in_order'], 'raw_sha256': hashlib.sha256(newpath.read_bytes()).hexdigest()},
    ],
    'unchanged_inputs_qualification': {'all_product_source_bytes_exact_f33_to84': True, 'original_positive_function_and_helper_AST_exact': True, 'canonical_tools_effective_plans_precedence_answers_exact': True, 'dependency_delta': 'Only existingCount test oracle +direct ValidationError import from existing already-loaded locked Pydantic package; no module state/fixture/helper/healthypositive/dependency configuration changed.'},
    'source_cause': 'Actual965 native correctedpositive reached originalrawhost fence andfailed. f33 replacement keeps originalcorrectedcut and strictSQLCount without Sourcepermission; actualpositive+negative correctedcuts nowPASS.',
    'count_cause': 'Originalproof.body strictrowcodec safelyrefusedbool/overflow before newguard; finiteoriginalerror/actualsameWritertotalchanges+audithead+before-row oracles nowPASS, negativeDATA guard andinclusiveMAX DATA alsoPASS.',
    'prior_failures_preserved': ['SOURCE-ABSENCE6-91558:setupRED1/0/2.97 beforeconsumerROW_AUDIT_BOOK_REFUSED', 'SOURCE-ABSENCE6B-96538:actualconsumerRED1/0/3.39 rawhostdomainfence', 'SOURCE-ABSENCE6C-f33e9:RED2PASS1FAIL4.42s originalboolcodec oracle mismatch'],
    'independent_safety_review': 'ABSENCE_REVIEW_UID.json e0705498; UID separately confirmed exactf33source matches039a with0newfindings. Final integratedtest-oracle/merge review remains Rootowned.',
    'current_defaultPG': 'SUP11_PG_RECEIPT.json exactclean84GREEN STATIC all159affectedpathsprinted, affectednativewhole159UNRUN',
    'remaining': 'Real Source absence producer: publish_pass still refuses missingreportedrows and no production caller exists for the rowprimitive. FullSource/default/PAPER/STREAMboot/SYSTEM/FOLLOW/159/H1-H5/full/ARM/verifiedmerge/deploy/phase5+6OPEN.',
    'no_replay': 'No2positive rerun aftertestonlyoracle delta; no previous5/20/28/8 replay. No nativeGREEN6 gate invented.'
}
path = Q / 'ABSENCE6_QUALIFIED.json'
path.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8', newline='\n')
digest = hashlib.sha256(path.read_bytes()).hexdigest()
p = WT / 'docs/HANDOFF.md'
lines = p.read_text(encoding='utf-8').splitlines()
updates = {
    'SOURCE156 CURRENT /': 'SOURCE156 CURRENT / ABSENCE_STORAGE_BOUNDARY_2PLUS4_ACTUAL_QUALIFIED_FULLPRODUCER_OPEN. recon_takeover / Root01a187fc / win-naji SAME156 productf33/countoracle84. OfficialSOURCE-ABSENCE4-84f6c CLEAN GREEN4PASS0FAIL0SKIP3.69s withunchangedHEAD/tree/index/tool/plans/currentPG94309GREENSTATIC159. Exactbool/overflow PositionRowfield/type/input/MAX errors, negativeDATA_CHANGED, actualsameWriter total_changes/audithead/physicalbefore-row invariance andinclusiveMAX DATAallPASS. PriorSOURCE-ABSENCE6C-f33e9 remainsRED2PASS1FAIL4.42s: bothactualownedcorrectedoffsetsPASS, boolsafeoriginalcodec mismatchedoldtestexception;4scopefix doesnotreplaytwohealthypositives. ABSENCE6_QUALIFIED '+digest+' qualifies6originalstoragecontrols acrossactual2+4 immutableheads withALLproductbytes/positivefunction+helperAST/tool/plans exact; NOTinventedoneGREEN6gate. Original965actualconsumerrawhostRED e278 and915booksetupRED distinctpreserved. BeforeCODE091/1e71claims, sourceinverse18c6/UIDsafety0e070 andtestinversecf722/Rule62/static1GREEN retained. Docker slotRELEASED promptly/noothernative/no5/20/28/8replay. RealabsenceproducerOPEN: Source.publish_pass rejects missingreportedpositions/noactualproductionrowprimitivecaller; DATA/marker/hash nevergrants Sourcepass/RootREADY/financial/LIVEauthority. Query8/5/20/28PASS+reviews retained. All159affected/H1-H5/full/ARM/default/PAPER/fullSource/STREAMboot/SYSTEMstartup/FOLLOWeffects/finalintegratedreview/verifiedmerge/deploy/phase5+6 OPEN. Normal97215terminal1LOCK_HELD/nooverride/cachemirrorunconfirmed. NEXTRootrecordnarrowstorage result/finalintegratedfixedtestreview thenactualSourceabsenceproducer causalpreflight underexistinglease, no passedreplay.',
    'E13/E17 remains SOURCE_WIP on PR156.': 'E13/E17 remains SOURCE_WIP on PR156. Actualstorageboundaries qualified: f33twoownedcorrectedoffsetPASS retained fromRED2/1;84officialCount/MAX4PASS3.69s clean/currentPGGREEN159STATIC. Qualification'+digest[:12]+' allproduct/healthyhelperAST/inputs exact, no inventedGREEN6gate/no replay. RealSourceabsenceproducer/default/fullSource/159/H1-H5/ARM/finalreview/phase5+6OPEN; exactnextpreflightinNow.',
    '| E13/E17 native reconciliation runtime |': '| E13/E17 native reconciliation runtime | recon_takeover / Root01a187fc / win-naji; Root supplier owner/reviewer | Boundedstorage2offsetPASS(f33historicRED2/1)+4Count/MAXPASS84/3.69s clean; qualification'+digest[:12]+' actual6uniquecontrols/unchangedproduct+healthyAST/inputs, notoneGREEN6gate. OriginalREDs retained/Rule62/currentPGGREEN159STATIC. Sourceabsenceproducer/default/full159/H1-H5/ARM/finalreview/phase5+6OPEN; nextactualSourceproducerpreflight/nopassedreplay/slotreleased. |',
}
for prefix, value in updates.items():
    found = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(found) == 1, prefix
    lines[found[0]] = value
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
print(digest)
