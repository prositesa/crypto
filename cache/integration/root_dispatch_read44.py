from pathlib import Path
import ast
import hashlib
import json
import subprocess
from datetime import UTC, datetime
R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p5-native-paper-actor'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-read-v1/actor-union-v1'
proof=json.loads((Q/'SOURCE_UNION_PROOF.json').read_text(encoding='utf-8'))
pg=json.loads((Q/'PG_F92A094E3_RESULT.json').read_text(encoding='utf-8'))
packet=json.loads((Q/'NATIVE44_COMMAND_PROPOSAL.json').read_text(encoding='utf-8'))
def git(*args): return subprocess.check_output(['git','-C',str(W),*args])
head=git('rev-parse','HEAD').decode().strip()
assert pg['head']==packet['source_head']=='f92a094e3b57f99612adb5b1158d4886c6499545'
assert head=='8d27e1f52cb5b2354dff23a88adb266f837f6bc7'
assert git('diff','--name-only',pg['head'],head).decode().splitlines()==['docs/HANDOFF.md']
stop=Q/'ROOT_INITIAL_DISPATCH_PREFLIGHT_STOP.json'
stop.write_text(json.dumps({'grade':'STOP_BEFORE_NATIVE_OR_READY_WRITE', 'reason':'actual HEAD differs from PG head; first dispatch refused before source qualification', 'expected_source':pg['head'], 'actual':head, 'resolution':'independently verify complete commit delta only docs/HANDOFF.md; all gate input hashes and tools held, current carrier qualifies for evidence reuse; no repeated PG needed'},indent=2)+'\n',encoding='utf-8',newline='\n')
assert not git('status','--porcelain').strip()
assert pg['returncode']==0 and pg['identity_held']
assert hashlib.sha256(Path(pg['log']).read_bytes()).hexdigest()==pg['log_sha256']
for path,sha in proof['sha256'].items(): assert hashlib.sha256((W/path).read_bytes()).hexdigest()==sha
for path,sha in packet['tool_build_pins'].items(): assert hashlib.sha256((W/path).read_bytes()).hexdigest()==sha
actual=set(git('diff','--name-only','5a2a01a530abc11c5284386e85fe9ac26e635142','HEAD','--','src','tests').decode().splitlines())
assert actual==set(proof['source_path_delta_vs_actor'])
for path in actual: assert (W/path).read_bytes()==git('show','633ff7e9e984e4e2c9f3525e3efd413669427d78:'+path)
for selector in proof['new_native_ordered_arguments']:
    path,*name=selector.split('::'); tree=ast.parse((W/path).read_text(encoding='utf-8'))
    if name: assert any(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name[0] for n in tree.body)
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize' and node.args and isinstance(node.args[0],ast.Constant) and isinstance(node.args[0].value,str): assert 'request' not in node.args[0].value.replace(' ','').split(',')
doc={'grade':'QUALIFIED_INTEGRATION_REUSE_CLOSED0_SOURCE_ONLY', 'head':head, 'gate_head':pg['head'], 'carrier_delta':'independently verified only docs/HANDOFF.md', 'source_exact633_oldproducts_tests_exact5a2':True, 'accepted_financial6e1_held':True, 'review_evidence':'ROOT_READ_INTEGRATED_REVIEW_CLOSED0_SOURCE d441af4e4c2629a62880f2bf879e2b4bad97897d7c2d64da578e22f94a2e82c7; unchanged0679admissionreview8538a8ac; unchangedentryreview3f98cf6a', 'current_pregate':'GREEN171 clean matching all actualinputs; log digest verified', 'selector_AST_and_reserved_names':'qualified', 'first':'originalfailedH3-M04 before new12/read24publication7admission', 'count':44, 'excluded':'whole slowkernel7; no original31/38 replay', 'native':'UNRUN', 'phase_acceptance':False}
p=Q/'ROOT_UNION_READ44_QUALIFICATION.json'; p.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf-8',newline='\n'); sha=hashlib.sha256(p.read_bytes()).hexdigest()
h=R/'docs/HANDOFF.md'; old=h.read_text(encoding='utf-8'); stamp=datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line=f'ANSWER {stamp} TO UID/E11/RECON/CLAUDE/ROOT: RootcurrentREADunionf92/HFcarrier8d27 independentlyqualifiedwholeactualdelta exactreviewed633/allotherproducts-tests5a2/acceptedfinancial6e1held/sourcehashes/toolpins/selectorsAST; ROOT_UNION_READ44_QUALIFICATION SHA{sha}. InitialHEADguard correctlySTOPPED beforelaunch; entire8d27delta onlyHF verified/currentPG GREEN171/CLEAN/actualinputs held; reuseclosed633/0679/entrysource reviews, no redundant sourcegate. START ONLY ROOT-PAPER-READ44-8D27-ARM originalfailedH3-M04 FIRST then12newREAD+24publication+7admission previouslyuncollected, -x/frozen8d27. NO slowkernel31/38 replay, no nativephaseacceptance. E11actualmarketrootchangepreflight/Reconhistoricalproducer/ClaudeSI9+7Fcontinue.'
ack=f'ANSWER {stamp} TO CLAUDE: Read FULL23:15 NativeOperatingReader02604 delivery, boundedsource inventoryreceived; genuineHub/Clock globalquality andunknownoperatingfacts correct scope. I retain Rootconsumer integration inexecution_bootstrap/runtime_inputs, serialized withUID READcurrentunionfrozen44native. Send exactwhole source/test/mutation/sourceidentity receipt and native9 selectors; no freshDocker/native whileyour7F realclocklegs active. Actualfourfacts/APPROVEDPAPER stillOPEN; no defaultfavourablefact. SI9engineeringACK c49baf55/source+healthimagelease alreadypushed7cfe, init authoring RELEASED now/minimalactualkeyproducerABI proposal only asstated. No newuserdecision.'
new=old.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n\n'+ack+'\n',1); assert h.read_text(encoding='utf-8')==old; h.write_text(new,encoding='utf-8',newline='\n')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True); subprocess.run(['git','commit','-m','Qualify coherent PAPER read union and dispatch uncollected native scope'],cwd=R,check=True); subprocess.run(['git','push','origin','HEAD'],cwd=R,check=True)
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(R/'_wf/codex-01a187fc/watch_inbox.py'),'--ack'],cwd=R,check=True)
print('ROOT_QUALIFIED',sha,flush=True)
argv=[x.replace('ROOT-PAPER-READ44-F92-ARM','ROOT-PAPER-READ44-8D27-ARM') for x in packet['command_argv']]
subprocess.run(argv,cwd=R,check=True)
