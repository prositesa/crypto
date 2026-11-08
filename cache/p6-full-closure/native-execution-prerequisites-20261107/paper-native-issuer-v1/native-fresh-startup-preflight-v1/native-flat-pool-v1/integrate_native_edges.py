from pathlib import Path
import ast
import datetime
import hashlib
import json
import re
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
ROOT=Path(__file__).parent
Q=ROOT/'financial-edge-controls-v1'
BASE='932c6c6545c452ddb660ea239b7642511db15a7c'
P='tests/unit/sim/test_native_allocation.py'
def git(*args):return subprocess.run(['git',*args],cwd=W,check=True,capture_output=True).stdout
def sha(raw):return hashlib.sha256(raw).hexdigest()
def save(name,value):(Q/name).write_text(json.dumps(value,indent=2),encoding='utf-8')
assert git('rev-parse','HEAD').decode().strip()==BASE and not git('status','--porcelain')
Q.mkdir(parents=True,exist_ok=True)
before=(W/P).read_bytes();draft=(ROOT/'NATIVE_ALLOCATION_REMAINING_TEST_DRAFT.py').read_bytes()
(Q/'ORIGINAL_test.py').write_bytes(before);(Q/'ORIGINAL_DRAFT.py').write_bytes(draft)
save('PRECODE_CLAIM.json',{'utc':datetime.datetime.now(datetime.UTC).isoformat(),'base':BASE,'owner':'E11/e11_takeover/win-naji SAME149','lease':'Existing whole NEW test_native_allocation.py in exact native-flat 10source+5test lease; only new control nodes/import Fraction','goal':'Original native-flat economic obligations: funding once without invented principal; exact computed liquidation cost; bankruptcy gap2/debt; original outer transaction rollback then same-ID retry','scope':'5 new actual Core DATA cases; original ManualClock explicitly binding/arithmetic only. No Source/funding observation/actor/ENTRY authority, no product edit.','retained':'All original8 native allocation function nodes and passed22/profile31 evidence; firstGENESIS1 prepared exact201 remains unexecuted/queued afterClaude release','plans':'Same existing P5d89/MVa7 clauses/per-native fee/principal/cash conservation, not later expansion','draft_sha256':sha(draft),'next':'Append exact existing draft nodes to owned module, whole-old-node inverse/statics/defaultPG then later Root native5 resource turn; no native duringClaudeexclusive.'})
hf=W/'docs/HANDOFF.md';text=hf.read_text(encoding='utf-8');(Q/'HANDOFF_BEFORE.bin').write_bytes(hf.read_bytes())
now=re.search(r'^E11 SAME149 initial risk-read ordering.*?(?=\n\n)',text,re.M|re.S);assert now
replacement=now.group(0)+' CLAIM SAMElease financial-edge TESTONLY5 controls in wholeowned test_native_allocation.py during nativeHOLD: fundingonce/principal, computedliquidationcost, bankruptcygap2/debt, outerrollback+sameIDretry. Product0, original8ASTretained; new5UNRUN. GENESIS201/native1 preserved; no Source authority or phaseupgrade.'
text=text[:now.start()]+replacement+text[now.end():]
assert text.count('prior22+profile31PASS retained. HealthyGR1/fullfactory/5/6OPEN. |')==1
text=text.replace('prior22+profile31PASS retained. HealthyGR1/fullfactory/5/6OPEN. |','prior22+profile31PASS retained. TESTONLYfinancialedge5 claimed/UNRUN duringnativeHOLD, original8held/product0. HealthyGR1/fullfactory/5/6OPEN. |')
hf.write_text(text,encoding='utf-8');git('diff','--check');git('add','--','docs/HANDOFF.md');git('commit','-m','Claim remaining native flat funding and liquidation control preparation')
claim=git('rev-parse','HEAD').decode().strip();git('push','origin','codex/p5-native-paper-issuer')
save('CLAIM_COMMIT.json',{'head':claim,'test_and_product':'EXACT932c','precode_sha256':sha((Q/'PRECODE_CLAIM.json').read_bytes())})
source=draft.decode('utf-8');tree=ast.parse(source)
nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef)]
assert len(nodes)==4
functions=[]
lines=source.splitlines(keepends=True)
for node in nodes:
    start=min([node.lineno]+[n.lineno for n in node.decorator_list])-1
    functions.append(''.join(lines[start:node.end_lineno]).rstrip())
current=before.decode('utf-8');assert 'from fractions import Fraction' not in current
current=current.replace('from decimal import Decimal','from decimal import Decimal\nfrom fractions import Fraction',1)
current=current.rstrip()+'\n\n\n'+'\n\n\n'.join(functions)+'\n'
(W/P).write_bytes(current.encode('utf-8'))
save('EDIT_CHECKPOINT.json',{'claim':claim,'status':'TESTONLY_EDGE5_WIP_STATICS_UNRUN','new_nodes':[n.name for n in nodes],'test_sha256':sha((W/P).read_bytes())})
print(json.dumps({'claim':claim,'path':str(Q),'new_functions':len(nodes),'new_cases':5,'native':0},indent=2))
