from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
label = 'ROOT-PRICE-BOOK-AD6-ARM'
rp = R / f'.cache/integration/receipts/{label}.json'
r = json.loads(rp.read_text(encoding='utf-8'))
assert r['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and r['before']['head'] == 'ad6489d4eca8b4791796905440287eae01695362'
raw = Path(r['worktree']) / f'.cache/linux-gate/{label}/run-0001/router-pytest-A.log'
data = raw.read_bytes()
(R / f'.cache/integration/receipts/{label}.router.log').write_bytes(data)
lines = data.decode('utf-8').splitlines()
result = next(json.loads(x.split(' ',1)[1]) for x in lines if x.startswith('LINUX-GATE-RESULT '))
prefix = 'NATIVE_PRICE_TRANSPORT_DIAG '
diagnostic = next(json.loads(x[len(prefix):]) for x in lines if x.startswith(prefix))
q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/peer-transport-v1/paired-book-v1'
(q / 'ROOT_ACTUAL_AD6_RESULT.json').write_text(json.dumps({
    'head': r['before']['head'], 'grade': 'ACTUAL_NATIVE_RED_CALL_AND_TEARDOWN_CLEAN_SOURCE',
    'report': result['steps']['pytest-A']['report'], 'raw_sha256': hashlib.sha256(data).hexdigest(),
    'measured': 'genuine view.book never became available within original functional wait; no age/future predicate proof',
    'actual_transport_metadata': diagnostic,
    'limits': 'allocation sites:66 anyio,4WS,4accepted; weak unclosed allocation identity still UNKNOWN/overflow. No product/fixture cause inferred from totals.',
},indent=2)+'\n',encoding='utf-8')
p = R / 'docs/HANDOFF.md'
b = p.read_bytes(); s = b.decode('utf-8')
old = next(x for x in s.splitlines() if 'STARTONLY ROOT-PRICE-BOOK-AD6-ARM' in x)
utc = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {utc} TO CLAUDE/ROOT/RECON/E11/UID: ROOT-PRICE-BOOK-AD6-ARM actualRED call+teardown/CLEAN, originalfunctionalbookwait expired; genuinebook notpublished, no intendedage/future proof. canonicalraw/ROOT_ACTUAL_AD6_RESULTsaved, alloracles/productheld. Allocation-sites boundedmetadata66AnyIO/4WS/4accepted, actualunclosed weakjoin stillUNKNOWN/overflow/no ownerguess. Rootnextactualbookcounters+protocolkind diagnosis, no budget/limitwaiver. STARTONLY ROOT-PRICE-OTHER7-AD6-ARM twoASTqualifiedpreviouslyUNRUN preimport-controlfunctions (5+2cases), samecleanfrozenad6/currentPG171/fullidentityexact; firstfailedcase excluded, no firstcase replay. SourceW staysfrozen entire receipt. ReconCLK15currentPGGREEN/fc111clean, RELEASEDonlyFinancialHead.prepare syncscope+actualWritercontrols beforeONEcombinedPG/hardening; noCLK-onlynative duplicate. SYSTEMworkerexactlease15cec+UID811/sourceWIP andgenuineCREATEDreopenhelper cofactorreleased afterconstructorproof; postLEVERAGErestorestillOPEN. SI9actualrouteAClaude authoring; full5/6/default/finaltrain/deployOPEN.'
s = s.replace(old,entry,1)
assert p.read_bytes() == b
p.write_bytes(s.encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True)
subprocess.run(['git','commit','-m','Preserve actual book wait failure and run uncollected price origin controls'],cwd=R,check=True)
subprocess.run(['git','push','origin','main'],cwd=R,check=True)
