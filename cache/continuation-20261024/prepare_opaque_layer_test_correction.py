from pathlib import Path
import ast
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
tree=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
out=root/'.cache/continuation-20261024/linux-runtime-reconciliation/opaque-layer-test-correction'
assert not out.exists()
out.mkdir()
name='tests/unit/vault/test_authenticated_payload.py'
raw=(tree/name).read_bytes()
assert hashlib.sha256(raw).hexdigest()=='02b23198c9bc6e02459d7ab62f4d0c3043d26bd96bf0075e7e6ac943a3a956e7'
old='''def test_opaque_payload_roundtrips_without_json_or_entry_claim(payload: bytes) -> None:
    key = bundle()
    data = seal(payload, key)
    assert m.open_payload(data, (key,))[1] == payload
    assert len(data) == 64 + len(payload) + 16
    assert not hasattr(m, "VaultIndex")
    assert not hasattr(m, "EntryRecord")
    assert not hasattr(m, "seal_file")
    assert not hasattr(m, "open_file")
'''
new='''def test_opaque_payload_roundtrips_without_json_or_entry_claim(
    payload: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The consolidated module also owns the index layer. Opaque operations must
    # still roundtrip arbitrary bytes without invoking any of those higher layers.
    higher_layer_calls: list[str] = []

    def forbidden(*_: object, **__: object) -> None:
        higher_layer_calls.append("index-or-entry")
        raise AssertionError("opaque operations must not enter the index/entry layer")

    for name in ("make_index", "decode_index", "open_entry"):
        monkeypatch.setattr(m, name, forbidden)
    key = bundle()
    data = seal(payload, key)
    assert m.open_payload(data, (key,))[1] == payload
    assert len(data) == 64 + len(payload) + 16
    assert higher_layer_calls == []
    assert not hasattr(m, "seal_file")
    assert not hasattr(m, "open_file")
'''
text=raw.decode('utf-8')
assert text.count(old)==1
text=text.replace(old,new,1)
venv=str(root/'.venv/Scripts/python.exe')
formatted=subprocess.run([venv,'-I','-m','ruff','format','--stdin-filename',name,'-'],input=text,cwd=tree,capture_output=True,text=True,encoding='utf-8',check=True).stdout
before=ast.parse(raw)
after=ast.parse(formatted)
target='test_opaque_payload_roundtrips_without_json_or_entry_claim'
assert len(before.body)==len(after.body)
for left,right in zip(before.body,after.body,strict=True):
    if isinstance(left,ast.FunctionDef) and left.name==target:
        assert isinstance(right,ast.FunctionDef) and right.name==target
    else: assert ast.dump(left,include_attributes=False)==ast.dump(right,include_attributes=False)
p=out/'source'/name
p.parent.mkdir(parents=True)
p.write_text(formatted,encoding='utf-8',newline='\n')
(out/'before.py').write_bytes(raw)
checks={}
for args,key in [(['check'],'Ruff'),(['format','--check'],'format')]:
    done=subprocess.run([venv,'-I','-m','ruff',*args,'--stdin-filename',name,'-'],input=formatted,cwd=tree,capture_output=True,text=True,encoding='utf-8')
    (out/f'{key}.log').write_text(done.stdout+done.stderr,encoding='utf-8',newline='\n')
    checks[key]=done.returncode
assert set(checks.values())=={0}
result={'status':'CACHE_ONE_TEST_SOURCE_CORRECTION_NATIVE_PENDING','cache_source':str(out/'source'),'files':{name:hashlib.sha256(p.read_bytes()).hexdigest()},'preimages':{name:hashlib.sha256(raw).hexdigest()},'checks':checks,'AST_delta':'Exactlyone testfunction; same4 payloads, roundtrip/length/no-short-alias assertions preserved; two obsolete split-module placement assertions replaced by higher-layer call refusal plus explicit zero observation. Every other top-level AST exact.','native_RED':{'source':'2e89d0413f23af83ebfc8b78ce820a10175ac39f','passed':1190,'failed':4,'raw_sha256':'5915880419b363947f216557562e3c0db8d3bc89e88f50fd6054bf593c23d6b7'},'native_next':'Only repaired parametrized4, retain1190unaltered passes. No productionchange or nativepass claim.'}
(out/'source-ready.json').write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(result),flush=True)
print('SOURCE_READY_SHA256',hashlib.sha256((out/'source-ready.json').read_bytes()).hexdigest(),flush=True)
