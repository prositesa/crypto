from pathlib import Path
import ast,copy,datetime,hashlib,json,subprocess
R=Path(r'C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-current-status-startup';B=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1';E=B/'root-remaining235-v1/failed3-mapping-repair-v1'
sha=lambda v:hashlib.sha256(v).hexdigest();core='tests/unit/service/test_brain_current_status.py';native='tests/safebox/attestd/test_current_status_native_execution.py';context='tests/safebox/attestd/test_current_status_context.py'
expected_before={core:'3a11d113259fb264501e48ca9c3b82ac7145b9dee97bb2c6b0e4203dc47b312b',native:'77c1f3653eb3ac68b98fa4dbad85bb77af035bb044000478dada17a4fefe09cc'};expected_after={core:'3a59b5b05b641a26f09a07c5a064bfbe7dfaa3da373fd6a49d3b703f9916c3ac',native:'46118de4b01d4872ff8b44530da370bf9571c15bcc8bd7776723ebcb981330ee'}
before={n:(E/(('CORE' if n==core else 'NATIVE')+'_BEFORE.py')).read_bytes() for n in expected_before};after={n:(W/n).read_bytes() for n in expected_after};assert {n:sha(v) for n,v in before.items()}==expected_before;assert {n:sha(v) for n,v in after.items()}==expected_after
text_before={n:v.decode('utf-8') for n,v in before.items()};text_after={n:v.decode('utf-8') for n,v in after.items()}
defs=lambda t:{n.name:n for n in ast.parse(t).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))};old={n:defs(v) for n,v in text_before.items()};new={n:defs(v) for n,v in text_after.items()}
post='test_actual_core_denial_after_native_cleanup_retires_only_original_current_debt';pre='test_actual_core_preflight_denial_cancels_eligibility_without_root_launch';helper='retire_current_from_native';modified={core:{helper},native:{post,pre}}
for rel in before:
 assert old[rel].keys()==new[rel].keys()
 for name in old[rel].keys()-modified[rel]:
  assert ast.dump(old[rel][name],include_attributes=False)==ast.dump(new[rel][name],include_attributes=False),(rel,name)
  assert ast.get_source_segment(text_before[rel],old[rel][name])==ast.get_source_segment(text_after[rel],new[rel][name]),(rel,name)
 assert [s for s in text_before[rel].splitlines() if 'noqa' in s]==[s for s in text_after[rel].splitlines() if 'noqa' in s]
# Existing bridge decoder/client/report/Core-consumer code and original output SHA nodes stay exact.
a,b=old[core][helper],new[core][helper];assert len(a.body)==8 and len(b.body)==7
assert isinstance(b.body[2],ast.If);assert len(b.body[2].body)==2
assert [ast.dump(v,include_attributes=False) for v in a.body[2:4]]==[ast.dump(v,include_attributes=False) for v in b.body[2].body]
assert ast.get_source_segment(text_before[core],a.body[1])==ast.get_source_segment(text_after[core],b.body[1])
for x,y in zip(a.body[4:],b.body[3:],strict=True):assert ast.get_source_segment(text_before[core],x)==ast.get_source_segment(text_after[core],y)
branch_expected=ast.parse('''if row["type"] == "account.status.output":
    pass
else:
    assert row["type"] == "account.status.refused"
    assert stdout == b""
    assert stderr == b""
    assert runner_current.read_output(row, []) == (stdout, stderr)
''').body[0]
assert ast.dump(b.body[2].test,include_attributes=False)==ast.dump(branch_expected.test,include_attributes=False)
assert [ast.dump(v,include_attributes=False) for v in b.body[2].orelse]==[ast.dump(v,include_attributes=False) for v in branch_expected.orelse]
restored=copy.deepcopy(b);restored.body[0]=copy.deepcopy(a.body[0]);restored.body[2:3]=copy.deepcopy(a.body[2:4]);assert ast.dump(restored,include_attributes=False)==ast.dump(a,include_attributes=False)
# Whole-byte inverse: only declared bridge body/doc, exact reason oracle,3 new checks/import.
inverses={};core_after=text_after[core];core_new=ast.get_source_segment(core_after,b);core_old=ast.get_source_segment(text_before[core],a);assert core_after.count(core_new)==1;inverses[core]=core_after.replace(core_new,core_old,1)
reason_new='                    assert report.reason is BrainReason.CLI_ERROR\n';reason_old='                    assert report.reason.value == "CLI_ERROR"\n';added='''                    assert report.version_ok is None
                    assert report.auth_method is None
                    assert report.reason is BrainReason.CLI_ERROR
'''
native_inverse=text_after[native];new_post=ast.get_source_segment(native_inverse,new[native][post]);assert new_post.count(reason_new)==1;old_post=new_post.replace(reason_new,reason_old,1);assert old_post==ast.get_source_segment(text_before[native],old[native][post]);assert native_inverse.count(new_post)==1;native_inverse=native_inverse.replace(new_post,old_post,1)
assert native_inverse.count(added)==1;native_inverse=native_inverse.replace(added,'',1);imp='from trader_domain.brain_wire import BrainReason\n';assert native_inverse.count(imp)==1;inverses[native]=native_inverse.replace(imp,'',1)
for rel,value in inverses.items():
 assert value.encode('utf-8')==before[rel],rel
 label='CORE' if rel==core else 'NATIVE';(E/(label+'_INVERSE.py')).write_bytes(value.encode('utf-8'));(E/(label+'_AFTER.py')).write_bytes(after[rel])
ordered_asserts=lambda node:[ast.dump(v,include_attributes=False) for v in sorted((v for v in ast.walk(node) if isinstance(v,ast.Assert)),key=lambda v:v.lineno)]
oldpost,newpost=ordered_asserts(old[native][post]),ordered_asserts(new[native][post]);rnew=ast.dump(ast.parse('assert report.reason is BrainReason.CLI_ERROR').body[0],include_attributes=False);rold=ast.dump(ast.parse('assert report.reason.value == "CLI_ERROR"').body[0],include_attributes=False);assert [rold if v==rnew else v for v in newpost]==oldpost
added_ast=[ast.dump(v,include_attributes=False) for v in ast.parse('assert report.version_ok is None\nassert report.auth_method is None\nassert report.reason is BrainReason.CLI_ERROR').body];oldpre,newpre=ordered_asserts(old[native][pre]),ordered_asserts(new[native][pre]);assert [v for v in newpre if v not in added_ast]==oldpre
for fn in (post,pre):
 oldtries=[v for v in ast.walk(old[native][fn]) if isinstance(v,ast.Try)];newtries=[v for v in ast.walk(new[native][fn]) if isinstance(v,ast.Try)];assert len(oldtries)==len(newtries)
 for x,y in zip(oldtries,newtries,strict=True):assert [ast.get_source_segment(text_before[native],n) for n in x.finalbody]==[ast.get_source_segment(text_after[native],n) for n in y.finalbody]
def census(rel,raw):
 tree=ast.parse(raw.decode('utf-8'));rows=[]
 for call in ast.walk(tree):
  if isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute) and call.func.attr=='parametrize':
   ns=ast.literal_eval(call.args[0]);ns=[v.strip() for v in ns.split(',')] if isinstance(ns,str) else list(ns);assert ns and all(isinstance(v,str) and v.isidentifier() and v!='request' for v in ns)
 for f in tree.body:
  if not isinstance(f,(ast.FunctionDef,ast.AsyncFunctionDef)) or not f.name.startswith('test_'):continue
  count=1
  for d in f.decorator_list:
   if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':assert isinstance(d.args[1],(ast.List,ast.Tuple));count*=len(d.args[1].elts)
  rows.append({'selector':rel+'::'+f.name,'literal_cases':count,'function_AST_sha256':sha(ast.dump(f,include_attributes=False).encode('utf-8')),'source_sha256':sha(raw)})
 return rows
context_raw=(W/context).read_bytes();before_rows=[];rows=[];per_file={}
for rel in (core,native,context):
 ob=before.get(rel,context_raw);nb=after.get(rel,context_raw);br=census(rel,ob);nr=census(rel,nb);assert [(v['selector'],v['literal_cases']) for v in br]==[(v['selector'],v['literal_cases']) for v in nr];before_rows.extend(br);rows.extend(nr);per_file[rel]={'testfunctions':len(nr),'literal_cases':sum(v['literal_cases'] for v in nr)}
sb=[v for v in rows if v['selector'].startswith('tests/safebox/')];assert len(sb)==23 and sum(v['literal_cases'] for v in sb)==101
selectors=[native+'::'+post,native+'::'+pre];assert sum(v['literal_cases'] for v in rows if v['selector'] in selectors)==3
# Relevant whole-tests search establishes no alias/other caller beyond these same two functions.
search=subprocess.run(['rg','-l','-F','retire_current_from_native','tests'],cwd=W,capture_output=True);assert search.returncode==0;files=sorted(v.replace('\\','/') for v in search.stdout.decode('utf-8').splitlines());assert files==sorted([core,native]);(E/'BRIDGE_CALLER_SEARCH.stdout').write_bytes(search.stdout)
def callers(sources):
 result=[]
 for rel,text in sources.items():
  for fn in ast.parse(text).body:
   if isinstance(fn,(ast.FunctionDef,ast.AsyncFunctionDef)) and any(isinstance(v,ast.Call) and isinstance(v.func,ast.Name) and v.func.id==helper for v in ast.walk(fn)):result.append(rel+'::'+fn.name)
 return sorted(result)
assert callers(text_before)==callers(text_after)==sorted(selectors)
sp=E/'static-001/RESULT.json';static=json.loads(sp.read_text(encoding='utf-8'));assert static['sources']==expected_after and all(v['exit']==0 for v in static['checks'].values())
for rel,pin in static['dependency_pins_before_after_held'].items():assert sha((W/rel).read_bytes())==pin,rel
claim=B/'root-remaining235-v1/failed3-mapping-claim-v2/CLAIM.json';claimdata=json.loads(claim.read_text(encoding='utf-8'));assert all(claimdata['before'][rel]==pin for rel,pin in expected_before.items())
proof={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'status':'FROZEN_FAILED3_MAPPING_SOURCE2_STATIC_PASS_RUNTIME_REQUIRED','claim_commit':'797692fc3a15bff956e090a08d171e5b4a269713','claim_sha256':sha(claim.read_bytes()),'before':expected_before,'after':expected_after,'whole_byte_inverse_exact_both':True,'all_other_definitions_source_AST_exact':True,'Native_original_asserts_ordered_AST_exact_except_declared_stricter_reason_enum':True,'Native_preflight3_unknown_field_assertions_added':True,'Native_finally_and_original_native_EOF_FD_slot_debt_currentness_oracles_exact':True,'Core_existing_decoder_client_report_runtime_consumer_statements_source_exact':True,'Core_output_SHA_assert_AST_exact_under_output_branch':True,'Core_refused_mapping':'exact closed refused type+both empty supplied bytes+ORIGINAL runner_current.read_output(row,[]) verifies refusal/no output; SAME original AccountStatusClient._current_report and SAME runtime.account_current_status; no fake fields/report/cleanup','Core_helper_callers_before_after':callers(text_after),'current_global_symbol_files':files,'all_original_casecounts_and_literal_parametrize_names_held':True,'SafeBox_total':{'testfunctions':23,'literal_cases':101},'per_file_census':per_file,'failed_selectors':selectors,'failed_literal_cases':3,'all_fixed_source_dependencies_before_after':static['dependency_pins_before_after_held'],'production_schema_reason_prefix_deadlines_budgets_payload_changes':False,'new_noqa_or_lint_waiver':False,'actual_remaining235_preserved':{'ROOT':'9f1f8f2db4d3e99d317829d35dda5d7306b2ec13cc08ca7167a569a3056be2a5','raw_sha256':'329b999422b1c28830bc159cfecd4d74791bf98da97b408053467a2d7b797fe4','receipt_sha256':'8d56ec3502e532527f557d29aed07f88ba5cf0b12f246545165700700b47be61','outcomes':{'passed':232,'failed':3},'interpretation':'exact wrong prefix oracle2; closed Refused schema mapped through output-only fixture SHA key1, then original Runtime retains unretired debt. No earlier failure relabeled or product defect established.'},'prior_passes':'newpipe1/subjectcleanup2/Core4/healthy6 retained exact earlier sources, no replay by author','static_result_sha256':sha(sp.read_bytes()),'MF_companion':'Root only existing Native FILE row77c1->46118, original872f preserved by author, all321/kinds/order/PIN/INVARIANT/7locks fixed','author_effects':'only2 claimed tests+ignored evidence/workflow; no product imports/pytest/Docker/native/Git/HF/index/MF','next':'Root MF single FILE companion/Rule/ledger/HF+integrated delta review/qualification/commit/PG then ONLY actual failed3; 232PASS and original1/2/4/6 held. Formal54/wholephase/physicalauth/merge/deploy OPEN'}
(E/'PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8',newline='\n');(E/'SELECTORS.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8',newline='\n')
(E/'RULE.txt').write_text('A fixture bridge must respect the original closed output/refused wire schemas. Output retains its native terminal/EOF/sealed-output proof and SHA assertions; pre-start refusal supplies no output fields or invented cleanup, and its original Runner refusal mapping requires no Root grant/descriptors and empty output. Use the authoritative reason enum exactly. Only the original correlated Runner report through the original Core consumer may retire its debt; preserve cleanup failures instead of bypassing them.\n',encoding='utf-8',newline='\n')
checkpoint={'utc':proof['utc'],'status':proof['status'],'sources':{n:{'before_sha256':expected_before[n],'sha256':expected_after[n]} for n in expected_before},'proof_sha256':sha((E/'PROOF.json').read_bytes()),'static_sha256':proof['static_result_sha256'],'selectors_sha256':sha((E/'SELECTORS.json').read_bytes()),'whole_byte_inverse_exact_both':True,'SafeBox_testfunctions':23,'SafeBox_literal_cases':101,'per_file_census':per_file,'failed_selectors':selectors,'failed_literal_cases':3,'bridge_callers_exact_same_two_Native_functions':True,'no_fake_fields_report_terminal_SHA_cleanup_or_product_change':True,'MF_companion_Root_pending':True,'next':proof['next'],'HOLD':'Source2 author frozen; no additional edits or runtime without Root release'}
(E/'CHECKPOINT.json').write_text(json.dumps(checkpoint,indent=2)+'\n',encoding='utf-8',newline='\n');assert {n:(W/n).read_bytes() for n in after}==after
print(json.dumps({'checkpoint_sha256':sha((E/'CHECKPOINT.json').read_bytes()),'sources':expected_after,'proof_sha256':checkpoint['proof_sha256'],'static_sha256':checkpoint['static_sha256'],'selectors_sha256':checkpoint['selectors_sha256'],'census':per_file,'affected_literal_cases':3},indent=2))