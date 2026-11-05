"""Cache-only old oracle disposition; keep unchanged strict consumer refusal."""
from pathlib import Path
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO')
out=Path(__file__).parent/'high3-repair/admin-binding-fixture-remedy'
rel='tests/unit/service/test_safety_admin_binding.py'
raw=subprocess.check_output(['git','show','29c8b773b:'+rel],cwd=root)
for group in ['originals','files']:
    p=out/group/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
s=raw.decode('utf-8').replace('from trader_domain.admin_wire import LiveStatusRequest, ReadReply','from trader_domain.admin_wire import LiveStatusRequest, ReadReply, RefusedReply')
anchor='def test_actual_deferred_owner_live_read_and_endpoint_close_preserves_borrowed_store('
helper='''def prove_held_health_and_close(server: CoreServer) -> None:
    """Unavailable safety is visible while the actual public endpoint stays usable."""
    async def case() -> None:
        try:
            assert type(server) is CoreServer
            assert server._owned_shutdown is None
            assert server._before_shutdown is None
            assert server._health().preflight_state == "SAFETY_HELD"
            api = server._admin
            assert type(api) is AdminApi
            reads = api._ports.reads
            assert type(reads) is StoreAdminReads
            assert reads._authority is None
            assert api._ports.desk is None
            assert api._ports.resumer is None
            reply = await api.handle(
                1002, LiveStatusRequest(v=1, request_id="held-data", verb="live.status")
            )
            assert isinstance(reply, RefusedReply)
            await server.start()
            assert server.path.is_socket()
        finally:
            await server.close()
        await server.close()

    asyncio.run(case())
    assert not server.path.exists()


'''
assert anchor in s;s=s.replace(anchor,helper+anchor)
old='''    with pytest.raises(FileNotFoundError):
        create(build, directory.parent / "a.sock", FakePublicHub())
    assert list(directory.iterdir()) == []'''
new='''    unexpected = None
    try:
        with pytest.raises(FileNotFoundError):
            unexpected = SafetyRuntime.open_existing(settings, store, directory)
    finally:
        if unexpected is not None:
            unexpected.close()
    assert list(directory.iterdir()) == []
    prove_held_health_and_close(create(build, directory.parent / "a.sock", FakePublicHub()))
    assert list(directory.iterdir()) == []'''
assert old in s;s=s.replace(old,new)
old='''    with pytest.raises(
        SinkFailureError, match=r"CONTROL_FALLBACK_UNAVAILABLE|JOURNAL_FILE_REFUSED"
    ):
        create(factory(inputs, monkeypatch), directory.parent / "c.sock", FakePublicHub())
    assert inventory(directory) == before'''
new='''    unexpected = None
    try:
        with pytest.raises(
            SinkFailureError, match=r"CONTROL_FALLBACK_UNAVAILABLE|JOURNAL_FILE_REFUSED"
        ):
            unexpected = SafetyRuntime.open_existing(settings, store, directory)
    finally:
        if unexpected is not None:
            unexpected.close()
    assert inventory(directory) == before
    prove_held_health_and_close(
        create(factory(inputs, monkeypatch), directory.parent / "c.sock", FakePublicHub())
    )
    assert inventory(directory) == before'''
assert old in s;s=s.replace(old,new)
(out/'files'/rel).write_text(s,encoding='utf-8')
print(out)
