from pathlib import Path
import ast
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p5-native-contract-price'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/book-diagnostic-v1/phase-v1'
Q.mkdir(exist_ok=True)
f='tests/unit/service/test_native_paper_contract_prices.py'; base='ffea89f3ea7c8d4def8e12d05098702f16235edf'
old=subprocess.check_output(['git','show',f'{base}:{f}'],cwd=W).decode('utf-8')
s=(W/f).read_text(encoding='utf-8')
def ordered_asserts(source: str) -> list[str]:
    return [ast.dump(n,include_attributes=False) for n in sorted((n for n in ast.walk(ast.parse(source)) if isinstance(n,ast.Assert)),key=lambda n:(n.lineno,n.col_offset))]
assert ordered_asserts(old)==ordered_asserts(s) and len(ordered_asserts(s))==94
subprocess.run(['git','diff','--exit-code',base,'--','src','tests/conftest.py','tests/support'],cwd=W,check=True)
before=ast.parse(old); after=ast.parse(s)
for name in ('_protocol_metadata','_TransportWatch','_transport_diagnostics'):
    a=next(n for n in before.body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name==name)
    b=next(n for n in after.body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name==name)
    assert ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
proof={'grade':'DIAGNOSTIC_ONLY_STATIC_GREEN_NATIVE_UNRUN','base':base,'all94asserts_exact':True,'product_support_conftest_unchanged':True,'actual_STD_API_helper_exact_priorHOST3':True,'new_failure_only_metadata':'Original MarketReadDiagnostics samples projected to max8 ASCII alphabetic transport-rule tags only; no sample bodies/URLs. Same expected loopback origin BOOLEAN only; four original request deadlines; existing loop-lag n/p99. No timing/config/transport/Source grant changes. Concrete original rest class checked before diagnostics fields.','cause':'FFE actual115depthBUFFERING/4snapshotcalls/3TIMEOUT/0fakehostdepthrequests and AnyIO unclosed protocol; original HTTP phase unmeasured, not guessed.','preparation':'Mypy initially rejected genericMarketRest field reads; corrected with exact concrete original type check/UNKNOWN fallback; no cast/ignore/authority from metadata.','test_sha256':hashlib.sha256((W/f).read_bytes()).hexdigest()}
(Q/'SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
hf=W/'docs/HANDOFF.md'; b=hf.read_bytes(); h=b.decode('utf-8'); marker='## Now (current entries only)\n'
entry='ANSWER '+datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')+' TO CLAUDE/ROOT/RECON/E11/UID: Price167 failure-only actualHTTP-phase metadata source/static1GREEN: originalsafe transport rule tags(max8/ASCIIonly), same expectedloopback originBOOL/fouroriginalrequestdeadlines/originallooplag n+p99. NoURLs/bodies/rawsamples/overrides; all94asserts/product/support/conftest/observerhelperHOST3 exact. FFEactual0depthHTTP/3TIMEOUT/AnyIO unclosed cause notguessed; currentPG thenfailedONE toqualifycorrect productremedy. Prior7nativeGREEN dependenciesheld; default/finaltrain/full5/6/deployOPEN.'
assert marker in h and hf.read_bytes()==b
hf.write_bytes(h.replace(marker,marker+'\n'+entry+'\n',1).encode('utf-8'))
subprocess.run(['git','add',f,'docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','Qualify original HTTP failure phase without changing native deadlines'],cwd=W,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
subprocess.run(['git','push','origin','codex/p5-native-contract-price'],cwd=W,check=True)
(Q/'FROZEN.json').write_text(json.dumps({'head':head,'test_sha256':proof['test_sha256']},indent=2)+'\n',encoding='utf-8')
print('FROZEN',head)
