from pathlib import Path
import ast,hashlib,json
R=Path("C:/Users/NSDAA/CRYPTO");W=R/".claude/worktrees/p6-current-status-startup"
E=R/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/safebox-author-v1/actual-remaining243-diagnosis-v1/repair-v1"
p=W/"tests/safebox/attestd/test_current_status_native_execution.py";old=p.read_bytes()
assert hashlib.sha256(old).hexdigest()=="074d0de22178d2ac5a233d32c2c28a645109bda96001fa7068711e07cdb6d296"
source=old.decode("utf-8")
assert source.count("from dataclasses import replace\n")==1
source=source.replace("from dataclasses import replace\n","from dataclasses import replace\nfrom pathlib import Path\n",1)
assert source.count("    from pathlib import Path\n")==1
source=source.replace("    from pathlib import Path\n","",1)
a="        assert self.native is None and not self._input_retired and len(self._handoff) == 3\n"
assert source.count(a)==1
source=source.replace(a,"        assert self.native is None\n        assert not self._input_retired\n        assert len(self._handoff) == 3\n",1)
assert source.count("        except BaseException as error:\n")==2
source=source.replace("        except BaseException as error:\n","        except BaseException as error:  # noqa: BLE001 -- Preserve any original primary.\n")
start=source.index("def test_pregrant_fixture_failure_preserves_primary_and_joins_actual_pipe_reader(")
prefix=source[:start].rstrip()+"\n\n\n"
new='''class PregrantPipeFailure:
    """One real-pipe control's resources; it supplies no Root session or cleanup."""

    def __init__(self, pipes: StartupNativePipes) -> None:
        self.pipes = pipes
        self.writer = pipes._handoff[0]
        self.writer_identity = os.fstat(self.writer)
        self.original_close = os.close
        self.loop = asyncio.get_running_loop()
        self.started = asyncio.Event()
        self.advanced = False
        self.close_failed = False
        self.primary = RuntimeError("original pregrant fixture failure")
        self.cleanup = RuntimeError("owned fixture close failure")
        self.reader = asyncio.create_task(asyncio.to_thread(self.read_actual_input))
        self.native = asyncio.create_task(self.peer())

    def close_then_fail(self, descriptor: int) -> None:
        self.original_close(descriptor)
        if descriptor == self.writer and not self.close_failed:
            self.close_failed = True
            raise self.cleanup

    def read_actual_input(self) -> bytes:
        self.loop.call_soon_threadsafe(self.started.set)
        return self.pipes.read_input()

    async def peer(self) -> None:
        await asyncio.shield(self.reader)
        self.advanced = True

    def retire_original_writer(self) -> None:
        """Independent bounded safety cleanup, even when the control fails."""
        try:
            current = os.fstat(self.writer)
        except OSError as error:
            if error.errno != errno.EBADF:
                raise
        else:
            assert (current.st_dev, current.st_ino, current.st_mode) == (
                self.writer_identity.st_dev,
                self.writer_identity.st_ino,
                self.writer_identity.st_mode,
            )
            self.original_close(self.writer)
            self.pipes._handoff = tuple(fd for fd in self.pipes._handoff if fd != self.writer)
            self.pipes._input_retired = True

    async def close(self) -> None:
        try:
            self.retire_original_writer()
        finally:
            try:
                await asyncio.gather(self.reader, self.native, return_exceptions=True)
            finally:
                self.pipes.close()


def test_pregrant_fixture_failure_preserves_primary_and_joins_actual_pipe_reader(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        before_fds = len(tuple(Path("/proc/self/fd").iterdir()))
        pipes = StartupNativePipes(ManualClock(0))
        rig = PregrantPipeFailure(pipes)
        monkeypatch.setattr(os, "close", rig.close_then_fail)
        try:
            async with asyncio.timeout(2):
                await rig.started.wait()
                with pytest.raises(RuntimeError) as caught:
                    try:
                        raise rig.primary
                    finally:
                        await pipes.finish_peer(rig.native, primary=sys.exception())
            assert caught.value is rig.primary
            assert rig.primary.__notes__ == ["native fixture peer cleanup failed"]
            assert rig.close_failed
            assert rig.reader.done()
            assert not rig.reader.cancelled()
            assert type(rig.reader.exception()) is AssertionError
            assert rig.native.done()
            assert not rig.native.cancelled()
            assert type(rig.native.exception()) is AssertionError
            assert not rig.advanced
            assert pipes.native is None
            assert pipes._input_retired
            with pytest.raises(AssertionError):
                pipes.grant_session(1000)
        finally:
            await rig.close()
        assert len(tuple(Path("/proc/self/fd").iterdir())) == before_fds

    asyncio.run(run())
'''
candidate=prefix+new;ast.parse(candidate)
(E/"STATIC001_REFINEMENT.json").write_text(json.dumps({"preserved_source_sha256":hashlib.sha256(old).hexdigest(),"actual_static":"Ruff10 style diagnostics, formatPASS, strictMypy1PASS","change":"split new assertions, Path preference, explicit pytest.raises, factor only new causal resource-owner control; two narrowly documented primary-preserving BaseException cleanup sites retain unknown/cancel semantics","no_business_payload_or_production_change":True},indent=2)+"\n",encoding="utf-8",newline="\n")
assert p.read_bytes()==old
p.write_text(candidate,encoding="utf-8",newline="\n")
print("SOURCE1_REFINED",hashlib.sha256(p.read_bytes()).hexdigest())
