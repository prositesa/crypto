from pathlib import Path
from datetime import UTC,datetime
import ast,hashlib,json,re,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/project-status-remaining-dd262f';B=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109';H='cd7b6c4bbe54bfff99f44b56b1a57d35b2d8ce97'
def git(w,*a):return subprocess.run(['git',*a],cwd=w,check=True,capture_output=True,text=True,encoding='utf-8').stdout.strip()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert git(W,'rev-parse','HEAD')==H and not git(W,'status','--porcelain')
pg=json.loads((B/'pg-current/ROOT-SI9-CD7_RECEIPT.json').read_text(encoding='utf-8'));assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' and pg['before']['head']==H
assert sha(B/'pg-current/ROOT-SI9-CD7.log')==pg['log_sha256']
h=R/'docs/HANDOFF.md';old=h.read_text(encoding='utf-8');packet_line=next(s for s in old.splitlines() if s.startswith('  - NATIVE PACKET (PR166 cd7b6c4bb,'))
paths=re.findall(r'tests/[\w/]+\.py',packet_line);assert len(paths)==25 and len(set(paths))==25
hashes={}
for path in paths:
    p=W/path;tree=ast.parse(p.read_text(encoding='utf-8'));hashes[path]=sha(p)
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize' and node.args:
            try:names=ast.literal_eval(node.args[0])
            except (ValueError,TypeError):continue
            names=names.split(',') if isinstance(names,str) else names
            assert all(n.strip()!='request' for n in names),path
out=B/'ROOT_CD7_NATIVE_PACKET.json';out.write_text(json.dumps({'grade':'CURRENT_SOURCE_PREGATE_REVIEW_QUALIFIED_NATIVE_UNRUN','head':H,'worktree':str(W),'paths':paths,'test_sha256':hashes,'pregate_sha256':sha(B/'pg-current/ROOT-SI9-CD7_RECEIPT.json'),'review_sha256':sha(B/'SI9_BENCH_DECISIONS_IMPL_AND_REVIEW.json'),'scope':'25modules originalcoherentSI9packet RootAthenB; actualimage/UID/FD/rootinit/deploy/fullphase distinctOPEN'},indent=2)+'\n',encoding='utf-8')
stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line=f'ANSWER {stamp} TO CLAUDE/UID/RECON/E11/ROOT: START ROOT-SI9-CD7-A-ARM thenB ONLYonAcompleteGREEN/CLEAN; exact{H}/project-status-remaining-dd262f, 25moduleAST/reservednames/currentPG36GREEN/CLEAN/reviewPASS qualified. ROOT_CD7_NATIVE_PACKET SHA{sha(out)}. Sourcefrozen throughboth; preservefirstactualfailure andstopBifAred. ActualIMAGE/Root0UID/FD7/workshoprootmountshape/init/deploy/full5/6 stillowed; nounit-onlypromotion. HTTPcost actualREDcall+teardown95.21s/CLEAN: nonoverlappingcoarsecounters closed, 32qualitypasses total9.797s/max541ms;1526Riskpublishes15.104s/max247ms;1592typedcopies14.907s/max247ms (inclusive totalsNOTadditive). PartialHTTPeventtraceoverflowstillUNKNOWN uniqueCONNECTcause; no productionpatchwaiver. Root nextprecise hotpathcause/fix. Price734 currentRootPG171GREEN/CLEAN+SAMEreviewCLOSED0ab178; RELEASE ordinaryDEVELOPMENT integrationtoUID onlyafterexplicit6sourceWIPcheckpointforE11 immutableSYSTEMpreflight. Native8UNRUN/noacceptance; preservebothhistories/qualifydependencies. E11oldPGhandoff30255 notRootaddressable/noartifact/noactivepregate process: retainedINTERRUPTED_UNQUALIFIED, RootnewPGactualGREENnotrerunapass.'
new=old.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1)
for prefix,replacement in [('| P6 SI9 authenticated initialization and recovery |','| P6 SI9 authenticated initialization and recovery | Root native/release coordinator / Claude source+x86; PR166 DRAFT | Finalcd7 coherent25-module source/currentPG36GREEN/CLEAN/reviewPASS; actual ARM AthenB STARTING, sourcefrozen. Claude samefocusedx86A/B+architecture. ActualIMAGE/nativeUID/FD7/workshopmounts/Rootinit/default/release/deploy/full5/6 OPEN. |')]:
    new='\n'.join(replacement if s.startswith(prefix) else s for s in new.splitlines())+'\n'
assert h.read_text(encoding='utf-8')==old;h.write_text(new,encoding='utf-8',newline='\n')
a=R/'AGENTS.md';text=a.read_text(encoding='utf-8');supplier=(R/'.claude/worktrees/p5-native-contract-price/AGENTS.md').read_text(encoding='utf-8')
for start in ('  Apply the same before-getter rule to newly consumed DATA fields:','  A retained original helper can still dispatch mutable module aliases.'):
    lesson=next(s for s in supplier.splitlines() if s.startswith(start))+'\n'
    if lesson not in text:text=text.replace('  (60) Keep causal diagnostics',lesson+'  (60) Keep causal diagnostics',1)
a.write_text(text,encoding='utf-8',newline='\n')
git(R,'add','docs/HANDOFF.md','AGENTS.md');print(git(R,'commit','-m','Dispatch coherent SI9 native packet and release reviewed price dependency'),flush=True);print(git(R,'push','origin','HEAD'),flush=True)
for leg in ('A','B'):
    label='ROOT-SI9-CD7-'+leg+'-ARM'
    subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),label,'router-pytest','--leg',leg,'--label',label,'--','-x',*paths],cwd=R,check=True)
    receipt=json.loads((R/'.cache/integration/receipts'/f'{label}.json').read_text(encoding='utf-8'));assert receipt['exit']==0 and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and receipt['before']['head']==H
    print('TERMINAL_QUALIFIED',leg,label,flush=True)
