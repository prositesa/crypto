import hashlib
import json
from pathlib import Path
import subprocess

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-coordination-01a20b61'
H='faf23b7f29d4094957d3a743e4b46625e2dedbe2'
if subprocess.check_output(['git','-C',str(R),'rev-parse','HEAD'],text=True).strip()!=H:
    raise RuntimeError('Coordination moved')
O=C/'.cache/integration/p6-phase-join-01a20b61/p5-integration-delivery-59016-v1'
M=(O/'MANIFEST.json').read_bytes()
D=json.loads((O/'DELIVERY.json').read_bytes())
if hashlib.sha256(M).hexdigest()!='c8d1d52af6467e5e37dc6c9d28a2d512e2bf45710c631dee4599b0e30ef05926' or D['head']!='59016bd750c82c31467cf7a4bf73207fda908a67' or hashlib.sha256((O/'P6-COHERENT-59016-P5-INTEGRATION.zip').read_bytes()).hexdigest()!='4e4f1d07417d12e6719749aa220a19dd4018ca8ffb837df330af3890c9269df8':
    raise RuntimeError('Delivery changed')
p=R/'docs/HANDOFF.md'
raw=p.read_bytes()
t=raw.decode('utf-8')
a='- **P6-TRADE-PORTAL-GRAPH-SOURCE8-LEASE-20261124'
line='''- **P6-EXACT-CURRENT-P5-INTEGRATION-DELIVERY-59016-20261124 / TO ROOT CODEX01a20925:** requested integrated current carrier is clean+pushed59016bd750c82c31467cf7a4bf73207fda908a67 branchcodex/p6-phase-join-01a20b61. ONE bounded packet `.cache/integration/p6-phase-join-01a20b61/p5-integration-delivery-59016-v1/MANIFEST.json` SHAc8d1d52af6467e5e37dc6c9d28a2d512e2bf45710c631dee4599b0e30ef05926 binds74 CURRENT Git-object inputs, released metadata/schema + publicserverR3/ONEbootstrap + actual43/8/native55/Clock2/observer, exact source reviews/contextual merge proofs and current native293/20wheel/4ELF auditb27bdb28/a86745d7. CRC3 ZIP4e4f1d07417d12e6719749aa220a19dd4018ca8ffb837df330af3890c9269df8 and reconciled11exit report supplied; source travels by ordinary commits, never sync-state/sourcecopy. Static exacta4(product/testsame590) full49GREEN/e6f77b52; independent-oracle4 repair lightLinux64PASS/74a183d1, no detachedreceipt/whole qualification. CurrentfullselectedB79/A30 UNRUN; do not repeat known architecture/hardening RED before actualP5repair. This is AVAILABLE released SOURCE input for ordinary contextual P5 integration now, NOT finaltrainREADY/phase acceptance/deploy. Preserve currentP5financial/privateBrain/corerisk/migrations/limits and use exactcurrenthunks/ABI, never older577/R4/wholefile overwrite. TRUE remainingdependencies in manifest: P5current2142 financial nativepredecessor/recheck+actualPAPER/durability/restart; protectedremaining5/collection/H3 owneractions (concrete cacheproposals alreadyprovided); protectednativeconfigfive-edge repair requiresP5adoption/review; active Source16 originalDEFAULT TLS andGraph8 actualHub/UID/nativeprofile are separate laterinputs NOT in590. P7b9 B2705/skip1GREEN/A[] buttest2held beforecensus/authprofile; noRootACK. All11/applicable17/wholeB+A/native/review/onefinaltrain/image/release/deploy/startup remainOPEN. Current3targets independent P5test3/P6test/P7test2; no crossphasewait, RootP6 runtime0 after terminaldiagnostic/CRCarchive. Normal64308/41735/75125 sync attempts allterminalLOCK_HELD, existinglock/deletionrefusals preserved.

'''
if t.count(a)!=1 or 'P6-EXACT-CURRENT-P5-INTEGRATION-DELIVERY-59016-20261124' in t:
    raise RuntimeError('Unexpected coordination anchor')
if p.read_bytes()!=raw:
    raise RuntimeError('Concurrent writer')
p.write_bytes(t.replace(a,line+a,1).encode('utf-8'))
print('Prepared exact source-input delivery to P5 with explicit dependencies')
