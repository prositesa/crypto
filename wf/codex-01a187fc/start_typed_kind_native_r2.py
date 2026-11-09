from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO')
P=(R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/loop-profile-v1/typed-kind-v1').resolve()
assert P.is_relative_to(R.resolve()); P=Path('\\\\?\\'+str(P))
head='c703634508100bdc561b731f61eb8008d4e42030'
packet=(P/'FROZEN.json').read_bytes(); assert hashlib.sha256(packet).hexdigest()=='8dd9893987e03113151d2409f62f6e17465e1100539a855cf76171d546e0afa1'
frozen=json.loads(packet); assert frozen['head']==head
host=(P/'HOST_QUALIFICATION.json').read_bytes(); assert hashlib.sha256(host).hexdigest()=='336ca35dc03bced212a07c3e83a167ab55ae6a44d2c7d34b0ec0165fcd130449'
assert hashlib.sha256((P/'SOURCE.patch').read_bytes()).hexdigest()=='fd7f0ce01e7cef972c9e921c20b13cd46f54d167ebc604baef8db176098da072'
assert not subprocess.check_output(['git','-c','core.fsmonitor=false','diff','--name-only','9eefe790c',head,'--','src','scripts','config'],cwd=R)
F=R/'.claude/worktrees/run-primary-typed-kind-c703-r2-arm'; assert not F.exists()
subprocess.run(['git','-c','core.fsmonitor=false','worktree','add','--detach',str(F),head],cwd=R,check=True,stdout=subprocess.DEVNULL)
assert not subprocess.check_output(['git','-c','core.fsmonitor=false','status','--porcelain'],cwd=F)
assert not (F/'.cache/sync-router/manifest.json').exists()
assert hashlib.sha256((F/'tests/unit/service/test_native_paper_order_records.py').read_bytes()).hexdigest()==frozen['test_sha256']
selector=frozen['first_actual_selector']; path,name=selector.split('::'); tree=ast.parse((F/path).read_text(encoding='utf-8'))
assert sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name for n in tree.body)==1
gate=ast.parse((F/'scripts/linux_gate.py').read_text(encoding='utf-8'))
constants={n.target.id:n.value for n in gate.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name)}
assert isinstance(constants['ROUTER_TEST_HOST'],ast.Constant) and constants['ROUTER_TEST_HOST'].value=='root@172.31.0.3'
assert isinstance(constants['ROUTER_DEFAULT_PORT'],ast.Constant) and type(constants['ROUTER_DEFAULT_PORT'].value) is int and constants['ROUTER_DEFAULT_PORT'].value==22
label='DIAG-PRIMARY-KIND-C703-R2-ARM-A'; args=['router-pytest','--leg','A','--label',label,'--','-x',selector]
proof={'head':head,'worktree':str(F),'command':args,'grade':'ACTUAL_NATIVE_FINITE_TYPE_KIND_CAUSAL_DIAGNOSTIC_NOT_QUALIFYING','Root_source_review':'Whole330line patch +FROZEN +sync3Codeproof read; returntype13 exact/Code-first UNWIND/bounded8depth40rows/no retainedargs/values/fields; elapsed exclusiveofnestedtrackedwindows NOTCPUselftime; snapshotprefix notwholecase.','HOST_mechanism':'Nine stdlib-only CP3.14.6 controls actualCLEAN; originalcollector/hooks AST extracted withoutprojectimports. Notnative/prod/performance evidence.','product_source':'Allproduct/tool/peer/61/clock/time/limits exact9eef; all213oracles held. Originalproduct9e32default177STATICGREEN reused plusfixture1statics, notfullsource/phaseacceptance.','prior_native':'ON9eef100.9sRED andmatchedOFFc83100.2sRED bothCLEAN/runremoved; no observer-onlysufficiency/no speculativeoptimization.','target':'Originalroot@172.31.0.3/int22/trader-test, absentownmanifest; originalstrictcheck_target/CLEAN, no credentialread.','concurrency':'OneRootnative/max2total, onlyE11otherdevx86.','remaining':'No acceptedP4/PRIMARY/result/restart/default/fullphase; servicecurrent34distinctdevpasses andgenuine1ROOT/time pairingfailure; MARKETHOOK17UNRUN.'}
(P/'ROOT_R2_FINITE_REVIEW_AND_NATIVE_START.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
p=R/'docs/HANDOFF.md'; before=p.read_bytes(); s=before.decode('utf-8'); stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry=f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: R2 EXACTFAILEDscope only: R1 actual45.56s initialfunding-historyTIMEOUT beforecollectorinstalled, no typekinddata; fullraw/source/CLEAN/removed saved ROOT_NATIVE_RUN1_UNREACHED_RESULT. SameSource/code/budgets, no GREENreplay/warmup/numericrelaxation or soletransientcauseclaim. ONE fresh retry toreachunmeasuredtarget; repeatedpretargetfailurewillbetriagedupstream, notlooped. ROOTfull330line c703 typed-kindtestpatchreview CLOSED0_DIAGNOSTIC_SOURCE_ONLY, actualHOSTmechanism9CLEAN withoutprojectimports/currentheadphysicalheld; no native/performancegrant. STARTONLY {label} SAMEoriginalfirstPRIMARY native.3 root/int22 ORIGINALofficialrunner --diagnostic, OWNdetachedclean run-primary-typed-kind-c703-r2-arm. Closed13types+threeactualsyncCode targets/noAwaitYield, bounded40rows/depth8/value-noretention/CodefirstglobalUNWIND, elapsedexclusiveNOTCPUselftime/prefixscope_retiredfalse. Allproduct/tool/peer61/time/limits/all213oracles exact9eef, ON+matchedOFFactualRED/CLEAN retained; thisclassifiesactualcopy/publishkinds/callerbeforeanyproductoptimization, no guessedTCP/copysolecause. Only1Rootnativejob/max2total. E11 current6905failed6only5PASS1FAIL retains34distinctpasses; originalcurrentforecast passes thenvalidate substitutescurrentRoot1 into retainedUTC/MONO0 yieldingnegativeages, exactSource/spec trace active/no foreignfix/quietproduct/Rootrebase. DefaultconsumerUID1119+E11finiteexistingprovidercofactors proceed withoriginalpublicread/lifetime/Dataonly/UNCOMPOSED, no LIVEalias/newgrant; Source/financialMath/codeheld. R1R2censusaddendum0ceb135a READ: distinctFDretirementerror beforefence/no blindreclose, optionalRECORD_ONLY neverposteffectRED; narrowS2/S3design correction ACK, source/pins/gates/integratedreviewstillrequired, S1untouched/no newnativepromotion. STOP98actualreadmeff736+sharedmemoryf771ACK stands; currentClaudeownershipuntilONEwrapup. Full5/6OPEN.\n'
s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1)
s=s.replace('exactkind/callerprobe c703source/staticonly, no performancecause inferred.','exactkind/callerprobe c703 SourceReview+HOST9CLEAN, actualnative.3 RUNNING/no performancecause inferred.',1)
assert p.read_bytes()==before; p.write_bytes(s.encode('utf-8'))
for command in (['add','--','docs/HANDOFF.md'],['commit','-m','Run bounded native copy-kind diagnosis after verified mechanism control'],['push','origin','main']): subprocess.run(['git','-c','core.fsmonitor=false',*command],cwd=R,check=True)
run=subprocess.run([sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(F),label,'--diagnostic',*args],cwd=R,capture_output=True,text=True,encoding='utf-8')
(P/'ROOT_NATIVE_KIND_R2_OUTER.stdout.log').write_text(run.stdout,encoding='utf-8'); (P/'ROOT_NATIVE_KIND_R2_OUTER.stderr.log').write_text(run.stderr,encoding='utf-8')
print(run.stdout[-5000:]+run.stderr[-1000:]); raise SystemExit(run.returncode)
