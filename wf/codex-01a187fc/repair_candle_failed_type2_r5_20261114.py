"""Correct actual Source/test typing on immutable R4; preserve all other files."""
from pathlib import Path
import ast,hashlib,json,difflib,subprocess,os
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113';P=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1/candle-completeness-observation-producer-preflight-v1/clock-callback-issuer-remedy-r4-v1';D=P/'root-actual-failed-type2-r5-qualified-v2';xp=lambda p:Path(str(p) if str(p).startswith('\\\\?\\') else '\\\\?\\'+str(p));sha=lambda b:hashlib.sha256(b).hexdigest();env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
b=xp(P/'SOURCE_FREEZE_JOINED_CND_R4.json').read_bytes();assert sha(b)=='248d068e7ca0d9a8e028ff8560d59c4fae63e23d00d82d70159f5932ed3eb953';freeze=json.loads(b)
assert sha((TA/'P5_CANDLE_ACTUAL_FAILED_TYPE2_ROOT_CACHE_LEASE.json').read_bytes())=='a61d734efefd8ce3461779dad27db5adec171463af73ddefc5bb568e7129ad2d'
assert not xp(D).exists();xp(D).mkdir()
names=['src/trader/admin/ctl/market_source.py','tests/unit/ctl/test_stage_a_wiring.py'];old={};new={};changes={}
for n in names:
 row=freeze['files'][n];raw=xp(Path(row['path'])).read_bytes();assert sha(raw)==row['sha256'];assert sha((W/n).read_bytes())==row['physical_before']['sha256'];old[n]=raw
s=old[names[0]].decode('utf-8')
a='    if original is None:\n        return None\n    require_context()\n    reading, snapshot, corrected, published = original'
z='    if original is None or row is None:\n        return None\n    require_context()\n    reading, snapshot, corrected, published = original'
assert s.count(a)==1;s=s.replace(a,z)
a='            or raw_type(public_role) is not tuple_kind\n            or size(public_role)'
z='            or raw_type(public_role) is not tuple_kind\n            or public_role.__class__ is not tuple\n            or size(public_role)'
assert s.count(a)==1;s=s.replace(a,z);new[names[0]]=s.encode('utf-8')
s=old[names[1]].decode('utf-8')
a='from trader_domain.market_source import (\n';assert s.count(a)==1;s=s.replace(a,a+'    MarketSourcePublishStatus,\n')
a='from trader_domain.risk_intent import RiskBook, TradeIntent';assert s.count(a)==1;s=s.replace(a,'from trader_domain.risk_inputs import SeriesCompleteness\n'+a)
for a,z,count in [('market_native._market_blocked','_market_blocked',2),('market_native._SourceFamily','_SourceFamily',1),('market_native.SeriesCompleteness','SeriesCompleteness',3),('market_native.MarketSourcePublishStatus','MarketSourcePublishStatus',2)]:
 assert s.count(a)==count,(a,s.count(a));s=s.replace(a,z)
a='    body, reading, mapping = held\n    snapshot, corrected, published = mapping';assert s.count(a)==2;s=s.replace(a,'    body, reading, mapping = held\n    assert mapping is not None\n    snapshot, corrected, published = mapping')
a='    plan = _fresh_history_plan(tier, world.runtime.clock_bundle, world.runtime.clock_bundle._clock)';assert s.count(a)==2;s=s.replace(a,'    actual_clock = world.runtime.clock_bundle._clock\n    assert isinstance(actual_clock, SystemClock)\n    plan = _fresh_history_plan(tier, world.runtime.clock_bundle, actual_clock)')
a='        else:\n            if damage == "reader-code":';assert s.count(a)==1;s=s.replace(a,'        else:\n            function: object\n            if damage == "reader-code":')
a='            mutation.setattr(function, "__code__", donor.__code__)';assert s.count(a)==1;s=s.replace(a,'            assert isinstance(function, FunctionType)\n'+a)
new[names[1]]=s.encode('utf-8')
for n,raw in new.items():
 ast.parse(raw.decode('utf-8'));p=xp(D/'delivery-type-r5'/n);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
 prior_tree=ast.parse((W/n).read_text(encoding='utf-8'));after_tree=ast.parse(raw.decode('utf-8'))
 if n.startswith('tests/'):
  def funcs(t):return {x.name:ast.dump(x,include_attributes=False) for x in t.body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef))}
  original_funcs=funcs(prior_tree);r4_funcs=funcs(ast.parse(old[n].decode('utf-8')));current_funcs=funcs(after_tree);assert all(current_funcs.get(k)==r4_funcs[k] for k in original_funcs),'Root changed an existing physical test/helper beyond frozen R4'
  assert '_fresh_history_plan' in original_funcs
 changes[n]={'R4_sha256':sha(old[n]),'R5_sha256':sha(raw),'physical_before_sha256':freeze['files'][n]['physical_before']['sha256'],'bytes':len(raw)}
patch=''.join(''.join(difflib.unified_diff(old[n].decode('utf-8').splitlines(keepends=True),new[n].decode('utf-8').splitlines(keepends=True),fromfile='a/'+n,tofile='b/'+n)) for n in names);xp(D/'TYPE_ONLY_R5.patch').write_bytes(patch.encode('utf-8'))
checks={}
python=str(R/'.venv/Scripts/python.exe')
for n in names:
 p=xp(D/'delivery-type-r5'/n)
 args=[python,'-I','-B','-m','ruff','check','--no-cache','--config','pyproject.toml','--stdin-filename',n,'-']
 q=subprocess.run(args,input=p.read_bytes(),cwd=W,env=env,capture_output=True);checks[n]={'ruff_exit':q.returncode,'stdout':q.stdout.decode('utf-8'),'stderr':q.stderr.decode('utf-8')}
xp(D/'STATIC_FIRST.json').write_bytes(json.dumps(checks,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'))
print('CANDIDATE',json.dumps(changes),flush=True);print('STATIC',json.dumps(checks),flush=True)
raise SystemExit(0 if all(v['ruff_exit']==0 for v in checks.values()) else 1)
