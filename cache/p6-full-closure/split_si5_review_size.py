import ast,hashlib,json,pathlib,subprocess,sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT=pathlib.Path('C:/Users/NSDAA/CRYPTO');WT=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO');E=ROOT/'.cache/p6-full-closure/si5-auth-echo-remedy-20261031/size-split-v1';E.mkdir(exist_ok=False)
def git(*a):return subprocess.check_output(['git',*a],cwd=WT)
def run(*a):subprocess.run(['git',*a],cwd=WT,check=True)
before=git('rev-parse','HEAD').decode().strip();assert before=='b1c8c7a6e92504f674491349f3055e1c044b02e3';assert not git('status','--porcelain').strip()
name='tests/safebox/gate/test_websock.py';p=WT/name;raw=p.read_bytes();text=raw.decode('utf-8');tree=ast.parse(text)
names={'test_actual_logon_signs_once_with_same_key_and_retains_exact_sent_values','test_public_auth_builder_bytes_match_single_signed_internal_frame'}
nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names];assert len(nodes)==2
start=min(min(n.lineno,*(d.lineno for d in n.decorator_list)) for n in nodes)
lines=text.splitlines(keepends=True);kept=''.join(lines[:start-1]).rstrip()+'\n';suffix=''.join(lines[start-1:])
old_ast={n.name:ast.dump(n,include_attributes=False) for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
new_ast={n.name:ast.dump(n,include_attributes=False) for n in ast.parse(kept).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
assert set(old_ast)-set(new_ast)==names and all(old_ast[n]==v for n,v in new_ast.items())
claim={'before':before,'phase_plan_SHA256':'fef05b2e40ea02e62e37617df66406fcff3d31e87b0574bfb7145f1d9bbddd9d','rule':'SAFE_BOX >200 changed lines must be split; commits do not split final bundle','scope':'Retain exact source plus all40 native causal TLS regression cases. Move only two additive helper functions/five cases to preserved test-only followup, not discard/weaken any assertion. No product/default/old assertion change.','owner':'ROOT01a187fc/win-naji','new_capability':False,'phase_closed':False}
(E/'CLAIM-before-code.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8');(E/'full45-original.py').write_bytes(raw);(E/'five-cases-followup.fragment.py').write_text(suffix,encoding='utf-8')
p.write_text(kept,encoding='utf-8',newline='\n')
source=WT/'src/trader_safebox/gate/websock.py';assert hashlib.sha256(source.read_bytes()).hexdigest()=='c75e071012ef83ca35a9c29e674b5ae471c9fa6cbfe7923a8090b746375bc633'
run(str(ROOT/'.venv/Scripts/ruff.exe'),'check',name);run(str(ROOT/'.venv/Scripts/ruff.exe'),'format','--check',name)
h=WT/'docs/HANDOFF.md';hr=h.read_bytes();ht=hr.decode('utf-8');old=next(x for x in ht.splitlines() if x.startswith('| P5 SI5 session authentication echo boundary |'))
new='| P5 SI5 session authentication echo boundary | ROOT01a187fc / win-naji; codex/si5-session-secret-echo | Original syntheticTLS40FAIL and full additive440PASS on3fb retained; bounded source review266c CLOSED0. Effective SI plan fef05 SAFE_BOX SIZE>200 requires real bundle split: sourcec75 and all40 actual TLS causal regressions retained exact; only two helper functions/five cases archived exact for separate test-only followup. Currentmain e7cd/Audit76 inputs qualified by pending post-architecture preflight. NEXT frozen split candidate/ARM/full x86 gate/SIZE/finalreview/PR/verifiedmerge. No dropped assertion/false fresh435PASS or phase acceptance. |'
ht=ht.replace(old,new);anchor='| Router test container trader-test 0.1.3 (PR69) |';i=ht.index(anchor)
ht=ht[:i]+'| P5 SI5 auth helper regression followup | ROOT01a187fc / win-naji; CACHE-only deferred until fix merge | Exact last two additive test functions/five cases from b1c/40d7 preserved at si5-auth-echo-remedy-20261031/size-split-v1; all assertions/AST unchanged, prior native five passes retained only on original tree. Separate <=200-line test-only PR after repair; no product modifications or evidence loss. |\n'+ht[i:]
assert h.read_bytes()==hr;h.write_bytes(ht.encode('utf-8'))
run('git','diff','--check')
rows=git('diff','origin/main','--numstat','--','src/trader_safebox/gate/websock.py',name).decode().splitlines();count=sum(int(v) for row in rows for v in row.split('\t')[:2]);assert count<=200,rows
run('git','add',name,'docs/HANDOFF.md');run('git','commit','-m','test(si5): split helper regressions into a separate reviewable goal');head=git('rev-parse','HEAD').decode().strip();run('git','push','origin','HEAD:codex/si5-session-secret-echo')
(E/'RESULT.json').write_text(json.dumps({'head':head,'safe_box_changed_lines':count,'numstat':rows,'remaining_functions_AST_exact':True,'source_exact':True,'followup_functions':sorted(names),'followup_cases':5,'all45_preserved':True,'native_run':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'safe_box_changed_lines':count,'numstat':rows,'followup_cases':5}))
