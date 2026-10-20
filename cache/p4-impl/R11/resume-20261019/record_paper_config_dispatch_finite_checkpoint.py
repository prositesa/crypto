from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,subprocess
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3];sha=lambda b:hashlib.sha256(b).hexdigest()
def git(*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=ROOT).decode().strip()
assert git('rev-parse','HEAD')==git('rev-parse','origin/main')=='1a8ae57229c5145354f02402f30d34432a328f3b'
f=json.loads((HERE/'paper-config-dispatch-test-repair-final-freeze.json').read_bytes());assert len(f['files'])==945
for n,m in f['files'].items():assert sha((ROOT/n).read_bytes())==m['sha256'],n
assert set(git('diff','--name-only').splitlines())=={'src/trader/risk/paper_config.py','src/trader/admin/ctl/virtual_account.py','tests/unit/ctl/test_paper_config_wiring.py'}
epath=HERE/'paper-config-dispatch-root-finite-runtime-evidence.json';eraw=epath.read_bytes();e=json.loads(eraw)
assert e['windows']['passed']==363 and e['linux']['passed']==472 and e['all945CurrentMatchFinalFiniteFreeze'] and e['featureAccepted'] is False
stamp=datetime.now(timezone.utc).isoformat();marker='ACTIVE SAME R11 repaired-dispatch finite checkpoint'
note=f'''- {marker} {stamp}; win-naji/main/Codex01a15a21.
  ACTUAL same3claimedpaths repair after1a8ae572 claim+normalSYNC0; rootadoption5777dc52.
  Productionriskb4ddcf40/native15ef99ac; final nativeTestd4b20f9d.
  Final API amendmentv6 de19bdf0 +pins6d1bfa7f; no new tasklane/productrule.
  Original320fullgate GREEN23316/leg is historicalONLY due knownRED91cdbce1:
  actualtransport donor previously ran and returned unactivated Runtime.
  Repaired actualdiagnostic run0001 GREEN: healthy ACTIVE, attackREJECTED,
  fakeactivationcalls0, actualHTTP1+1, borrowedtransportopen, both945exact.
  Diagnosticreceipt942b31f7; originalRED/raw320/firstreader artifacts preserved.
  Windows363PASS/1exactknownProactorDESELECT reused; Linuxfocused run0002
  472PASS/noFAIL/ERROR/SKIP/DESELECT, including72newnativefile cases (30prior+42new),
  31oldnativefile+363shared+1Windowsdebt+5architecture. Common new21 unchanged.
  First newfocusedLinux run0001 RED470PASS/2FAIL retained: new metadata-loader
  tests dereferenced bundle after genuine earlyguard rejected beforeconstruction.
  ONLYsame newfunction2params corrected to anchored exactexception/oneactualmutation/
  no bundle; zero donor/HTTP and open borrowedtransport assertions retained.
  First Ruffrawregex RED retained; one rawliteralprefix repair ASTidentical,
  strictmypy1PASS reused, finalRuff/formatPASS. Source2never changed for testrepair.
  Allother testfunctionbytes/globals/signatures/decorators including_args exact.
  Windowsrawproof pins original75f test bytes; explicitamendad815d315 and
  staticreferenceaudit a4343eff justify no repeated363tests. Module absent
  recordedmaps/selectors/collected; originalplugin is NOT full sys.modules inventory.
  Linuxnew945freeze26c6f19f/current EXACT; Windowsold945freeze98126ecd had ONLY
  amended unselected nativeTest drift. Do not relabel oldWindows945 ascurrent.
  Rootfinite evidence {sha(eraw)[:12]}; all945at eachrealrun beforeafter exact.
  Actual3canonicalRuff/format/mypyPASS +whole-sourceHYG1PASS after productapply;
  test-only strictmypy+ASTequivalence/finalRuff evidence separate. No ledger edits.
  Held original owner dispatch/core/preflight, stable storage/fields/graph shadows,
  original register/activate/validator and prebound rawstorage finalizer now used.
  Finalizer never calls changed finish/getter/setter; alive/stage preflight beforegetters.
  SameRoot7/Book5, finalsigningmatch[2]<cap_ns, offlockheavycopies, wholeRootCAS,
  originalgenesis/economics, duplicate-first/stickyclose and no reload unchanged.
  NEXT committhis source3+HF checkpoint+normalSYNC0, freeze current945 atnewHEAD,
  authoritative full gate --label R11-PAPER-CONFIG-CUSTODY (fresh run0002).
  Freshfullgate+finitev4readback+exactselectedpublication STILL PENDING.
  FullR11/ENTRY/effective18P/FeeSource/feeage/guard/recheck/durability INCOMPLETE;
  independent signing-negative afterhealthygenesis SAMEloop and genuine positiveABA
  remain coverageDEBT; nextprojection proposalv3 is unadopted until thisgateaccepted.

'''
backup=HERE/('paper-config-dispatch-finite-before-'+stamp.replace(':','').replace('.',''));backup.mkdir();records=[]
def write(p,new,old):
 assert p.read_bytes()==old,'concurrent shared update'
 (backup/(('memory-' if p.parent.name=='memory' else '')+p.name)).write_bytes(old)
 assert p.read_bytes()==old,'concurrent update beforewrite'
 p.write_bytes(new);records.append({'path':str(p),'before':sha(old),'after':sha(new)})
p=ROOT/'docs/HANDOFF.md';old=p.read_bytes();assert marker.encode() not in old
anchor=b'- ACTIVE SAME R11 owner-dispatch repair claim ';assert old.count(anchor)==1
pos=old.index(anchor);new=old[:pos]+note.encode()+old[pos:]
a=b'ACTIVE SAME owner-dispatch repair3claimedpaths, v11 UNAPPLIED; historical320 fullgate GREEN23316/leg but real dispatch diagnostic RED91cdbce1 blocks acceptance; claimcommit+SYNC then rootapply/statics/regression/newfocused/newgate;'
# The actual current board uses the original concise wording, matched literally below.
a=b'ACTIVE SAME owner-dispatch repair3claimedpaths, v11 UNAPPLIED; historical320 fullgate GREEN23316/leg but real dispatch diagnostic RED91cdbce1 blocks acceptance; claimcommit+SYNC then rootapply/statics/regression/newfocused/newgate;'
oldboard=b'ACTIVE SAME owner-dispatch repair3claimedpaths, v11 UNAPPLIED; historical320 fullgate GREEN23316/leg but real dispatch diagnostic RED91cdbce1 blocks acceptance; claimcommit+SYNC then rootapply/statics/regression/newfocused/newgate;'
# Resolve the exact existing board clause without rewriting other sessions text.
line=next(row for row in new.splitlines() if row.startswith(b'| P4 chunk B '));start=line.index(b'ACTIVE SAME owner-dispatch repair3claimedpaths');end=line.index(b' SAME R11:',start)
clause=line[start:end];new=new.replace(clause,b'ACTUAL owner-dispatch repair3paths: diagnosticGREEN/fake0, Windows363PASS/Linux472PASS incl42newcontrols; first470/2testexpectationRED retained, test-onlyfixed/no productionchange; full R11-PAPER-CONFIG-CUSTODY run0002 NEXT thenv4epochreadback+selectedpublication;',1)
write(p,new,old)
mem=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
for name in ('MEMORY.md','project_ai-trader-desktop.md'):
 p=mem/name;old=p.read_bytes();assert marker.encode() not in old;pos=old.index(b'CURRENT ')
 write(p,old[:pos]+f'CURRENT {stamp} SAME repaired-dispatch finitecheckpoint; freshfullgateNEXT.\n'.encode()+note.encode()+old[pos:],old)
receipt={'schema':'same-r11-dispatch-finite-checkpoint-v1','at':stamp,'head':git('rev-parse','HEAD'),'files':records,'finiteEvidence_sha256':sha(eraw),'all945ExactBeforeLateBookkeeping':True,'source3Unchanged':True,'featureAccepted':False,'next':'commit3source/test+HF normalSYNC0 fresh945freeze fullgateR11-PAPER-CONFIG-CUSTODYrun2'}
with (HERE/'paper-config-dispatch-finite-checkpoint.json').open('x',encoding='utf8') as s:json.dump(receipt,s,indent=2);s.write('\n')
print(json.dumps(receipt))
