import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-supervisor-fork-cleanup-01a20b61'
H='bae8321900ca840ce12a69b8f150f23d4df0711e'
O=C/'.cache/integration/p6-kernel-fork-cleanup-01a20b61/repair-v1'
def git(*a):return subprocess.check_output(['git','-C',str(R),*a])
def proof():
    if git('rev-parse','HEAD').decode().strip()!=H:raise RuntimeError('Source moved')
    before=git('show',H+':deploy/router/supervisor.py')
    after=(R/'deploy/router/supervisor.py').read_bytes().replace(b'\r\n',b'\n')
    skip={'_fork_exec','_spawn_secondary','_close_spawn_owned','_SPAWN_CLEANUP_DEBT'}
    def held(raw):
        t=ast.parse(raw)
        t.body=[n for n in t.body if getattr(n,'name',None) not in skip and not (isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id in skip)]
        return ast.dump(t,include_attributes=False)
    if held(before)!=held(after):raise RuntimeError('Changed Kernel outside fork cleanup seam')
    b=next(n for n in ast.parse(before).body if isinstance(n,ast.FunctionDef) and n.name=='_fork_exec')
    a=next(n for n in ast.parse(after).body if isinstance(n,ast.FunctionDef) and n.name=='_fork_exec')
    if ast.dump(b.args)!=ast.dump(a.args):raise RuntimeError('Spawn input ABI changed')
    paths=['deploy/router/supervisor.py','tests/unit/deploy/test_supervisor_fork_cleanup.py']
    allowed={*paths,'docs/HANDOFF.md','docs/spec/lessons.md','docs/spec/mistakes-ledger.md'}
    if not set(git('diff','--name-only','HEAD').decode().splitlines())<=allowed:raise RuntimeError('Changed unowned path')
    return {'base':H,'files':{p:hashlib.sha256((R/p).read_bytes().replace(b'\r\n',b'\n')).hexdigest() for p in paths},'all_other_Kernel_AST_held':True,'Child_and_fork_argument_ABI_held':True,'debt':'tuple(kind,integer), kind fd or child, actual uncertain resource only; blocks further fork until owner process restart; never retry numeric authority','baseline':'2RED/1PASS0.12s archiveabc9b5194572834aa953cd043110d9660372eac0b70af23d7a3f5c81c5324838, ownedfreeze removed','static':'Ruff/format/normal strictMypy2 GREEN','native_or_phase_acceptance':False,'IMAGE_and_relay_pins':'Intentionally held for final Source16 owner refresh after contextual watch hooks; no whole/native on intermediate source'}
def prepare():
    if O.exists():raise RuntimeError('Preserve existing result')
    d=proof()
    rows=[('docs/HANDOFF.md','\n- **P6-KERNEL-FORK-CLEANUP-REPAIR-20261124:** measured real ownUID1000-child baseline2RED/1PASS0.12s, CRCarchiveabc9b519/ownedfreeze removed. New cleanup retires alltemporaryFDs beforehandback; failures rollbackactualbirth and close would-be returnedchannels, preserve initiating/firstclose error+secondarynotes. Only actualfstatEBADF proves nohandle; any stillopen/unknownFD or failedchildrollback is retained in _SPAWN_CLEANUP_DEBT +exception.spawn_cleanup_unconfirmed tuples(fd|child,int), blocksfutureforkuntilownerrestart, no retryFD/PIDnumbers. Child/arguments/allotherKernelAST held; original3controls +actualuncertainFD/no-newproducer control, static2GREEN. Runtime/review pending; Source16 owner retains finalKernelhooks/IMAGE/relay pinrefresh, no intermediatewhole/native/phaseacceptance.\n'),('docs/spec/lessons.md','\n- Fork handoff and cleanup (2026-11-24): keep actualchild/returnedchannels owned until every temporaryFD close is attempted. A cleanup failure must enter the original rollback path and retain the originalbody/firstclose exception; attempt siblings independently. An EIO is notabsence: only a fresh EBADF observation proves nohandle. Retain real uncertainFD/child debt, blocknewproducers and neverretry a possiblyreused number. Fixtures likewise retain pidfd anchors across subjectreap.\n'),('docs/spec/mistakes-ledger.md','\n\n## 2026-11-24: fork return escaped ownership through failing finally\n\nActual Kernelda03 ownUID1000-child baseline2RED/1PASS proves first closeEIO after successfulreturn leaves5actualFDs andunreturnedchild, while body+closeEIO replaces the initiatingOSError. OriginalCRCarchiveabc9b519 ispreserved. Close-all now precedes handback, failure rollsbackactualbirth andretainedchannels; preservefirsterror andsecondarynotes, actual EBADF-only absence, persistent realresource debt blocksnextfork. Success Child/inputABI andallotherKernelAST held. NewactualopenFD/debt control joins original3; static2GREEN, changed-sourceLinux/review stillrequired. ProductionIMAGE/relay pins remain finalSource16owner task, no intermediateacceptance.\n')]
    for rel,addition in rows:
        p=R/rel;raw=p.read_bytes();t=raw.decode('utf-8')
        if addition.strip() in t:raise RuntimeError('Repeated document result')
        if p.read_bytes()!=raw:raise RuntimeError('Concurrent writer')
        p.write_bytes((t+addition).encode('utf-8'))
    O.mkdir(parents=True)
    (O/'SOURCE-GUARD.json').write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(d))
p=argparse.ArgumentParser();p.add_argument('--repo');p.add_argument('--head');a=p.parse_args()
if a.repo:
    if Path(a.repo).resolve()!=R.resolve() or a.head!=H:raise RuntimeError('Wrong preflight source')
    if proof()!=json.loads((O/'SOURCE-GUARD.json').read_bytes()):raise RuntimeError('Actual source changed')
    print('Exact Kernel cleanup2 preflight GREEN')
else:prepare()
