from pathlib import Path
import ast,hashlib,json
R=Path(r'C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-portal-core-ipc';B=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E=B/'portal-runtime-next-v1/remaining74-v1/failed-cap1-repair-v1';sha=lambda v:hashlib.sha256(v).hexdigest()
claim_path=B/'portal-runtime-next-v1/remaining74-v1/failed-cap1-claim-v2/CLAIM.json';claim=json.loads(claim_path.read_text(encoding='utf-8'));print('CLAIM',json.dumps(claim,indent=2))
name='tests/unit/brain/test_adminwire.py';p=W/name;before=p.read_bytes();assert sha(before)=='ff01a680543643740692429ed0966cd1dfb7242e42884330471bdaedea3993a3';assert not E.exists();E.mkdir();(E/'BEFORE.py').write_bytes(before)
text=before.decode('utf-8');fn=next(n for n in ast.parse(text).body if isinstance(n,ast.FunctionDef) and n.name=='test_private_projection_envelope_cap_refuses_instead_of_truncating_rows');old=ast.get_source_segment(text,fn)
anchor='''    with pytest.raises(WireError, match="frame size"):
        aw.encode_reply(message)'''
replacement='''    fresh = {name: getattr(message, name) for name in type(message).model_fields}
    validated = aw._REPLY.validate_python(fresh, strict=True)
    assert type(validated) is aw.AdminPortalStateV2
    assert validated == message
    payload = canonical_bytes(validated.model_dump(mode="json", warnings="error"))
    assert len(payload) > MAX_FRAME_BYTES
    with pytest.raises(WireError, match="^frame size refused$"):
        aw._private_pack(validated)
    with pytest.raises(WireError, match="^invalid message$"):
        aw.encode_reply(message)
    assert message.view.accounts == rows
    assert len(message.view.accounts) == 128'''
assert old.count(anchor)==1;new=old.replace(anchor,replacement,1);assert text.count(old)==1;text=text.replace(old,new,1);after=text.encode('utf-8');ast.parse(text);assert p.read_bytes()==before;p.write_bytes(after);(E/'AFTER_INITIAL.py').write_bytes(after)
(E/'IMPLEMENTATION.json').write_text(json.dumps({'claim_commit':'0422bc48e3b713c4337a304d9a1816a70906aef2','claim_sha256':sha(claim_path.read_bytes()),'before_sha256':sha(before),'after_sha256':sha(after),'scope':'same single cap test payload; explicit native schema/cap guard/wrapper/no-truncation oracles only'},indent=2)+'\n',encoding='utf-8',newline='\n');print(json.dumps({'source':name,'before':sha(before),'after':sha(after),'evidence':str(E)},indent=2))