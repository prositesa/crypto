import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = Path(__file__).parent
actual = json.loads((Q / 'ABSENCE6C_ACTUAL.json').read_text(encoding='utf-8'))
assert actual['clean_unchanged'] and actual['exit_code'] == 1
raw = WT / '.cache/linux-gate/SOURCE-ABSENCE6C-f33e9/run-0001/pytest-A.log'
content = raw.read_text(encoding='utf-8')
assert '1 failed, 2 passed in 4.42s' in content and 'input_value=True, input_type=bool' in content
cause = {
    'grade': 'MEASURED_ORIGINAL_STRICT_CODEC_SAFE_REFUSAL_TEST_EXPECTATION_DEBT',
    'head': actual['before']['head'], 'identity': actual['receipt']['identity'],
    'label': actual['receipt']['label'], 'counts': {'passed': 2, 'failed': 1, 'unrun': 3, 'seconds': 4.42},
    'passed': actual['scope']['literal_selectors_in_order'][:2],
    'failed': actual['scope']['literal_selectors_in_order'][2],
    'raw_sha256': hashlib.sha256(raw.read_bytes()).hexdigest(),
    'source_order': ['IntentRepository.position_absence_pending: original owner/FULL and read-only PRAGMA require_full', 'PositionAbsenceProof.body: original closed guard (negative as_of refuses DATA_CHANGED)', 'PositionAbsenceProof.body: effect_hash(projection)', 'base.effect_hash -> base.native -> original PositionRow.model_validate strict (bool int_type / overflow less_than_equal)', 'Only if valid: current row CAS, captured Count fence, audit append and position replacement'],
    'proposed_test_only': 'In existing malformedCount node, require exact original PositionRow ValidationError title and single ts_utc_ns/int_type or less_than_equal with exact input and MAX ctx; negative keeps exact RepositoryConflictError DATA_CHANGED. Add same-Writer read-only total_changes() equality; retain audit head and before-row invariance. Existing actual data/Count payloads and all other tests exact.',
    'no_product_defect_inferred': True, 'product_f33_held': True,
    'next_native': actual['scope']['literal_selectors_in_order'][2:],
    'not_replayed': 'Both current correctedoffset positives PASS; no2positive/5/20/28/8 replay. Whole actual Source absence producer/default/phase acceptance remains OPEN.'
}
target = Q / 'COUNT_ORACLE_CAUSE.json'
target.write_text(json.dumps(cause, indent=2) + '\n', encoding='utf-8', newline='\n')
p = WT / 'docs/HANDOFF.md'
lines = p.read_text(encoding='utf-8').splitlines()
updates = {
    'SOURCE156 CURRENT /': 'SOURCE156 CURRENT / ABSENCE_COUNT_ORACLE_TESTONLY_CLAIM_BEFORE_CODE. recon_takeover / Root01a187fc / win-naji SAME156 RootexplicitstreamlineTESTONLYexistingmalformedCountnode+Pydanticimport+Rule62/HF; productf33exact. SOURCE-ABSENCE6C-f33e9 CLEANRED2PASS1FAIL4.42s, bothactualownedcorrectedoffsetsPASS qualifiesnarrowrawhostdomainfix; boolsafeoriginalPositionRowcodec ValidationError int_type beforeSQLmutation/audit/effect, oldtestexpectsRepositoryConflictError; negative/overflow/MAX3UNRUN. COUNT_ORACLE_CAUSE savedactualsafe-source-order/finiteerrorproposal; no newproductbug. Scopeexactfinitecodec title/field/type/input/MAX forbool/overflow, negativeexactDATA_CHANGED; sameWriterread-onlytotal_changes equality plusoriginalhead/finalbefore-row invariant. Originalrequire_fullPRAGMAreads remain, nozeroSQLreadclaim. Allmalformeddatacuts/values/oracles preserved/allothermoduleASTexact/no callbacksubstitution/productguardweakening. Prior965rawhostconsumerRED1/0/3.39 e278 +915booksetupRED distinct; fixf33inverse18c6/UIDsafety0e070/currentPG5190CLEANSTATICGREEN159 held. Rootresource4releasedaftercurrentPG, failedboolFIRST+unrunnegative/overflow/MAXONLY; no2positive/5/20/28/8replay. All159/H1-H5/full/ARM/default/PAPER/fullSource/realabsenceproducer/STREAMboot/SYSTEMstartup/FOLLOWeffects/verifiedmerge/deploy/phase5+6 OPEN. Normal97215terminal1LOCK_HELD/nooverride/cachemirrorunconfirmed. NEXTexactclaimedtestcorrection/static/inverse/currentdefaultPG thenonly4native; slotreleasedcurrently.',
    'E13/E17 remains SOURCE_WIP on PR156.': 'E13/E17 remains SOURCE_WIP on PR156. f33actualabsence2correctedoffsetPASS/1booloracleFAIL4.42s/3UNRUN; originalclosedcodec safelyrefusedbeforeeffect. BEFORECODE TESTONLYmalformedCountoracle/import/Rule62+HF claim, exactfiniteerrors+sameWritertotalchanges, productf33held. Nextinverse/currentPG/failed1+unrun3 only; no2positive/recentGREENreplay/wholeabsenceproducerorfullphaseclosure.',
    '| E13/E17 native reconciliation runtime |': '| E13/E17 native reconciliation runtime | recon_takeover / Root01a187fc / win-naji; Root supplier owner/reviewer | BEFORECODE TESTONLYCountoracle/import claim afterf33actual2PASS1FAIL4.42s: bothownedcorrectedoffsetsPASS; booloriginalcodec safeValidationError vsoldexceptionexpectation, remaining3UNRUN. Productf33held/exactfiniteerror/noSQLmutationproof+originaloracles preserved. Nextinverse/currentPG/released4only/no2positiveoroldGREENreplay; fullabsenceproducer/159/Source/default/ARM/phase5+6 OPEN. |',
}
for prefix, value in updates.items():
    found = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(found) == 1, prefix
    lines[found[0]] = value
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
print(hashlib.sha256(target.read_bytes()).hexdigest())
