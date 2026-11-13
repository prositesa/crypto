def test_pregrant_fixture_failure_preserves_primary_and_joins_actual_pipe_reader(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        before_fds = len(os.listdir("/proc/self/fd"))
        pipes = StartupNativePipes(ManualClock(0))
        writer = pipes._handoff[0]
        writer_identity = os.fstat(writer)
        original_close = os.close
        loop = asyncio.get_running_loop()
        started = asyncio.Event()
        advanced = False
        close_failed = False
        primary = RuntimeError("original pregrant fixture failure")
        cleanup = RuntimeError("owned fixture close failure")

        def close_then_fail(descriptor: int) -> None:
            nonlocal close_failed
            original_close(descriptor)
            if descriptor == writer and not close_failed:
                close_failed = True
                raise cleanup

        def read_actual_input() -> bytes:
            loop.call_soon_threadsafe(started.set)
            return pipes.read_input()

        reader = asyncio.create_task(asyncio.to_thread(read_actual_input))

        async def peer() -> None:
            nonlocal advanced
            await asyncio.shield(reader)
            advanced = True

        native = asyncio.create_task(peer())
        monkeypatch.setattr(os, "close", close_then_fail)
        try:
            async with asyncio.timeout(2):
                await started.wait()
                try:
                    raise primary
                finally:
                    await pipes.finish_peer(native, primary=sys.exception())
        except RuntimeError as error:
            assert error is primary
            assert primary.__notes__ == ["native fixture peer cleanup failed"]
            assert close_failed
            assert reader.done() and not reader.cancelled()
            assert type(reader.exception()) is AssertionError
            assert native.done() and not native.cancelled()
            assert type(native.exception()) is AssertionError
            assert not advanced
            assert pipes.native is None
            assert pipes._input_retired
            with pytest.raises(AssertionError):
                pipes.grant_session(1000)
        finally:
            # Independent safety retirement keeps a failed control bounded too.
            try:
                current = os.fstat(writer)
            except OSError as error:
                if error.errno != errno.EBADF:
                    raise
            else:
                assert (current.st_dev, current.st_ino, current.st_mode) == (
                    writer_identity.st_dev,
                    writer_identity.st_ino,
                    writer_identity.st_mode,
                )
                original_close(writer)
                pipes._handoff = tuple(fd for fd in pipes._handoff if fd != writer)
                pipes._input_retired = True
            try:
                await asyncio.gather(reader, native, return_exceptions=True)
            finally:
                pipes.close()
        assert len(os.listdir("/proc/self/fd")) == before_fds

    asyncio.run(run())
