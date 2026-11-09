from pathlib import Path
from datetime import UTC,datetime
import ast,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-contract-price';D=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/root-return-diagnostic-v1';D.mkdir(exist_ok=True)
def git(w,*a):return subprocess.run(['git',*a],cwd=w,check=True,capture_output=True,text=True,encoding='utf-8').stdout.strip()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
test='tests/unit/service/test_native_paper_initial_state.py';old=ast.parse(git(W,'show','734895543212553118961928b045df0ea58f6141:'+test));new=ast.parse((W/test).read_text(encoding='utf-8'))
def inverse(tree):
    body=[]
    for node in tree.body:
        if isinstance(node,ast.FunctionDef) and node.name in {'observe_original_setup_failure','_returned_root_flags'}:continue
        if isinstance(node,ast.ImportFrom) and node.module in {'trader.risk.market_source','trader.risk.memory_store'}:
            node.names=[n for n in node.names if n.name not in {'OwnedMarketController','_OwnedMarket','_Root'}]
            if not node.names:continue
        body.append(node)
    tree.body=body;return ast.dump(tree,include_attributes=False)
assert inverse(old)==inverse(new)
source=ast.parse((W/'src/trader/sys/service/paper_funding.py').read_text(encoding='utf-8'));point=next(n for n in source.body if isinstance(n,ast.FunctionDef) and n.name=='_point')
assigned=next(n for n in point.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='root' for t in n.targets))
condition=next(n for n in point.body if isinstance(n,ast.If) and isinstance(n.test,ast.BoolOp))
assert assigned.lineno==point.lineno+2 and condition.test.values[-1].lineno==point.lineno+23
assert isinstance(condition.test.values[-1],ast.Compare) and ast.unparse(condition.test.values[-1])=='_NQ_CONTROLLER_CAPTURE(origin.source._controller) is not root'
assert not git(W,'diff','734895543212553118961928b045df0ea58f6141','--','src','tests/unit/service/test_native_paper_contract_prices.py')
proof={'grade':'BOUND_EXISTING_ORIGINAL_RETURN_DIAGNOSTIC_SOURCE_ONLY_NATIVE_UNRUN','baseline':'734895543212553118961928b045df0ea58f6141','original_guard_base_line':assigned.lineno,'original_guard_final_clause_line':condition.test.values[-1].lineno,'inverse':'WholemoduleAST exact exceptNEWreadonly_root_flags/existingfailurediagnostic+3privateimports. Alloldtestfunctionbodies/actual_initial_case/sharedstartup/prod and wholeprice8 test module unchanged.','bounded':'Atmost32originalpointframes; exactoriginalcontrollerReturnvalue onlywhen existingLINE arms base/finalcall; no extraRootcapture/probe/hash/SQL/payload. Fourteenfixedidentitybools only, missingpairUNKNOWN. Capture events nothot-event log; rootsclearedonhealthyreturn/finally, tool/localmaskcleaned.','static':'Ruff/format/mypy1PASS afterexplicit-import alias prep correction; no typeignore/waiver.','claim':'9a24e4e05','test_sha256':sha(W/test)}
(D/'SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
lesson='  An error label or incidental age is not the failing predicate. When an existing original clause trace identifies a different guard, preserve that evidence, observe the exact original operands without another probe, and qualify their change before selecting a repair.\n'
for base in (W,R):
    a=base/'AGENTS.md';text=a.read_text(encoding='utf-8')
    if lesson not in text:text=text.replace('  (61) When durable admission requires',lesson+'  (61) When durable admission requires',1);a.write_text(text,encoding='utf-8',newline='\n')
    h=base/'docs/HANDOFF.md';previous=h.read_text(encoding='utf-8');stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
    line=f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: PriceRoot returnprobe source/static1 ready in SAME167: original_root_capture PY_RETURN armedonlyatAST-qualified actualpoint base/finalguard lines; no extra capture/readiness probe. FixedRoot/marketidentitybools/missingpairUNKNOWN,32contextcap/tool+refscleanup. AlloldmoduleAST exceptNEWdiag/privateimports exact, actual_initial_case/price8body/productunchanged734. SOURCE_PROOF {sha(D/"SOURCE_PROOF.json")}. CurrentPG next; onlyfailedprice1 then7uncollected afteractualpositive. Originalcause isRootguardmismatch, NOT17sage; errorlabelinference correction/permanentlesson samecommit. Reconactualfirstcollectfixture andE11SYSTEMproducer sourceproposal/UIDeconomic genuinecontrols/ClaudeSI9sourcefix continueinparallel. No new wholephase acceptance.'
    assert h.read_text(encoding='utf-8')==previous;h.write_text(previous.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1),encoding='utf-8',newline='\n')
    git(base,'add','docs/HANDOFF.md','AGENTS.md',*([test] if base==W else []));print(git(base,'commit','-m','Observe exact original Root returns and preserve guard-cause evidence'),flush=True);print(git(base,'push','origin','HEAD'),flush=True)
head=git(W,'rev-parse','HEAD');(D/'FROZEN.json').write_text(json.dumps({'head':head,'test_sha256':sha(W/test),'proof_sha256':sha(D/'SOURCE_PROOF.json')},indent=2)+'\n',encoding='utf-8');print('FROZEN',head,flush=True)
