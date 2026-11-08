import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = Path(__file__).parent
FILE = 'tests/unit/execution/test_position_absence_cut.py'
base = '1e71dd2f2'

def git(*args):
    return subprocess.check_output(['git', '-C', str(WT), *args]).decode('utf-8').strip()

before = git('show', base + ':' + FILE)
after = (WT / FILE).read_text(encoding='utf-8').rstrip()
start = after.index('                changes = writer.query("SELECT total_changes()")\n')
end = after.index('                assert AuditLog(writer, rig.clock).head() == head\n', start)
old = '                with pytest.raises(RepositoryConflictError, match="OWNERSHIP_POSITION_ABSENCE_"):\n                    rig.intents.position_absence_pending(writer, proof)\n'
inverse = (after[:start] + old + after[end:]).replace('from pydantic import ValidationError\n', '')
assert inverse == before
assert ast.dump(ast.parse(inverse), include_attributes=False) == ast.dump(ast.parse(before), include_attributes=False)
assert not git('diff', base, '--', 'src')
assert git('diff', '--name-only', base, '--', 'tests').splitlines() == [FILE]
before_tree, after_tree = ast.parse(before), ast.parse(after)
old_nodes = {n.name: ast.dump(n, include_attributes=False) for n in before_tree.body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}
new_nodes = {n.name: ast.dump(n, include_attributes=False) for n in after_tree.body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}
changed = [name for name in old_nodes if old_nodes[name] != new_nodes[name]]
assert changed == ['test_original_absence_consumer_refuses_bypassed_count_before_any_effect']
assert old_nodes.keys() == new_nodes.keys()
for node in ast.walk(after_tree):
    if isinstance(node, ast.Call) and ast.unparse(node.func).endswith('parametrize'):
        assert isinstance(node.args[0], ast.Constant) and 'request' not in node.args[0].value.split(',')
data = {
    'grade': 'TESTONLY_EXACT_FINITE_ORIGINAL_CODEC_ORACLE_SOURCE_AFTER_NATIVE_UNRUN',
    'claim_head': git('rev-parse', base), 'product_exact': 'f33e96c5c9f07e0016d08ab28f9f8ff066e08a24',
    'whole_module_inverse_source_exact': inverse == before,
    'whole_module_inverse_ast_exact': True,
    'all_other_named_nodes_exact': True, 'all_other_test_files_exact': True, 'all_product_files_exact': True,
    'changed_nodes': changed, 'original_decorators_param_names_ids_and_defect_payloads_exact': True,
    'oracle': 'Exact original PositionRow title +single ts_utc_ns error with int_type(bool) or less_than_equal(overflow), exact input type/value and overflowMAX ctx; negative exact DATA_CHANGED. No broad alternative exception, donated callback or changed row/defect.',
    'no_write_proof_pending_native': 'Actual same Writer SELECT total_changes() unchanged, original audit head unchanged and physical original before-row remains; actual require_full PRAGMA reads explicitly allowed and not misrepresented as no SQL.',
    'original_source_order': 'Owned writer/FULL PRAGMA verification -> proof.body -> original negativeDATA guard or effect_hash/base.native strictPositionRow -> onlyifvalid actualrowCAS/newCount/audit/effect.',
    'statics': {'ruff': 'GREEN', 'format': 'GREEN', 'strict_mypy': 'GREEN1'},
    'preparation_preserved': 'Ruff initially rejected intentional anchored ordinary string; added raw prefix only and sameRule62 sentence; all3checks subsequentlyGREEN. No native/productfailure attributed.',
    'retained_native': 'f33 originalpositiveoffset andnegativeoffset2PASS, booloracle1FAIL, remaining3UNRUN; original965actualrawhostRED and915setupRED retained.',
    'next_native_only': json.loads((Q / 'ABSENCE6C_SCOPE.json').read_text(encoding='utf-8'))['literal_selectors_in_order'][2:],
    'excluded': 'No two positive-offset replay; no old5/20/28/8 replay; no complete absenceproducer/Root/default/phase acceptance.'
}
target = Q / 'COUNT_ORACLE_PROOF.json'
target.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8', newline='\n')
proof = hashlib.sha256(target.read_bytes()).hexdigest()
p = WT / 'docs/HANDOFF.md'
lines = p.read_text(encoding='utf-8').splitlines()
updates = {
    'SOURCE156 CURRENT /': 'SOURCE156 CURRENT / ABSENCE_COUNT_FINITE_ORACLE_SOURCE_WIP_NATIVE4_UNRUN. recon_takeover / Root01a187fc / win-naji SAME156 afterbeforeCODE1e71claim/RootTESTONLYrelease. ONLYexistingmalformedCountoracle+Pydanticimport correctedtoactualoriginalPositionRowtitle/singlefield/error/input/exactMAXctx forbool/overflow; negativeexactDATA_CHANGED. SameactualWriter total_changes equality addsSQLmutation/effectproof tooriginalaudithead/finalbefore-row invariance; originalrequire_fullPRAGMAreads remain/nozeroSQLreadclaim. AllCount/cut/defectvalues/decorators/paramIDs/originalassertions andALLothernamednodes exact; WHOLEmoduleSOURCE+ASTinverse '+proof+'; ALLproductfilesexactf33. Rule62 SAMEfix originalclosedcodec/finiteoracle/SQLmutation distinction+rawpytestanchor lesson. Ruff/format/mypy1GREEN afterrawprefix-onlyRuffpreparationcorrection, no productfinding. SOURCE-ABSENCE6C-f33e9 CLEANRED2PASS1FAIL4.42s: bothgenuineownedcorrectedoffsetsPASS, boolsafeclosedcodec refusal vsoldexceptionexpectation; other3UNRUN. Nativeaftercurrenttest4UNRUN/currentPGnext, failedboolFIRST+negative/overflow/MAXONLY, Rootresource released; no2positive/5/20/28/8replay. f33narrowclockdomainfix sourceinverse18c6/UIDsafety0e070+actual2PASS qualified; original965consumerRED e278 and915setupRED distinctpreserved. Query8/5/20/28PASS+reviews boundedretained. All159/H1-H5/full/ARM/default/PAPER/fullSource/realabsenceproducer/STREAMboot/SYSTEMstartup/FOLLOWeffects/verifiedmerge/deploy/phase5+6 OPEN. Normal97215terminal1LOCK_HELD/nooverride/cachemirrorunconfirmed. NEXTpushfreeze/qualifyexact4helperinputs/currentdefaultPG thenonly4officialnativeandterminalrecord.',
    'E13/E17 remains SOURCE_WIP on PR156.': 'E13/E17 remains SOURCE_WIP on PR156. After1e71claim TESTONLYCountfiniteoriginalcodec oracle+import/static1GREEN/inverse'+proof[:12]+'; productf33/ALLothernodes exact. Actual2correctedoffsetPASS/1booloracleFAIL4.42s historical; current4UNRUN/currentPGnext/Rootreleased4only. SQLtotalchanges+originalaudithead/before-row invariance, no2positiveoroldGREENreplay; wholeabsenceproducer/fullphaseOPEN.',
    '| E13/E17 native reconciliation runtime |': '| E13/E17 native reconciliation runtime | recon_takeover / Root01a187fc / win-naji; Root supplier owner/reviewer | CountfinitecodecTESTONLYfix after1e71claim; productf33/allothernodes exact, wholemoduleinverse'+proof[:12]+'/Rule62/static1GREEN. Historicalactual2offsetPASS1booloracleFAIL; current4UNRUN/currentPGthenreleased4only. SameWriterSQLmutation+originalhead/roworacles, no2positive/oldGREENreplay; fullabsenceproducer/159/Source/default/ARM/phase5+6 OPEN. |',
}
for prefix, value in updates.items():
    found = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(found) == 1, prefix
    lines[found[0]] = value
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
print(proof)
