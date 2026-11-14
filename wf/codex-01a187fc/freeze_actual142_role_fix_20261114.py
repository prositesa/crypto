"""AST/byte custody and source-only checkpoint; never imports/runs tests."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import math
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p6-portal-disable'
H=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E=H/'actual142-role-fix-author-v1'
N=E/'checkpoint-001-final-source1'
P='tests/architecture/test_tripwires.py'
HELPER='_assert_portal_disable_exchange'
NEW='test_portal_disable_source_fences_keep_owned_roles_with_same_raw_findings'
sha=lambda raw:hashlib.sha256(raw).hexdigest()
encode=lambda data:(json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
def dump(node): return ast.dump(node,include_attributes=False)
def top_functions(raw):
    return {n.name:n for n in ast.parse(raw.decode('utf-8')).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
def spans(raw,node):
    lines=raw.splitlines(keepends=True)
    return b''.join(lines[:node.lineno-1]),b''.join(lines[node.lineno-1:node.end_lineno]),b''.join(lines[node.end_lineno:])
def cases(node):
    counts=[]; names=[]
    for d in node.decorator_list:
        if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
            ns=ast.literal_eval(d.args[0]); ns=ns.split(',') if isinstance(ns,str) else ns
            assert 'request' not in [n.strip() for n in ns]
            assert isinstance(d.args[1],(ast.Tuple,ast.List))
            counts.append(len(d.args[1].elts)); names.append([n.strip() for n in ns])
    return math.prod(counts),names
assert not N.exists()
prep=json.loads((E/'PREPARATION.json').read_bytes())
before=(E/'BEFORE_tripwires.py').read_bytes(); after=(W/P).read_bytes()
assert sha(before)=='5050aea20ddb77c8cb381ffc83c9c016d324f6cab769df09bcfc7119e91381ad'
old,new=top_functions(before),top_functions(after)
assert set(new)-set(old)=={NEW} and not(set(old)-set(new))
old_ast={name:sha(dump(fn).encode('utf-8')) for name,fn in old.items()}
for name,node in old.items():
    if name!=HELPER: assert dump(node)==dump(new[name]),name
assert dump(old[HELPER])!=dump(new[HELPER])
prefix,old_helper,suffix=spans(before,old[HELPER])
current_prefix,current_helper,current_tail=spans(after,new[HELPER])
assert current_prefix==prefix and current_tail.startswith(suffix)
appended=current_tail[len(suffix):]
assert appended.lstrip(b'\n').startswith(b'@pytest.mark.parametrize(')
assert len(ast.parse(appended.decode('utf-8')).body)==1
assert isinstance(ast.parse(appended.decode('utf-8')).body[0],ast.FunctionDef)
assert ast.parse(appended.decode('utf-8')).body[0].name==NEW
inverse=current_prefix+old_helper+suffix
assert inverse==before
assert cases(new[NEW])==(6,[['fault']])
faults=[d for d in new[NEW].decorator_list if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize']
assert len(faults)==1
assert ast.literal_eval(faults[0].args[1])==['predecode_missing','predecode_moved','predecode_neutralized','postcleanup_missing','postcleanup_moved','postcleanup_neutralized']
for node in new.values(): cases(node)
fixed={p:pin for p,pin in prep['source9_before'].items() if p!=P}
assert {p:sha((W/p).read_bytes()) for p in fixed}==fixed
lesson=json.loads((E/'AGENTS_LESSON.json').read_bytes())
agents=(W/'AGENTS.md').read_bytes()
assert sha(agents)==lesson['after_sha256']
assert agents.replace((lesson['lesson']+'\n\n').encode('utf-8'),b'',1)==(E/'BEFORE_AGENTS.md').read_bytes()
static_path=E/'static-source1-001/RESULT.json'; static=json.loads(static_path.read_bytes())
assert all(row['exit']==0 for row in static['checks'].values()) and static['source']=={P:sha(after)}
assert static['fixed_other8']==fixed and static['source_before_after_exact']
claim_path=H/'actual142-role-fix-claim-v1/CLAIM.json'
assert sha(claim_path.read_bytes())==prep['claim_sha256']
claim=json.loads(claim_path.read_bytes())
authority_pins={row['path']:row['sha256'] for row in claim['effective_scope']['current_authorities_requalified']}
assert {p:sha((R/p).read_bytes()) for p in authority_pins}==authority_pins
callgraph={name:sorted({c.func.id for c in ast.walk(node) if isinstance(c,ast.Call) and isinstance(c.func,ast.Name) and c.func.id in new}) for name,node in new.items()}
affected={HELPER}
while True:
    more=affected|{name for name,called in callgraph.items() if set(called)&affected}
    if more==affected: break
    affected=more
test_callers=sorted(name for name in affected if name.startswith('test_'))
failed_names=['test_portal_disable_method_rows_and_all_original_raw_findings_are_closed','test_portal_core_network_grants_are_exact_live_and_context_bounded']
old_negative_names=['test_portal_core_import_grant_cannot_admit_a_changed_native_context','test_portal_disable_same_raw_method_rows_refuse_changed_consumption']
assert set(test_callers)==set(failed_names+old_negative_names+[NEW])
selectors=lambda names:[P+'::'+name for name in names]
groups={'FAILED2_SELECTORS.json':selectors(failed_names),'NEW6_SELECTORS.json':selectors([NEW]),'AFFECTED_OLD27_SELECTORS.json':selectors(old_negative_names)}
groups['CANDIDATE35_SELECTORS.json']=groups['FAILED2_SELECTORS.json']+groups['NEW6_SELECTORS.json']+groups['AFFECTED_OLD27_SELECTORS.json']
rows={P+'::'+name:{'literal_cases':cases(new[name])[0],'parameter_names':cases(new[name])[1],'function_AST_sha256':sha(dump(new[name]).encode('utf-8'))} for name in test_callers}
assert [rows[s]['literal_cases'] for s in groups['AFFECTED_OLD27_SELECTORS.json']]==[19,8]
assert len(groups['CANDIDATE35_SELECTORS.json'])==len(set(groups['CANDIDATE35_SELECTORS.json']))==5
assert sum(rows[s]['literal_cases'] for s in groups['CANDIDATE35_SELECTORS.json'])==35
proof={'status':'SOURCE_ONLY_STATIC_AND_CUSTODY_PASS_RUNTIME_UNRUN_PENDING_ROOT_REVIEW',
       'source_before':sha(before),'source_after':sha(after),'only_existing_function_changed':HELPER,'new_function':NEW,'new_literal_cases':6,
       'all_old_function_AST_except_owned_helper_exact':True,'all_old_test_bodies_decorators_payloads_oracles_exact':True,
       'old_whole_function_AST_pins':old_ast,'all_other_source9_8_byte_pins':fixed,
       'original_frame_insidewrite_source_check_total4_originchecks_defaulthelpers_grants':'UNCHANGED; role/order/adjacency and postcleanup consumer strengthened only',
       'new_controls':'SOURCE/AST ONLY, healthy+unparsed baseline precedes each mutant; same scanner raw multiset and original grants; moved/neutralized retain4 source calls; no execution claimed',
       'callgraph':{name:callgraph[name] for name in sorted(affected)},'affected_test_rows':rows,
       'affected_old_prior_PASS_predicate_dependents':'Core19+disable8; helper semantics changed despite unchanged test AST. Prior140 fromsource40 not new proof; Root must qualify changed dependents.',
       'no_blanket_business_replay':True,'literal_reserved_request_absent':True,
       'census':{'old_top_test_functions':sum(name.startswith('test_') for name in old),'new_top_test_functions':sum(name.startswith('test_') for name in new),
                 'old_all_function_nodes':sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) for n in ast.walk(ast.parse(before.decode('utf-8')))),
                 'new_all_function_nodes':sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) for n in ast.walk(ast.parse(after.decode('utf-8'))))},
       'effective_authority_pins':authority_pins,'AGENTS_exact_one_lesson_inverse':True,'runtime_test_product_imports':False}
byte_inverse={'before_sha256':sha(before),'after_sha256':sha(after),'inverse_sha256':sha(inverse),
              'before_helper_sha256':sha(old_helper),'after_helper_sha256':sha(current_helper),'appended_only_new_test_sha256':sha(appended),
              'whole_prefix_and_suffix_exact':True,'AGENTS_before':lesson['before_sha256'],'AGENTS_after':lesson['after_sha256'],'AGENTS_inverse_exact':True}
N.mkdir()
(N/'PROOF.json').write_bytes(encode(proof)); (N/'BYTE_INVERSE.json').write_bytes(encode(byte_inverse))
array_pins={}
for name,array in groups.items():
    raw=encode(array); (N/name).write_bytes(raw)
    array_pins[name]={'sha256':sha(raw),'plain_functions':len(array),'literal_cases':sum(rows[s]['literal_cases'] for s in array),'runtime_authorized':False}
(N/'SELECTOR_CENSUS.json').write_bytes(encode({'groups':array_pins,'rows':rows,'failed2':'actual d272 on40c','new6':'UNRUN','old27':'predicate dependent priorPASS on40c; not rerun by author','future_scope':'Root qualifies and separately authorizes; no runtime prepared or executed'}))
checkpoint={'status':'SOURCE1_FROZEN_STATIC_PROOF_PASS_RUNTIME_GATE_HOLD',
            'claim_sha256':sha(claim_path.read_bytes()),'before_head':prep['before_head'],'before_tree':prep['before_tree'],
            'source':{P:sha(after)},'consumed_source9_after':{**fixed,P:sha(after)},'AGENTS_sha256':sha(agents),
            'static_sha256':sha(static_path.read_bytes()),'proof_sha256':sha((N/'PROOF.json').read_bytes()),'inverse_sha256':sha((N/'BYTE_INVERSE.json').read_bytes()),
            'selectors':array_pins,'selector_census_sha256':sha((N/'SELECTOR_CENSUS.json').read_bytes()),
            'original142':'RED140PASS2FAIL/CLEAN d272 on40c; retained','FIRST3':'PASS75a on40c separately retained; no synthetic145',
            'other_old_evidence':'fae666/98872c/wholeNORMAL66 f8RED remainoriginalheads',
            'next':'Root source-only integrated review/current originalPG and separate failed2/new6/predicate-dependent27 authorization; no business140/currentFIRST3 blanket replay',
            'native_phase_gate_mainmerge_release_deploy':'OPEN; no sourceauthor runtime or phase acceptance'}
(N/'CHECKPOINT.json').write_bytes(encode(checkpoint)); cp_sha=sha((N/'CHECKPOINT.json').read_bytes())

path=W/'docs/HANDOFF.md'; hf_before=path.read_bytes(); content=hf_before.decode('utf-8'); lines=content.splitlines()
nows=[s for s in lines if ' TO ROOT / CODEX-P5: PORTALDISABLE7 ' in s]; workrows=[s for s in lines if s.startswith('| P6 paired provider disable consumer |')]
assert len(nows)==len(workrows)==1
old_sentence='فحص التعطيل كشف خطأين في حارس ترتيب نداءات التحقق؛ أُسند إصلاح الحارس مع ستة ضوابط سببية، دون تغيير المنتج أو إعادة الحالات الناجحة.'
new_sentence='اكتمل إصلاح حارس ترتيب التحقق ونجح فحصه الثابت، مع ستة ضوابط سببية لم تُشغّل؛ بقي المنتج وكل بيانات الاختبارات السابقة ثابتًا. التالي تأهيل الإخفاقين والجديد وضوابط الحارس المتأثرة فقط.'
assert content.count(old_sentence)==1
detail=('H/actual142-role-fix-author-v1/checkpoint-001-final-source1/CHECKPOINT.json SHA'+cp_sha+'; claim72f639/task82fbd, source1trip'+sha(after)+' +AGENTS exactshortlesson only. '
        'First exact1 Ruff/format/strictMypy PASS'+sha(static_path.read_bytes())+'; proof'+checkpoint['proof_sha256']+'/inverse'+checkpoint['inverse_sha256']+'. '
        'One owned helper binds preauthority/predecode role/order+adjacent bodyread/check/decode, insideframe exact/noawait and total4 held, exact await_finish/check/return successchain. '
        'Append1fn6 same-raw causal mutants withhealthy/unparsed acceptance first; new6runtimeUNRUN. Alloldtest bodies/data/oracles/defaultmatchers/origins/NETPOSTtable objects/other8sourcepins exact. '
        'Measured helper->context callers: failed2 +new6 +priorPASS predicate-dependent Core19/disable8 =5fn35 prospectiveAST; not runtimepermission/passedIDs/newwholegreen. '
        'Original142 d272 RED140P2F/CLEAN on40c andFIRST3PASS75a separate; fae666/98872c/f8wholeRED/BSTOP preserved/no145aggregate. '
        'No product/UID/auth/limits/frame/deadline/nativeABIchanges, no pytest/PG/Docker/native/router/mainPRmerge byauthor. '
        'Root review/currentoriginalPG andprecisefailed-new-affected release next; source1/source9HOLD aftercommit/push, native/default/cohort/phaseIR/wholegates/verifiedmainmerge/release/deploy/full6 OPEN. '
        'RealaccountsBLOCKEDP7P8; originalsync31264invoked/no mirrorcredit or lockbreak.')
now='ANSWER '+datetime.now(timezone.utc).isoformat()+' TO ROOT / CODEX-P5: PORTALDISABLE7 ACTUAL142_ROLE_SOURCE1_FROZEN_STATIC_PASS_RUNTIME_HOLD; SBox/win-naji ownsboundedsource1+AGENTS+ownTaskGitHF. '+detail
row='| P6 paired provider disable consumer | RootCodex01a1d35d-6f16 / SBox source-fence role fix / win-naji; [Draft197](https://github.com/prositesa/crypto/pull/197) | SOURCE1_FROZEN_STATIC_PASS_RUNTIME_HOLD; '+detail+' |'
content=content.replace(nows[0],now,1).replace(workrows[0],row,1).replace(old_sentence,new_sentence,1)
assert path.read_bytes()==hf_before and (W/P).read_bytes()==after
path.write_bytes(content.encode('utf-8'))
(N/'HANDOFF_RECORD.json').write_bytes(encode({'before_sha256':sha(hf_before),'after_sha256':sha(path.read_bytes()),'current_Now_row_Arabic_same_source_commit':True,'checkpoint_sha256':cp_sha}))
print(json.dumps({'checkpoint_sha256':cp_sha,'source_sha256':sha(after),'proof_sha256':checkpoint['proof_sha256'],'inverse_sha256':checkpoint['inverse_sha256'],'static_sha256':checkpoint['static_sha256'],'selectors':array_pins,'census':proof['census'],'runtime':False},indent=2))
