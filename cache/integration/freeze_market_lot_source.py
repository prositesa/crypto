from pathlib import Path
import ast
import copy
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-paper-market-quantity'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-fresh-startup-preflight-v1/market-lot-fidelity-v1'
def git(*args):return subprocess.check_output(['git',*args],cwd=W)
base=git('rev-parse','HEAD').decode().strip();assert base=='3283c6056'+base[9:]
files=['src/trader_domain/venue_profile.py','src/trader_domain/venue_core.py','tests/unit/sim/test_venue_profile.py','tests/unit/sim/test_venue_core.py']
old=ast.parse((Q/'ORIGINAL_venue_profile.py').read_text(encoding='utf-8'));new=ast.parse((W/files[0]).read_text(encoding='utf-8'));candidate=copy.deepcopy(new)
candidate.body=[n for n in candidate.body if not(isinstance(n,ast.FunctionDef) and n.name=='_absent_market_filter')]
klass=next(n for n in candidate.body if isinstance(n,ast.ClassDef) and n.name=='VenueProfile')
market={'market_quantity_step','market_minimum_quantity','market_maximum_quantity'}
klass.body=[n for n in klass.body if not(isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id in market) and not(isinstance(n,ast.FunctionDef) and n.name=='_market_filters')]
assert ast.dump(candidate,include_attributes=False)==ast.dump(old,include_attributes=False),'profile outside additive fields changed'
oldcore=ast.parse((Q/'ORIGINAL_venue_core.py').read_text(encoding='utf-8'));newcore=ast.parse((W/files[1]).read_text(encoding='utf-8'));inverse=copy.deepcopy(newcore)
def check_request(tree):return next(n for k in tree.body if isinstance(k,ast.ClassDef) and k.name=='VenueCore' for n in k.body if isinstance(n,ast.FunctionDef) and n.name=='_check_request')
target=check_request(inverse);before=check_request(oldcore)
with_node=next(n for n in target.body if isinstance(n,ast.With));beforewith=next(n for n in before.body if isinstance(n,ast.With))
assert len(with_node.body)==len(beforewith.body)+4
with_node.body=[with_node.body[0],*with_node.body[5:]]
assert ast.dump(inverse,include_attributes=False)==ast.dump(oldcore,include_attributes=False),'core outside added market filter changed'
for name in files[2:]:
 ot=ast.parse((Q/('ORIGINAL_'+Path(name).name)).read_text(encoding='utf-8'));nt=ast.parse((W/name).read_text(encoding='utf-8'));b={n.name:ast.dump(n,include_attributes=False) for n in ot.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
 for n in nt.body:
  if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.name in b:assert ast.dump(n,include_attributes=False)==b[n.name]
host=json.loads((Q/'HOST_NEW15_EXIT.json').read_text(encoding='utf-8'));assert host['exit']==0 and host['cases_requested']==15
checks=json.loads((Q/'HOST_STATIC.json').read_text(encoding='utf-8'));assert len(checks)==3 and all(x['exit']==0 for x in checks)
assert set(git('diff','--name-only').decode().splitlines())==set(files)
ap=W/'AGENTS.md';ab=ap.read_bytes();a=ab.decode('utf-8').replace('\r\n','\n');assert '  (65)' not in a;index=a.index('- Live coordination between assistants')
rule='  (65) Preserve distinct order-type filters from the actual listing. A MARKET quantity rule\n  must not replace the original general LOT rules or clamp a valid LIMIT order. Extend the\n  explicit profile with complete native facts, retain old wire bytes when those new facts are\n  absent, and reject unsupported/partial observations instead of inventing a step or bound.\n  Qualify the producer and its actual matching consumer; host-only logic is not native acceptance.\n'
a=a[:index]+rule+a[index:];assert ap.read_bytes()==ab;ap.write_text(a,encoding='utf-8',newline='\n')
p=W/'docs/HANDOFF.md';pb=p.read_bytes();s=pb.decode('utf-8').replace('\r\n','\n');stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC');marker='## Now (current entries only)\n\n';assert s.count(marker)==1
note=f'ANSWER {stamp} TO CLAUDE/E11/ROOT: Root claimedquantity sourceprepared oncodex/p5-paper-market-quantity. OnlyVenueProfile additiveoptionalPositive market_quantity_step/market_minimum_quantity/market_maximum_quantity (completeall3, inverseintegerstep, orderedbounds; absentNoneexcludedlegacywire) andVenueCore._check_request additionalMARKETcheck, ORIGINALgeneralLOTcheckunchanged/LIMITnoclamp. ExactWHOLEmodule ASTinverses/alloldtestbodies, originallegacylinear+inverseJSONhashes retained; new15pureprofile/matchingHOSTDIAGNOSTIC PASS0.37s onWindowsPython3.14.6, Ruff/format/mypy4GREEN. NOTnativeLinux/ARM/phaseacceptance. Existingunsupported0/Noneactualmarketfacts mustHOLDfactory, noepsilon/guessedbound. Rule65samechange. CurrentdefaultPG/meaningfulnative affected/review/actualE11factoryconsumption pending; FULL8Docker/router7 exclusive respect, no newnative. E11canconsumeexactfields onlyafterthis frozencheckpoint, controllerorigin+functionalreportwait fixstillrequired; fullMV20/PAPER/defaultfactory/5/6OPEN.\n'
s=s.replace(marker,marker+note+'\n',1);lines=s.splitlines();key='| P5 PAPER MARKET_LOT_SIZE fidelity |';idx=next(i for i,x in enumerate(lines) if x.startswith(key));lines[idx]=key+' Root01a187fc / win-naji / codex/p5-paper-market-quantity | SOURCEPREPARED twoDomainmodules/additiveexplicitMARKETtriple+check whilegeneralLOT/LIMITunchanged. WHOLEmoduleinverses/alloldtests exact, legacy2JSONhashes held.15newpurelogicHOSTWindows3.14.6PASS0.37s; Ruff/format/mypy4GREEN/Rule65. No nativeLinux/ARM/currentPG/review/producerconsumption/fullphaseacceptance yet; E11factory149 needsordinaryqualifieddependency/actualfacts. |';assert p.read_bytes()==pb;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
proof={'base':base,'whole_profile_module_inverse':'exact removeonly3annfields/newNone serializer/newvalidator','whole_core_module_inverse':'exact removeonly3localcaptures+additionalMARKETif; allgeneralchecksexact','all_original_test_bodies_exact':True,'host_tests':host,'static':checks,'scope':'Purematching/model correction; actualnativeE11producer must provide complete originalfacts. Unknown0/None not substituted. No financialdefault/moneyalgorithm/callback/rolechange. Native/currentPG/fullphaseUNRUN','new_native_cases_prepared':15,'paths':{n:hashlib.sha256((W/n).read_bytes()).hexdigest() for n in [*files,'AGENTS.md','docs/HANDOFF.md']}}
(Q/'SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
for args in [('diff','--check'),('add','--',*files,'AGENTS.md','docs/HANDOFF.md'),('commit','-m','fix: preserve explicit MARKET quantity filters without clamping LIMIT orders'),('push','origin','codex/p5-paper-market-quantity')]:subprocess.run(['git',*args],cwd=W,check=True)
head=git('rev-parse','HEAD').decode().strip();(Q/'FROZEN_HEAD.json').write_text(json.dumps({'head':head,'tree':git('rev-parse','HEAD^{tree}').decode().strip(),'native':'UNRUN'},indent=2)+'\n',encoding='utf-8');print(head,flush=True)
