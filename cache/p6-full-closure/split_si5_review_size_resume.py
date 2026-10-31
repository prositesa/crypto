import ast, hashlib, json, pathlib, subprocess, sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT=pathlib.Path('C:/Users/NSDAA/CRYPTO')
WT=pathlib.Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
E=ROOT/'.cache/p6-full-closure/si5-auth-echo-remedy-20261031/size-split-v1'
def git(*a):return subprocess.check_output(['git',*a],cwd=WT)
def run(*a):subprocess.run(a,cwd=WT,check=True)
before=git('rev-parse','HEAD').decode().strip();assert before=='b1c8c7a6e92504f674491349f3055e1c044b02e3'
name='tests/safebox/gate/test_websock.py'
raw=(E/'full45-original.py').read_bytes();suffix=(E/'five-cases-followup.fragment.py').read_text(encoding='utf-8');text=raw.decode('utf-8')
expected=text[:text.index(suffix)].rstrip()+'\n';assert (WT/name).read_bytes()==expected.encode('utf-8')
names={'test_actual_logon_signs_once_with_same_key_and_retains_exact_sent_values','test_public_auth_builder_bytes_match_single_signed_internal_frame'}
old={n.name:ast.dump(n,include_attributes=False) for n in ast.parse(text).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
new={n.name:ast.dump(n,include_attributes=False) for n in ast.parse(expected).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
assert set(old)-set(new)==names and all(old[n]==v for n,v in new.items())
assert hashlib.sha256((WT/'src/trader_safebox/gate/websock.py').read_bytes()).hexdigest()=='c75e071012ef83ca35a9c29e674b5ae471c9fa6cbfe7923a8090b746375bc633'
run(str(ROOT/'.venv/Scripts/ruff.exe'),'check','--no-cache',name)
run(str(ROOT/'.venv/Scripts/ruff.exe'),'format','--check','--no-cache',name)
h=WT/'docs/HANDOFF.md';hr=h.read_bytes();ht=hr.decode('utf-8');oldrow=next(x for x in ht.splitlines() if x.startswith('| P5 SI5 session authentication echo boundary |'))
newrow='| P5 SI5 session authentication echo boundary | ROOT01a187fc / win-naji; codex/si5-session-secret-echo | Original syntheticTLS40FAIL and full additive440PASS on3fb retained; bounded source review266c CLOSED0. Effective SI plan fef05 SAFE_BOX SIZE>200 requires real bundle split: sourcec75 and all40 actual TLS causal regressions retained exact; only two helper functions/five cases archived exact for separate test-only followup. Currentmain e7cd/Audit76 inputs qualified by pending post-architecture preflight. NEXT frozen split candidate/ARM/full x86 gate/SIZE/finalreview/PR/verifiedmerge. No dropped assertion/false fresh435PASS or phase acceptance. |'
ht=ht.replace(oldrow,newrow);anchor='| Router test container trader-test 0.1.3 (PR69) |';i=ht.index(anchor)
ht=ht[:i]+'| P5 SI5 auth helper regression followup | ROOT01a187fc / win-naji; CACHE-only deferred until fix merge | Exact last two additive test functions/five cases from b1c/40d7 preserved at si5-auth-echo-remedy-20261031/size-split-v1; all assertions/AST unchanged, prior native five passes retained only on original tree. Separate <=200-line test-only PR after repair; no product modifications or evidence loss. |\n'+ht[i:]
assert h.read_bytes()==hr;h.write_bytes(ht.encode('utf-8'))
run('git','diff','--check')
rows=git('diff','origin/main','--numstat','--','src/trader_safebox/gate/websock.py',name).decode().splitlines();count=sum(int(v) for row in rows for v in row.split('\t')[:2]);assert count<=200,rows
run('git','add',name,'docs/HANDOFF.md');run('git','commit','-m','test(si5): split helper regressions into a separate reviewable goal');head=git('rev-parse','HEAD').decode().strip();run('git','push','origin','HEAD:codex/si5-session-secret-echo')
(E/'RESULT.json').write_text(json.dumps({'head':head,'safe_box_changed_lines':count,'numstat':rows,'remaining_functions_AST_exact':True,'source_exact':True,'followup_functions':sorted(names),'followup_cases':5,'all45_preserved':True,'native_run':False,'preserved_precommit_stops':['Wrong git wrapper refused Ruff call; source not committed','PowerShell quoting refused continuation generator; no mutation']},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'safe_box_changed_lines':count,'numstat':rows,'followup_cases':5}))
