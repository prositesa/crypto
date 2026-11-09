from pathlib import Path
import ast
import datetime
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-contract-price'
P = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1'
Q = P / 'book-diagnostic-v1'
Q.mkdir(exist_ok=True)
label = 'ROOT-PRICE-OTHER7-AD6-ARM'
rp = R / f'.cache/integration/receipts/{label}.json'
r = json.loads(rp.read_text(encoding='utf-8'))
assert r['exit'] == 0 and r['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
raw = W / f'.cache/linux-gate/{label}/run-0001/router-pytest-A.log'
data = raw.read_bytes()
(R / f'.cache/integration/receipts/{label}.router.log').write_bytes(data)
result = next(json.loads(x.split(' ',1)[1]) for x in data.decode('utf-8').splitlines() if x.startswith('LINUX-GATE-RESULT '))
assert result['steps']['pytest-A']['report']['outcomes'] == {'passed':7}
(Q / 'ROOT_ACTUAL_OTHER7_RESULT.json').write_text(json.dumps({'grade':'ACTUAL_NATIVE_ORIGIN_CONTROLS_7_GREEN_CLEAN','head':r['before']['head'],'raw_sha256':hashlib.sha256(data).hexdigest(),'seconds':result['steps']['pytest-A']['seconds'],'limits':'first price lifecycle stillRED; no fullphase or default acceptance'},indent=2)+'\n',encoding='utf-8')
f = 'tests/unit/service/test_native_paper_contract_prices.py'
base = 'ad6489d4eca8b4791796905440287eae01695362'
old = subprocess.check_output(['git','show',f'{base}:{f}'],cwd=W).decode('utf-8')
s = (W/f).read_text(encoding='utf-8'); t = ast.parse(s)
def assertions(source: str) -> list[str]:
    tree = ast.parse(source)
    return [ast.dump(n,include_attributes=False) for n in sorted((n for n in ast.walk(tree) if isinstance(n,ast.Assert)),key=lambda n:(n.lineno,n.col_offset))]
assert assertions(old) == assertions(s) and len(assertions(s)) == 94
subprocess.run(['git','diff','--exit-code',base,'--','src','tests/conftest.py','tests/support'],cwd=W,check=True)
lines = s.splitlines(keepends=True)
names = {'_protocol_metadata','_TransportWatch','_transport_diagnostics'}
nodes = [n for n in t.body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in names]
assert len(nodes) == 3
helper = '\n'.join(''.join(lines[min([n.lineno]+[d.lineno for d in getattr(n,'decorator_list',[])])-1:n.end_lineno]) for n in nodes)
(Q/'HELPER.pyfrag').write_text(helper,encoding='utf-8')
(Q/'HOST_API.py').write_bytes((P/'peer-transport-v1/HOST_API.py').read_bytes())
run = subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(Q/'HOST_API.py')],capture_output=True,encoding='utf-8')
(Q/'HOST_API.log').write_text(run.stdout+run.stderr,encoding='utf-8'); run.check_returncode()
proof = {'grade':'SOURCE_AND_ACTUAL_HOST_API_ONLY_DIAGNOSTIC_NATIVE_UNRUN','base':base,'all94assertions_exact':True,'product_conftest_support_unchanged':True,'other7':'actualGREEN onad6; oldtwofunctions/parametrize/embeddedsubprocesspayloads+product/fixture/role/clockdependencies held, newfirstcase-only diagnostic helpers unexecuted inthese controls','new_metadata':'actualoriginal book counters+bounded4BTChealthrows onoriginaldeadline expiry; original_assert retained. Original deallocator protocol class words independent of lostweakallocationjoin; no id/fd ownerguess or suppression/close/GC','helper_sha256':hashlib.sha256(helper.encode()).hexdigest(),'actual_host_stdlib_3_passed':True,'preparation':'globalPython lackedpydantic; correctedHOSTparser invocationsuse existingvenv; pure originalREST+StreamDecoder accept exact100levelsnapshot/contiguousDepthEvent; no native authority inferred'}
(Q/'SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
utc = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {utc} TO CLAUDE/ROOT/RECON/E11/UID: ROOT-PRICE-OTHER7-AD6-ARM actual7PASS/CLEAN122.19s, canonicalraw/ROOT_ACTUAL_OTHER7_RESULTsaved; all previouslyuncollected origincontrols nowboundedGREEN. Firstcasead6stillRED originalbookwait/socket. Newtest-only boundedbookcounters4healthrows onoriginaltimeout +actualdeallocatorprotocolwords toidentify missingbook/refusal andsocketfamily withoutlostweak/id/fd guesses. Product/94asserts/4sage/conftest/support unchanged, static1+actualHOSTstdlib3 GREEN. Same167currentPGthenfailedONE only, old7dependencies held/nevercountfullcasepass. Reconclocks/Writer-scope+E11/UIDSYSTEM+ClaudeSI9 continue; finalREADY/default/full5/6/deployOPEN.'
hf = W/'docs/HANDOFF.md'; b=hf.read_bytes(); h=b.decode('utf-8'); marker='## Now (current entries only)\n'; assert marker in h
hf.write_bytes(h.replace(marker,marker+'\n'+entry+'\n',1).encode('utf-8'))
subprocess.run(['git','add',f,'docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','Observe original book preparation and leaked transport protocol metadata'],cwd=W,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
subprocess.run(['git','push','origin','codex/p5-native-contract-price'],cwd=W,check=True)
(Q/'FROZEN.json').write_text(json.dumps({'head':head,'helper_sha256':proof['helper_sha256'],'test_sha256':hashlib.sha256((W/f).read_bytes()).hexdigest()},indent=2)+'\n',encoding='utf-8')
print('FROZEN',head)
