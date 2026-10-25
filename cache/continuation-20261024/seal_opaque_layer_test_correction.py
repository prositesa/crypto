from pathlib import Path
import ast
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
tree=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
out=root/'.cache/continuation-20261024/linux-runtime-reconciliation/opaque-layer-test-correction'
name='tests/unit/vault/test_authenticated_payload.py'
p=out/'source'/name
raw=(out/'before.py').read_bytes()
data=p.read_bytes()
before,after=ast.parse(raw),ast.parse(data)
target='test_opaque_payload_roundtrips_without_json_or_entry_claim'
assert len(before.body)==len(after.body)
for left,right in zip(before.body,after.body,strict=True):
    if isinstance(left,ast.FunctionDef) and left.name==target: continue
    assert ast.dump(left,include_attributes=False)==ast.dump(right,include_attributes=False)
assert not (out/'source-ready.json').exists()
checks={}
for args,key in [(['check'],'Ruff'),(['format','--check'],'format')]:
    done=subprocess.run([str(root/'.venv/Scripts/python.exe'),'-I','-m','ruff',*args,'--stdin-filename',name,'-'],input=data,cwd=tree,capture_output=True)
    (out/f'{key}-binary-stdin.log').write_bytes(done.stdout+done.stderr)
    checks[key]=done.returncode
assert set(checks.values())=={0},checks
result={'status':'CACHE_ONE_TEST_SOURCE_CORRECTION_NATIVE_PENDING','cache_source':str(out/'source'),'files':{name:hashlib.sha256(data).hexdigest()},'preimages':{name:hashlib.sha256(raw).hexdigest()},'checks':checks,'initial_static':'Original Windows text-mode stdin format check nonzero retained; exact binary LF input final bothchecks0. No sourcechange afterinitialformatting.','AST_delta':'Exactlyone testfunction; same4 payloads, roundtrip/length/no-short-alias assertions preserved; two obsolete split-module placement assertions replaced by higher-layer call refusal plus explicit zero observation. Every other top-level AST exact.','native_RED':{'source':'2e89d0413f23af83ebfc8b78ce820a10175ac39f','passed':1190,'failed':4,'raw_sha256':'5915880419b363947f216557562e3c0db8d3bc89e88f50fd6054bf593c23d6b7'},'native_next':'Only repaired parametrized4, retain1190unaltered passes. No productionchange or nativepass claim.'}
(out/'source-ready.json').write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(result),flush=True)
print('SOURCE_READY_SHA256',hashlib.sha256((out/'source-ready.json').read_bytes()).hexdigest(),flush=True)
