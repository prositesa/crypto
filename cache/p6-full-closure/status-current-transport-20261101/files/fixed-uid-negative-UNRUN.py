

def test_fixed_production_uid_refuses_actual_noncore_listener_before_adoption(
    current_data: Data, tmp_path: Path
) -> None:
    assert os.geteuid() != 1001  # Ordinary native tester precondition; no skip/fake UID.

    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(tmp_path / "rpc"))
        listener.listen(1)
        target = rpc.StatusCurrentRpc(current_data[0].runtime, current_data[1], timeout_ms=500)
        with pytest.raises(ValueError, match="STATUS_CURRENT_RPC_REFUSED"):
            asyncio.run(target.start(listener))
        assert listener.fileno() >= 0
        asyncio.run(target.close())
