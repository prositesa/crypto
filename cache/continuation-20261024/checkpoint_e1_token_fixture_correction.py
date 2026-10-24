from pathlib import Path
import ast
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';tree=root/'.claude/worktrees/codex-p5-e1-vocabulary';out=base/'phase5-continuation/E1-token-fixture-checkpoint'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=tree,text=True,encoding='utf-8').strip()
ready=base/'phase5-continuation/E1-ports-proposal/token-owner-correction/source-ready.json'
assert sha(ready)=='8b527b4721a6e7041dd46bd20c3b841419af28bfb6f072181175a77bb34cf30d'
data=json.loads(ready.read_text(encoding='utf-8'));file='tests/unit/execution/test_venue_ports.py'
assert not out.exists();assert git('rev-parse','HEAD')=='da812693acaffc5bcca7988d0b088d1bc0fbd43c'
assert not git('diff','--cached','--name-only');assert git('diff','--name-only')==file
for name,digest in data['source_pins'].items():assert sha(tree/name)==digest,name
old=ast.parse((base/'linux-archives/P5-E1-MODELS-SCOPE-V2/source'/file).read_bytes());new=ast.parse((tree/file).read_bytes())
target='test_only_the_real_dispatcher_home_may_construct_a_dispatch_token'
def without(m):return ast.dump(ast.Module(body=[n for n in m.body if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) or n.name!=target],type_ignores=[]))
assert without(old)==without(new)
old_fn=next(n for n in old.body if isinstance(n,ast.FunctionDef) and n.name==target)
new_fn=next(n for n in new.body if isinstance(n,ast.FunctionDef) and n.name==target)
assert [ast.dump(n.test) for n in ast.walk(old_fn) if isinstance(n,ast.Assert)]==[ast.dump(n.test) for n in ast.walk(new_fn) if isinstance(n,ast.Assert)]
out.mkdir();(out/'test.before.py').write_bytes((base/'linux-archives/P5-E1-MODELS-SCOPE-V2/source'/file).read_bytes())
p=tree/'docs/HANDOFF.md';raw=p.read_bytes();(out/'HANDOFF.before.md').write_bytes(raw)
hand=(root/'docs/HANDOFF.md').read_text(encoding='utf-8')
a=hand.index('- **Current focused successor claims');b=hand.index('- **Phase4 CLOSED',a)
hand=hand[:a]+'''- **Current source ownership:** PR10 kr4_review StageA diagnostic1path frozen8f9cd61b,
  released by successfulsync68147; six native diagnostic cases NEXT after checkpoint.
  PR15 mv14c_review actively implements ONLY2UserEvent paths perclaimda812/sync68147.
  ROOT checkpoints exact frozen paths and owns Git/shared docs. No concurrent file ownership.
  PR16merged policy0d8f68d6 received all4branches with allnon-doc Git entries exact.
'''+hand[b:]
a=hand.index('- **PR15 / Phase5 active:**');b=hand.index('- **Other ownership preserved.**',a)
hand=hand[:a]+'''- **PR15 / Phase5 active:** IDs94/write426+2OP4x10000 retained. Models/scope first
  native3be56eda:143PASS/5FAIL,1292pins unchanged/raw9dfddd79. Actual5failures are new
  test inputs supplying module labels to unchanged scanner's repository-filepath API.
  Corrected ONLYtest_venue_ports.py to5nativefilepaths+original literalEXC-6 message;
  one permitted dispatcher/four forbidden owners and all assertion conditions retained.
  All other test AST/production/scanner/scope unchanged; ROOT independent review/staticGREEN.
  NEXT immutable committed archive and ONLY5previouslyfailed cases, retain143successes.
  UserEvent/events/finalE1/fullPhase5 remain OPEN; vocabulary grants no runtime authority.
'''+hand[b:]
lines=hand.splitlines()
for i,line in enumerate(lines):
    if line.startswith('| P5 E1 models and ports |'):
        parts=line.split('|');parts[3]=' First native143PASS/5FAIL on3be56eda/raw9dfddd79. Only5fixture inputs/message corrected to unchanged scanner filepath API, testb2c5c985/source-ready8b527b47/staticGREEN/ROOTpeer. Other3models/ports+metadata exact. NEXT nativeONLY5failed cases; retain143successes. Events/finalE1 OPEN. ';lines[i]='|'.join(parts)
hand='\n'.join(lines)+'\n'
assert p.read_bytes()==raw;p.write_text(hand,encoding='utf-8',newline='\n')
subprocess.run(['git','-c','core.fsmonitor=false','add','--',file,'docs/HANDOFF.md'],cwd=tree,check=True)
assert set(git('diff','--cached','--name-only').splitlines())=={file,'docs/HANDOFF.md'}
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','test: pass repository file paths to dispatch ownership scanner'],cwd=tree,check=True)
head=git('rev-parse','HEAD');subprocess.run(['git','-c','core.fsmonitor=false','push','origin','codex/p5-e1-vocabulary'],cwd=tree,check=True)
receipt={'head':head,'one_test_pin':sha(tree/file),'root_independent_review':'exact filepath API, one allowed/four disallowed owners, all assertions and non-target AST exact','production_scanner_scope_unchanged':True,'retained_actual_passes':143,'next_native_cases':5,'original_RED_preserved':data['native_red_preserved']}
(out/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n');print(json.dumps(receipt),flush=True)
