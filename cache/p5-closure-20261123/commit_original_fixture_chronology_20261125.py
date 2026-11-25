from pathlib import Path
import ast, hashlib, importlib.util, json

R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO'); C=Path('C:/Users/NSDAA/CRYPTO'); A=C/'.cache/integration/p5-continuity-20261124'
BASE='f0889d90ded887f698960fea8edbcf5a1926bc21'
names=['tests/integration/execution/child_core.py','tests/integration/execution/filled_core.py','tests/integration/execution/parent_fills.py','tests/sim/campaign_support.py']
def mod(name,path):
 s=importlib.util.spec_from_file_location(name,path); o=importlib.util.module_from_spec(s); s.loader.exec_module(o); return o
g=mod('chronology_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py'); c=mod('chronology_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==BASE
owned=names+['docs/HANDOFF.md','docs/evidence/phase-5/report.md','docs/spec/mistakes-ledger.md']
assert set(names)<=set(g.git(R,'diff','HEAD','--name-only').splitlines())<=set(owned)
D=A/'original-fixture-chronology-20261125'; D.mkdir(exist_ok=False)
before={n:g.runner(['git','-C',str(R),'show',BASE+':'+n]).stdout for n in names}; after={n:(R/n).read_bytes() for n in names}
for label,values in [('before',before),('candidate',after)]:
 for n,data in values.items():
  p=D/label/n; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(data)
patch=g.runner(['git','-C',str(R),'diff','--',*names]).stdout; (D/'candidate.patch').write_bytes(patch)
# Preserve every other original definition, including final physical cancellation oracles.
allowed={'tests/integration/execution/child_core.py':{'open_risk'},'tests/integration/execution/filled_core.py':{'commit_actual_fill','main'},'tests/integration/execution/parent_fills.py':{'FilledParentVenue'},'tests/sim/campaign_support.py':{'fresh_ioc_race','submit_resting_entry'}}
for n in names:
 def retained(data):
  tree=ast.parse(data); tree.body=[x for x in tree.body if not isinstance(x,(ast.Import,ast.ImportFrom)) and not (isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and x.name in allowed[n])]; return ast.dump(tree,include_attributes=False)
 assert retained(before[n])==retained(after[n]),n
tree=ast.parse(after[names[0]]); fn=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='open_risk'); fn.args.kwonlyargs.pop(); fn.args.kw_defaults.pop(); hits=[x for x in fn.body if isinstance(x,ast.If) and isinstance(x.test,ast.Name) and x.test.id=='clock_step_ns']; assert len(hits)==1; fn.body.remove(hits[0]); assert ast.dump(tree,include_attributes=False)==ast.dump(ast.parse(before[names[0]]),include_attributes=False)
status='Originalf088 runs terminal and archived: officialA campaign2 1PASS(oldIOC)/1FAIL(newEX18), b4cf1428; diagnosticRC20/RC28/filled 3FAIL,045bf7ac; native originalFill1FAIL95.23s,8e8bb2a7. Exact old finite observer e7 actual294events/0drops, nativeRED95.80s/8d5640b4; postfailure deadline -31ms is non-atomic and does NOT prove original failed operand or isolated improvement. Prior6ed genuine recovery+CPC3PASS and CoverDATA1 retained. Fix ONLY newly introduced fixture preconditions: count PRIMARY rather than real leverage-setting dispatch; allow verification debt while actual GTC is open but retain original zero-debt/audit check AFTER cancel; advance both actual simulated exchange/consumer clocks1ms for genuinely later STREAM fill after QUERY NEW and preserve this persisted time on restart. Original OMS ordering/real deadlines/old default child path unchanged. Missing original resting-entry market-gap cancellation Source7-v2 cache returned with F1-F4 repairs, SAME delta review pending, runtimeUNRUN. All18 phase exits, full gates/mutations/merge/release/deploy remainOPEN.'
for rel,prefix in [('docs/HANDOFF.md','- **Current P5 source:**'),('docs/evidence/phase-5/report.md','Current checkpoint (')]:
 p=R/rel; rows=p.read_text(encoding='utf-8').splitlines(keepends=True); i,=[i for i,row in enumerate(rows) if row.startswith(prefix)]; rows[i]=('- **Current P5 source:** ' if rel.endswith('HANDOFF.md') else 'Current checkpoint (2026-11-25): ')+status+'\n'; p.write_text(''.join(rows),encoding='utf-8',newline='\n')
p=R/'docs/spec/mistakes-ledger.md'; text=p.read_text(encoding='utf-8'); title='### P5-READ-REAL-ORDER-STATE-AND-CHRONOLOGY-BEFORE-FIXTURES-20261125'
assert title not in text
p.write_text(text+'\n\n'+title+'\n\nNew RC20 wrongly required the whole machine empty after genuine leverage setup; EX18 wrongly required zero verification debt before canceling a genuinely ACKED resting entry. Count actual PRIMARY work and keep original closure/audit oracle after actual cancel. Filled-kill fixture emitted a later STREAM FILLED at the same frozen exchange millisecond as QUERY NEW; the real OMS correctly retained QUERY priority and required its effect handler. Advance both simulated clocks one millisecond before the actual Fake.fill/decoder and preserve that persisted chronology on the new child; do not weaken OMS or fabricate events. Save original RED archives and before/candidate bytes, assert every other definition and default child AST held. Cheap staged lint precedes the shared official frozen gate.\n',encoding='utf-8',newline='\n')
c.pipeline(R,'test: use actual primary state and ordered fill chronology',owned,None,g.runner,expected_head=BASE)
head=g.git(R,'rev-parse','HEAD'); proof={'base':BASE,'head':head,'clean':not g.git(R,'status','--porcelain'),'paths':[{'path':n,'sha256':hashlib.sha256(after[n]).hexdigest()} for n in names],'retained_definitions_AST_equal':True,'default_open_risk_inverse_AST_equal':True,'runtime':False}
(D/'source-proof.json').write_text(json.dumps(proof,indent=2)+'\n')
p=A/'current-v7.json'; v=json.loads(p.read_text()); v.update(p5_root_head=head,p5_current_root_code_head=head,p5_original_fixture_chronology_union=proof); v['p5_carrier_pr'].update(head=head,push_state='COMMITTED_PUSH_PENDING'); v['p5_f088_runs']={'source_head':BASE,'all_terminal':True,'official_A':'1PASS1FAIL/b4cf14281999093bb87df8921a0a7f0870f1994b825359089da410df5d3e251c','new3_B':'3FAIL/045bf7aca68c5d6ff202ed774dfb359526ff558a01b41886583c78266b3c3cee','native_B':'1FAIL/8e8bb2a77a7cf25fc941a392bc63259378fed1cfd98090b24f663177fbd90d62','finite_original_observer':'1FAIL/8d5640b4794e4d9d118bab7d089f33ba8cc58d12d091d176291f1062873dd430','all_owned_frozen_removed':True}; v['p5_current_diagnostics']['all_terminal']=True; v['p5_live_runtime_jobs']=0; p.write_text(json.dumps(v,indent=2)+'\n')
g.runner(['git','-C',str(R),'push','origin','HEAD:claude/p5-path-merge']); v=json.loads(p.read_text()); v['p5_carrier_pr']['push_state']='PUSHED'; p.write_text(json.dumps(v,indent=2)+'\n'); print(json.dumps(proof))
