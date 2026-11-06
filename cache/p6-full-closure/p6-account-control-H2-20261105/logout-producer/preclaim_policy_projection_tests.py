from pathlib import Path
import json
import runpy

ROOT=Path('C:/Users/NSDAA/CRYPTO');HERE=Path(__file__).resolve().parent
NAME='tests/unit/deploy/test_account_operation_policy_projection.py'
proof={'owner':'Root only','new_whole_test_module':NAME,'total_leased_paths':43,
 'goal':'Meaningful closed policy-row/canonical/time/approval-vs-observation controls plus explicit nativeRoot filesystem/atomic retirement/shared-directory-lock witnesses for actual publisher three P2 findings. No tautological source mirror.',
 'causal_source':'Retained Root publisher draft b185/IR8ce has real existing four-arg _publish_account_operation_policy and public accept methods; composed olddraft+solewholefixture may witness postcommit companion left-live, emptyinstallation stalecompanion, missingflock and escapedtypedexception. This is explicit pending-parent prototype, NOT pureGit/actual source approval.',
 'limits':'Ordinary tests DATA only. Native Root filesystem witness must require realLinuxRoot0 and exactnativefilesystem/FD/lock/cleanup; any fake coordinator/release metadata is declaredDATA and never actualNativeInstallation/approval/topology/phase proof. No realCLI/credentials/network/RouterOS/product mounts.',
 'runner_companion':'.cache/p6-full-closure/root_supplement.py Root-owned exact allowlisted module case only after testsfreeze; preserve immutableimage/source/prepost/cleanup guards and boundedscope. No ARM emulation or generic privilegedexecution permission.',
 'status':'Preclaim before test/runner authoring; all native/gates/independentreview/verifiedmerge/deploy/phase acceptance OPEN'}
out=HERE/'ROOT_POLICY_TEST_PREFLIGHT.json';assert not out.exists();out.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
api=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'));update,checked=api['update'],api['checked']
lines=(ROOT/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();prefix='- **P6 genuine HUMAN account LOGOUT/REMOVE producer CLAIM'
line=next(x for x in lines if x.startswith(prefix)).replace('exact42 disjoint','exact43 disjoint')
line+=(' BEFOREtestauthoring Root adds WHOLE tests/unit/deploy/test_account_operation_policy_projection.py (42to43), ROOT_POLICY_TEST_PREFLIGHT.json. '
 'Publisherdraftb185 independentIR8ce OPEN3 actualstaticP2: postcommit/empty retirement, typedexceptionboundary, missingexistingwriterflock. '
 'Retainfailedsource and prove actualoldmethod behaviours with explicitold-draft+wholefixture prototype; no missingnewAPI/nativeapproval inference. '
 'NativeRootFSMETADATAonly separateflags/case in existingRoot supplement allowlist, image/source/prepost/cleanup guards unchanged; no realCLI/credentials/RouterOS/product edits. '
 'Rootrepaircache uses existingverifiedcoordinator parentcontext+flock and conditionalexactbyte retirement; source/statics/testing/review stillOPEN.')
leaseprefix='  Exactlease (';lease=next(x for x in lines if x.startswith(leaseprefix));assert NAME not in lease
lease=lease.replace('42 paths;','43 paths;').replace('Root exact architecture companions','Root exact architecture companions + Root whole policy projection tests')[:-1]+', '+NAME+'.'
rowprefix='| P6 genuine HUMAN LOGOUT/REMOVE producer |';row=next(x for x in lines if x.startswith(rowprefix)).replace('exact42 disjoint','exact43 disjoint')
update(ROOT,checked(ROOT,'git','rev-parse','HEAD'),'docs: claim whole policy projection fault and native filesystem witnesses',[(prefix,line),(leaseprefix,lease),(rowprefix,row)],
 '- ROOT حُجز ملف فحص كامل لعيوب ناشر السياسة الثلاثة، مع فصل إثبات الملفات والأقفال الفعلي عن إثبات صلاحية المنتج. النسخة الفاشلة محفوظة؛ لا نشر أو قبول مرحلي من هذه الفحوص وحدها.')
