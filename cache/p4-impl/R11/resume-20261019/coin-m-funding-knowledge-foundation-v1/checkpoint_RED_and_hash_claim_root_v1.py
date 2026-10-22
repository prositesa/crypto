"""Save exact RED source9 and claim one explicit test-policy extension before edit."""
import hashlib
import json
from pathlib import Path
H = Path(__file__).resolve().parent; ROOT = H.parents[4]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
p = json.loads((H / 'source-static-packet-v4.json').read_bytes())
assert all(sha(ROOT / n) == d for n, d in p['candidate_pins'].items())
rel = 'tests/unit/binance_read/test_scope_law.py'
out = H / 'hash-policy-one-actual-pre-adoption-claim-root-v1.json'; assert not out.exists()
out.write_bytes((json.dumps({'status': 'ROOT_EXACT_ONE_TEST_POLICY_CLAIM_BEFORE_ACTUAL_EDIT', 'path': rel, 'preimage_sha256': sha(ROOT / rel), 'candidate9_pins_unchanged': p['candidate_pins'], 'root_RED_audit_sha256': sha(H / 'actual-focus-RED-completed-root-v1.json'), 'peer_RED_audit_sha256': sha(H / 'actual-focus-RED-independent-completed-peer-r11-v1.json'), 'cache_grant_sha256': sha(H / 'hash-import-policy-repair-root-grant-v1.json'), 'scope': 'Exact client.py single unaliased hashlib.sha256 import; old global roots/scanner unchanged; sole old real import assertion RHS explicitly changes; new nonvacuity and negative controls. No product/source9 edit.', 'adoption_requires': 'Published claim checkpoint+sync and root/different-peer source/static closure', 'next': 'Normal Linux full affected test_scope_law.py only, dual audit and disjoint union with prior3368, then ordinary whole.'}, indent=2) + '\n').encode())
m = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
idx = m / 'MEMORY.md'; raw = idx.read_bytes(); old = raw.splitlines(keepends=True)[0]
assert b'FACTS9 pre-adoption claim' in old
ending = b'\r\n' if old.endswith(b'\r\n') else b'\n'
idx.write_bytes(b'- [AI trader desktop app](project_ai-trader-desktop.md) - SAME actualFACTS9 focused3368P+1scopeFAIL, NEW40PASS, dualclosed RED. Exact one-test hash policy claim before fix; heldauth98x4 audits pending, durationARM harness correction (2026-10-22)' + ending + raw[len(old):])
topic = m / 'project_ai-trader-desktop.md'; raw = topic.read_bytes()
assert b'SAME 2026-10-22 10:00 root01a16039' not in raw
topic.write_bytes(raw + b'\r\nSAME 2026-10-22 10:00 root01a16039 ACTIVE: exactFACTS9 adopted afterclaim1c6e/a3cf3b65/SYNC0 andsource9a8b/rootf7c8/peered5b. ActualfocusedB/run0001 RED3368PASS+1scopehashlibFAIL/3369uniquevv/52modules/0otheroutcomes; NEW40actualPASS(12+28). Host2fc7/rootb012/peere6f8 CLOSED982/SAME2/whole983/headstatus. NormalrecorderdoesNOTstoresuccessful3phaseIDmap/XML, noneinvented. Originalglobalallowedroots untouched; nextEXACTaddedone tests/unit/binance_read/test_scope_law.py claim in hash-policy-one-actual-pre-adoption-claim-root-v1.json/grant201f0b88, commitcurrent9RED+HF/SAME2/SYNC BEFOREtestrepair. Exactclient.py oneunaliasedfromhashlibimportsha256 allowance, oldglobalroots/scannerexact/soleoldassertRHSexplicit; newnegativealiases/direct/star/submodule/extraalgorithm/duplicates/otherpath/nested+os andnonvacuity. Cacheauthorlinuxsource/staticsONLY, root+differentpeerbeforeactualoneadopt; fullaffectedscopemoduleonly/newunionwithprior3368, thenONEordinarywhole. Heldauth98x4source22 packet9302d1d2/terminald79c030e,140pins/39families/294phasesperleg/allcontainersabsent, root+peerpending/noSI3owner. DurationARMharnessv1metadata rootfoundunboundedkill/noabsentquery; v2fixbeforeexecution/source981/43+4each/300s/product5sunchanged/freshactualguardaftercheckpoint. KCF01futurecontractcacheonly/noadmin/nativeClock/UTC/currentauthority/fullR11stillincomplete. Sameproject/main/sharedmemory/rootsoleactualwriter.\r\n')
print(json.dumps({'claim_sha256': sha(out), 'source9_unchanged': True}))
