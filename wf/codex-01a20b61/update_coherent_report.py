"""Reconcile the current evidence report without retiring any phase exit."""
from pathlib import Path
import json
import subprocess

C=Path('C:/Users/NSDAA/CRYPTO')
R=C/'.claude/worktrees/p6-phase-join-01a20b61'
H='a4ab09c10644d54434e234ac699ab24e96ff8d07'
if subprocess.check_output(['git','-C',str(R),'rev-parse','HEAD'],text=True).strip()!=H or subprocess.check_output(['git','-C',str(R),'status','--porcelain']):
    raise RuntimeError('Expected clean reviewed evidence source')
p=R/'docs/evidence/phase-6/report.md'
raw=p.read_bytes()
t=raw.decode('utf-8')

def replace(old,new):
    global t
    if t.count(old)!=1:
        raise RuntimeError('Expected one exact report anchor: '+old[:100])
    t=t.replace(old,new,1)

replace('(actual coherent source through38dc1c03; later dedicated source slices must join before acceptance)', '(current product source a4ab09c10644d54434e234ac699ab24e96ff8d07; original default Portal TLS continuation remains separately owned and unaccepted)')
replace('## Actual joined boundary — 2026-11-24', '## Current coherent milestone — 2026-11-24\n\nCurrent a4ab contextually joins Clock2 b9f4383a (9e69121b), exact Source43/44 3a185065 (dc693df6), and reviewed native Source8 a747cee9 (e90035b7). Source43 guard44 and seven exact Source8 files plus the contextual Gate Clock2 hunks are held by checked merge proofs. The builder now returns the original four items expected by the native adapter; old two-versus-four pre-join inputs were never qualified. All product bytes in a4ab equal e900: the successor changes only four expected-bound assertions and documentation.\n\nFull official frozen pre-gate versus56ac is STATIC_GREEN on49 Python files, fence net_new0/shim0, unchanged clean source and tool43acd. Its byte/CRC archive is e6f77b5277d2210620801c1f295b1a6f30fd09eb8983cd0faf39fa740dcaf3fe and the owned freeze was ordinarily removed. Original e900 STATIC_RED for four subject-derived expected constants remains archived1db2e7d0. Two-file Linux light diagnostic on actual a4ab is64PASS/1.25s, archive74a183d1521d02c8b02200019a6735c0293d756fbcd28c16d0bf3287a803e42e; source before/after clean and unchanged, no detached frozen receipt and no qualifying/native/phase credit.\n\nActivation milestone 3a185 source review is CLOSED0/e449603b. Earlier150PASS and final8PASS are separate bounded results; all six genuine protection mutants were killed (12 causal failures/7 positive passes), with original failed baselines retained. Terminal milestone receipt2bd3ee76 records the source/static/runtime/archive/custody boundary. The real default Portal path is still incomplete: legacy self-signed ensure_tls and uncomposed native Portal CA need the existing1010 issuer, Root0600 CSR/pair, original Supervisor watch, Portal-only FD7/anonymous1002 SSL, renewal and urgent Outbox wiring. Main a09e2d44 leases finite16 paths to the original activation owner in a new branch from a4ab; none is accepted by this report.\n\nActual Clock2 b9f4383a and finite historical-input tool43acd have same actual-source reviews CLOSED0/07f076f4 and0bc5a2bf. P7 sole official B is2705PASS/1 existing SI5 skip,375.61s, archive466f1426fbf14cd5f75923724456ff51dc4d64aed7eb2f717fb92aaa077d3544; requiredA[] is NOT_REQUIRED and its owned freeze was removed. The first read-only load attempt stopped at SSH public-key authentication before the census handler. Original81dd and its namespace remain held; Root has authored no ACK and no census/retire occurred. Original BF5 R1 B2702/3 andA45/2 stay RED. Exact historical80573/8bcc are never replaced with current hashes.\n\nOriginal native Core closure293 and20 pinned wheels/4 ARM64 ELF remain unchanged in the coherent source, with Kernel da03 matching actual IMAGE pin. That is static binding evidence only. Core10 component, approved-vendor preparation, actual Hub/Core1001/Portal1002 graph, current profile, real native Root/default/PAPER and final train still need their own actual accepted evidence.\n\n## Retained joined boundary and earlier evidence — 2026-11-24')
old='Original confirmed-slot/start-health/SF1 and retained SafeBox/sbweb source35 is now claimed to p6_activation_pipeline, based on packet408bc340/bf75f4b5, with current IMAGE mode/lifetimes preserved. The additive original Core and Brain native case union remains cache preparation with actual source/control pins; no case or source proposal is native acceptance.'
new='The original confirmed-slot/start-health/SF1 and retained SafeBox/sbweb Source43 plus additive Core/Brain Source8 are now adopted in the coherent source with their exact reviews and bounded controls as recorded above. Source16 default Portal TLS remains separately owned implementation work; no source or fixture result is native acceptance.'
replace(old,new)
replace('Official exact joined source f1302c75 versus6b full pre-gate GREEN42; B129 running and A62 required, no qualifying runtime result yet. Public Core/Portal/default UI still unrun.', 'Original f130 B129 is25184PASS/88FAIL/1COLLECTION, full inventory41853d4f and archive2af9776 retained; A62 UNRUN. Producer repair667 is953PASS/5FAIL; genuine foreign-venue mutant killed. Remaining protected P5 tests, collection and H3 fixture actions require actual P5 adoption/release. Full Core/Hub/Portal/default UI remains unaccepted.')
replace('Current Core public adapter still lacks the two pending read/stream blocks and display bootstrap argument. Actual allowed UID/TLS/pairing/Hub/HTTP/SSE/default/browser acceptance and light-theme Trade palette reconciliation remain open. Theme cache is not adopted or accepted.', 'Released actual r3 read/stream and ONE display_rest bootstrap argument are adopted6d869b2c with same integrated source review6ff1beb9; current theme/page-budget and test-only Core/Portal controls are adopted. Actual allowed UID/TLS/pairing/Hub/HTTP/SSE/default/browser acceptance remains open; synthetic TLS never proves the original default CA path.')
replace('Native preparation stopped locally before freeze/SSH because its own read moved wheel atime. Actual source6680ffb9 now reuses the two-file stable-nine-field repair, static2 GREEN/reviewba182f89; new Linux controls and component-native55 are UNRUN under P7 execution. Component installer proof does not prove actual Root channel/default/image acceptance.', 'Stable-input binder4177/notes e0c are adopted with original static/source/x86 evidence. Actual native81dd failed at the original installer note regex and retains ROOT_ROLE_CLEANUP_UNCONFIRMED, archivee4bf5954. P7 has qualified current disposition Clock2 source but transport stopped before census; test2 held. Actual Root channel/default/image acceptance and governed retirement remain open.')
replace('The current Core public Trade r3 sourcef50194f2, measured page-budget helper7199 and native-socket control packet remain separately reviewed CACHE inputs until bounded owner adoption.', 'Current Core public Trade r3 sourcef50194f2 and measured page-budget helper7199 are now adopted, including the original socket component controls; complete actual Hub/UID/default/native acceptance remains open.')
if p.read_bytes()!=raw:
    raise RuntimeError('Concurrent report edit')
p.write_bytes(t.encode('utf-8'))
hf=R/'docs/HANDOFF.md'
before=hf.read_bytes()
s=before.decode('utf-8')
anchor='# HANDOFF: current work'
line='- **P6-COHERENT-EVIDENCE-REPORT-20261124:** reconciled report to actual a4ab product source, Source43+Source8+Clock2 joins, full frozen static49GREEN/e6f77b52 and light64PASS/74a183d1 (no detachedreceipt), activation source0/final8/all6mutants, P7 actualB2705/skip1 and transporthold. Original RED results/11exit rows/17project duties and remaining DEFAULT TLS Source16/fullGraph/P5/PAPER/native/wholetrain/release/deploy preserved. Main Source16 leasea09e2d44 and sole P7 execution remain independent; no acceptance granted.\n\n'
if s.count(anchor)!=1 or 'P6-COHERENT-EVIDENCE-REPORT-20261124' in s:
    raise RuntimeError('Unexpected report coordination anchor')
if hf.read_bytes()!=before:
    raise RuntimeError('Concurrent HANDOFF writer')
hf.write_bytes(s.replace(anchor,line+anchor,1).encode('utf-8'))
print(json.dumps({'status':'PREPARED_REPORT_ONLY','paths':['docs/HANDOFF.md','docs/evidence/phase-6/report.md']}))
