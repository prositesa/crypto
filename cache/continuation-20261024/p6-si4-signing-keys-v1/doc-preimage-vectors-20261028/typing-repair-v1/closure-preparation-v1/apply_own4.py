from pathlib import Path
import ast,base64,hashlib,json,subprocess,tomllib
W=Path("C:/Users/NSDAA/.codex/worktrees/p6-si4-signing-keys/CRYPTO")
OUT=Path(__file__).resolve().parent
claim=json.loads((OUT/"own4-claim.json").read_text(encoding="utf-8"))
def sha(b): return hashlib.sha256(b).hexdigest()
owned=tuple(claim["owned"])
before={n:(W/n).read_bytes() for n in owned}
assert {n:sha(b) for n,b in before.items()}==claim["owned"],"OWN4_INPUT_CHANGED"
saved=OUT/"own4-before"; saved.mkdir(exist_ok=False)
for n,b in before.items():
 p=saved/n; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(b)
def tree(text): return ast.parse(text)
def arm(text):
 return next(ast.literal_eval(n.value) for n in tree(text).body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=="ARM64_SPOT_TESTS")
gate=before[owned[0]].decode("utf-8"); old45=arm(gate); assert len(old45)==45 and len(set(old45))==45
literal='    "tests/safebox/sign/test_wsauth.py",\n'
assert gate.count(literal)==1
newgate=gate.replace(literal,literal+'    "tests/safebox/vault/test_atomic_batch.py",\n')
assert arm(newgate)==(*old45,"tests/safebox/vault/test_atomic_batch.py")
newguard='\n\ndef test_arm64_spot_list_pins_atomic_batch_keys_and_signers() -> None:\n    expected = (\n'+''.join('        '+json.dumps(n)+',\n' for n in (*old45,"tests/safebox/vault/test_atomic_batch.py"))+"""    )
    assert ARM64_SPOT_TESTS == expected
    assert len(ARM64_SPOT_TESTS) == len(set(ARM64_SPOT_TESTS)) == 46
    for name in expected:
        assert (PROJECT_ROOT / name).is_file(), name
"""
scaffold=before[owned[1]].decode("utf-8")
assert "def test_arm64_spot_list_pins_atomic_batch_keys_and_signers" not in scaffold
newscaffold=scaffold.rstrip()+newguard
canary="""


def test_native_signing_key_never_renders_logs_copies_or_pickles_public_fixture(
    world: World, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    manager = known(world, monkeypatch)
    manager.generate("binance")
    key = manager.signer("binance")
    assert type(key) is owner.SigningKey
    try:
        assert repr(key) == str(key) == format(key, "anything") == "***"
        caplog.clear()
        logger = logging.getLogger("si4.public-rfc-signing-key")
        with caplog.at_level(logging.INFO, logger=logger.name):
            logger.info("key=%r", key)
            logger.info("key=%s", key)
            logger.info("key=%s", f"{key}")
        messages = [record.getMessage() for record in caplog.records]
        assert messages == ["key=***", "key=***", "key=***"]
        rendered = "\\n".join(messages)
        for canary in (
            PRIVATE_DER.hex(),
            SEED.hex(),
            base64.b64encode(PRIVATE_DER).decode("ascii"),
            repr(PRIVATE_DER),
        ):
            assert canary not in rendered
        for action in (copy.copy, copy.deepcopy, pickle.dumps):
            with pytest.raises(TypeError):
                action(key)
    finally:
        key.close()
    assert key._private.is_wiped
    assert repr(key) == str(key) == "***"
    with pytest.raises(KeyMismatchError, match="key operation refused") as error:
        key.sign(b"public-message")
    assert error.value.__context__ is None
    assert PRIVATE_DER.hex() not in str(error.value)
"""
keys=before[owned[2]].decode("utf-8")
assert "def test_native_signing_key_never_renders_logs_copies_or_pickles_public_fixture" not in keys
newkeys=keys.replace("import base64\n","import base64\nimport copy\n",1).replace("import json\n","import json\nimport logging\nimport pickle\n",1).rstrip()+canary
for text in (newgate,newscaffold,newkeys): tree(text)
manifest=before[owned[3]].decode("utf-8")
oldhash=sha(before[owned[2]]); newhash=sha(newkeys.encode("utf-8")); assert manifest.count(oldhash)==1
newmanifest=manifest.replace(oldhash,newhash)
for n,text in zip(owned,(newgate,newscaffold,newkeys,newmanifest),strict=True): (W/n).write_bytes(text.encode("utf-8"))
new45=arm(newgate); assert new45[:45]==old45 and len(new45)==46
assert newgate.replace('    "tests/safebox/vault/test_atomic_batch.py",\n',"",1)==gate
for rel,newtext in [(owned[1],newscaffold),(owned[2],newkeys)]:
 olddefs={n.name:ast.dump(n,include_attributes=False)for n in ast.walk(tree(before[rel].decode("utf-8"))) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
 newdefs={n.name:ast.dump(n,include_attributes=False)for n in ast.walk(tree(newtext)) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
 assert all(newdefs[n]==v for n,v in olddefs.items()),rel
oldrows=tomllib.loads(manifest)["file"]; newrows=tomllib.loads(newmanifest)["file"]; assert len(oldrows)==len(newrows)==130
changed=[x["path"]for x,y in zip(oldrows,newrows,strict=True)if x!=y]; assert changed==[owned[2]]
assert newmanifest.replace(newhash,oldhash)==manifest
proof={"status":"EXACT_OWN4_SOURCE_APPLIED_STATIC_PENDING","claim_sha256":sha((OUT/"own4-claim.json").read_bytes()),"base_qualified_source":claim["qualified_source"],"owner":claim["owner"],"files":{n:{"before":sha(before[n]),"after":sha((W/n).read_bytes())}for n in owned},"ARM_prefix45_exact":True,"ARM_append":[new45[-1]],"ARM_count":46,"gate_inverse_bytes_exact":True,"all_old_test_function_ASTs_exact":True,"independent_ARM_expected_literal46":True,"canary_real_native_SigningKey_existing_public_RFC_fixture":True,"MANIFEST_rows":130,"MANIFEST_changed_FILEhashes":changed,"MANIFEST_inverse_bytes_exact":True,"no_product_algorithm_or_existing_assertion_change":True,"native":"NOTRUN_OWN4"}
(OUT/"own4-source-proof.json").write_text(json.dumps(proof,indent=2)+"\n",encoding="utf-8",newline="\n")
print(json.dumps(proof,indent=2))
