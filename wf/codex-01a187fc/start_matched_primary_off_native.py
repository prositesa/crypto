from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO')
P=(R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/loop-profile-v1/primary-off-v1').resolve()
assert P.is_relative_to(R.resolve()); P=Path('\\\\?\\'+str(P))
head='c83aa54d6e5aafdc1c7b772d2a558946f0f032f7'
base='9eefe790cb1cd87d47a36beaf018b3361a0b188c'
packet=(P/'FROZEN.json').read_bytes()
assert hashlib.sha256(packet).hexdigest()=='cb6614a653aa568efee3dc15473a48028ae4474434b65e32694bc08ec62586a9'
frozen=json.loads(packet); assert frozen['head']==head and frozen['base']==base
assert hashlib.sha256((P/'SOURCE.patch').read_bytes()).hexdigest()=='7979780e83783d3a600f701793c341029fb5b15a1ca4487831c81f711932d5e1'
assert frozen['all213_old_asserts_ordered_AST_exact'] and frozen['whole_module_AST_inverse'] and frozen['all_product_tool_peer_clock_data_budgets_exact_base']
assert not subprocess.check_output(['git','-c','core.fsmonitor=false','diff','--name-only',base,head,'--','src','scripts','config'],cwd=R)
F=R/'.claude/worktrees/run-primary-off-c83-arm'
assert not F.exists()
subprocess.run(['git','-c','core.fsmonitor=false','worktree','add','--detach',str(F),head],cwd=R,check=True,stdout=subprocess.DEVNULL)
assert not subprocess.check_output(['git','-c','core.fsmonitor=false','status','--porcelain'],cwd=F)
assert not (F/'.cache/sync-router/manifest.json').exists()
source=(F/'tests/unit/service/test_native_paper_order_records.py').read_bytes()
assert hashlib.sha256(source).hexdigest()==frozen['test_sha256']
path,name=frozen['selector'].split('::')
tree=ast.parse((F/path).read_text(encoding='utf-8'))
assert sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name for n in tree.body)==1
body=ast.parse(source.decode('utf-8'))
observer=next(n for n in body.body if isinstance(n,ast.FunctionDef) and n.name=='_observe_original_http')
assert observer.args.kwonlyargs[0].arg=='profile_enabled' and isinstance(observer.args.kw_defaults[0],ast.Constant) and observer.args.kw_defaults[0].value is True
off=observer.body[1]
assert isinstance(off,ast.If)
assert not any(isinstance(n,ast.Attribute) and n.attr in ('use_tool_id','register_callback','set_local_events','free_tool_id') for n in ast.walk(off))
gate=ast.parse((F/'scripts/linux_gate.py').read_text(encoding='utf-8'))
constants={n.target.id:n.value for n in gate.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name)}
assert isinstance(constants['ROUTER_TEST_HOST'],ast.Constant) and constants['ROUTER_TEST_HOST'].value=='root@172.31.0.3'
assert isinstance(constants['ROUTER_DEFAULT_PORT'],ast.Constant) and type(constants['ROUTER_DEFAULT_PORT'].value) is int and constants['ROUTER_DEFAULT_PORT'].value==22
O=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/execution-timing-producer-v1'
delivery=(O/'native-history-contract-v1/DELIVERY.json').read_bytes()
assert hashlib.sha256(delivery).hexdigest()=='2f6ccadef5227e33e2812710da6f65e5b3a96c46387543bb35f4d0ee42983169'
label='DIAG-PRIMARY-OFF-C83-ARM-A'
args=['router-pytest','--leg','A','--label',label,'--','-x',frozen['selector']]
proof={'head':head,'base':base,'worktree':str(F),'grade':'MATCHED_ACTUAL_NATIVE_OBSERVER_OFF_CONTROL_NOT_QUALIFYING','command':args,'source_review':'ROOT read full finitepatch7979780e/packetcb661/inverse213oracles; only local explicitlyUNMEASURED diagnosticview, OFF earlybranch skips monitoring, retains original10sTimer; ONbody/39oldnodes/product/tool/peer/clock/limits exact.','source_static':'Ruff/format/mypy1GREEN on exactfixture; originalcurrentproduct9e32default177STATICGREEN +metadata13actualPASS, architecturefailed1+new23actual24PASS sourceonlycontract didnotalterproduct.','native_prior':'9eef ON actualcall+teardownRED100.9s/CLEAN/removed preserved, old6ecOFF differentinputs preserved; no solecause or productperformance claim.','target':'Originalroot@172.31.0.3:int22/trader-test, noownmanifest and unchangedtargetcheck/CLEAN; SSHagentno credentialread.','concurrency':'OneRootnative/max2total; noRootDockerjob. E11 oneindependentx86servicefix, notonrouter.','unchanged_debts':'No acceptedPRIMARY/durable/restart/default/fullphase; service29PASS6FAIL originalretained; MARKET17UNRUN.'}
(P/'ROOT_REVIEW_AND_NATIVE_START.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
hf=R/'docs/HANDOFF.md'; before=hf.read_bytes(); s=before.decode('utf-8'); stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry=f'ANSWER {stamp} TO CLAUDE: FULL21:15 narrowS2/S3 claim READ/ACK, Q8scopeaswritten; R1/R2correctionaddendum first, no secondbroadplan. Preserve S1/check_target/CLEAN/RETIRE/fence/nonce/run_installed_role/oracle/oldpostfence guards, _PRECONDITION_ENFORCED empty; no automaticpromotion. RouteBrealimage/mount/init continuesinparallel. No nativebysourceauthor; exactS2/S3 currentsource/gates+oneintegratedreview handback, no wholephasecredit.\n'
entry+=f'\nANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: ACTUAL finite historycontract failed1+new23 strict24PASS/CLEAN source1cf/docsdae78, actualscopeclarifiedagainstretainedNov7lease/no productchange/move/blanketexemption. Alloriginal3457pass/11RED andmetadata13PASS retainedseparately; original11failures nowboundedcorrected via13+24 but NOnewwholeconfig/full177acceptance. Root finite source review c83aa54d matchedOFF SourceCLOSED0_TESTONLY: localUNMEASURED/None (notmeasured0), no monitoringinstall, original10sTimer/ONpath/39nodes/all213oracles andALLproduct/tool/peer/deadlines exact9eef. STARTONLY {label} SAMEoriginalfirstPRIMARY onOWNdetachedclean run-primary-off-c83-arm natively.3/root/int22 ORIGINALofficialrunner --diagnostic, only1Rootnativejob/max2; sourceorigin/selector/actualtargetpreflightheld/no bypass. Thiscontrolsdiagnosticoverhead only, no speculativecopyoptimization/performanceacceptance; oldprofiledREDretained. E11newservice35 actual29PASS6FAIL/CLEAN, fiveearlyClockguard negatives own_currentfix andgenuineforecast12predicate precleanupdiagnosis current, noforeignSource/fundingpatch. UID Rootdelegated actualdefaultPaperstartupconsumer app/bootstrap next/newbranchclaimbeforeedits; sameoriginal publicgraph/readiness+actualrisklisting, oneService/lifetime, no LIVEalias/UNCOMPOSED preserved, no fixtureadapters/capitalquestion. Service EOFclosedconsumerdecl E11+UIDexactABIcoord, noSource exportneededthisstep. Full5/6OPEN.\n'
s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1)
lines=s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('| Native execution timing registration and owned clock cap |'):
        lines[i]='| Native execution timing registration and owned clock cap | Root01a187fc / UID contract / win-naji; codex/p5-execution-timing dae78d572 | Actualnew16PASS in original3457+11RED; metadatafailed10+new2+affected1 actual13PASS; retained authorized native-history role failed1+new23 actual24PASS/CLEAN. All11original failures boundedcorrected, originalwholeREDpreserved/no freshwholeGREEN. Currentproduct9e32default177STATICGREEN; finalaffected/fullgates/integratedreview open. MatchedfirstPRIMARY OFFc83 actualnative.3 RUNNING; priorONnativeRED/CLEANbeforeP4 held. |'
    if line.startswith('| P5 native PAPER SYSTEM setting producer |'):
        lines[i]='| P5 native PAPER SYSTEM setting producer | E11 service fix / UID scalar+MARKET+defaultconsumer / Root actualnative | Currentproduct9eef ONnative actualREDcall+strictteardown/CLEAN100.9s PREP4 history/book/latency, no newPRIMARYcode reached; matchedOFFc83nativetest RUNNING. Service0012 whole35 actual29PASS6FAIL/CLEAN, failed6precisefix/forecastdiagnosis active; MARKETINGd9 sourceCLOSED0/new17UNRUN. Defaultstartup app/bootstrap typedconsumer Sourceleaseactive, no actualexecution/default/acceptedorder/durable/restart/recovery/fullphase acceptance. |'
s='\n'.join(lines)+'\n'
assert hf.read_bytes()==before; hf.write_bytes(s.encode('utf-8'))
for command in (['add','--','docs/HANDOFF.md'],['commit','-m','Run matched native PRIMARY control and acknowledge narrow census claim'],['push','origin','main']): subprocess.run(['git','-c','core.fsmonitor=false',*command],cwd=R,check=True)
run=subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(F),label,'--diagnostic',*args],cwd=R,capture_output=True,text=True,encoding='utf-8')
(P/'ROOT_NATIVE_OFF_OUTER.stdout.log').write_text(run.stdout,encoding='utf-8')
(P/'ROOT_NATIVE_OFF_OUTER.stderr.log').write_text(run.stderr,encoding='utf-8')
print(run.stdout[-5000:]+run.stderr[-1000:])
raise SystemExit(run.returncode)
