from pathlib import Path
import ast, hashlib, json, subprocess
R=Path("C:/Users/NSDAA/CRYPTO");W=R/".claude/worktrees/p6-current-status-startup"
B=R/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E=B/"safebox-author-v1/actual-remaining243-diagnosis-v1/repair-v1"
assert not E.exists()
claim="668789a4d9d40d64ed37b522de45d2c8f9a41463"
subprocess.run(["git","merge-base","--is-ancestor",claim,"HEAD"],cwd=W,check=True)
name="tests/safebox/attestd/test_current_status_native_execution.py";p=W/name;before=p.read_bytes()
assert before==subprocess.check_output(["git","show","6022deb708bd66cd6e354048e1de45047edcab47:"+name],cwd=R)
assert hashlib.sha256(before).hexdigest()=="22eaa9e0c9354c3d807c24933f47624c59583be733c6429f5fdb0263ad284a88"
E.mkdir();(E/"BEFORE.py").write_bytes(before)
edits=[]
def edit(old,new):
 global source
 assert source.count(old)==1,old[:100]
 source=source.replace(old,new,1);edits.append((old,new))
source=before.decode("utf-8")
edit("import asyncio\n","import asyncio\nimport errno\n")
edit("import socket\n","import socket\nimport sys\n")
edit("    startup_data,\n)\nfrom trader_safebox.attestd import accounts",
     "    startup_data,\n)\nfrom trader_domain.clock import ManualClock\nfrom trader_safebox.attestd import accounts")
edit("        self.native: transport.HelperSession | None = None\n",
     "        self.native: transport.HelperSession | None = None\n        self._input_retired = False\n")
edit("        assert self.native is None\n        self.native = transport.HelperSession",
     "        assert self.native is None and not self._input_retired and len(self._handoff) == 3\n        self.native = transport.HelperSession")
edit('            return b"".join(chunks)\n        finally:\n            os.close(self.input)\n',
     '            # Fixture-only EOF cannot impersonate an admitted Root child.\n            assert self.native is not None\n            return b"".join(chunks)\n        finally:\n            os.close(self.input)\n')
method='''    async def finish_peer(
        self, peer: asyncio.Task[None], *, primary: BaseException | None
    ) -> None:
        """Retire the fixture writer and join its reader; prove no native cleanup."""
        cleanup_error: BaseException | None = None
        try:
            if self.native is None and not self._input_retired:
                assert len(self._handoff) == 3
                descriptor = self._handoff[0]
                self._handoff = self._handoff[1:]
                self._input_retired = True
                os.close(descriptor)
        except BaseException as error:
            cleanup_error = error
        try:
            await asyncio.gather(peer, return_exceptions=True)
        except BaseException as error:
            if cleanup_error is None:
                cleanup_error = error
        if cleanup_error is not None:
            if primary is None:
                raise cleanup_error
            primary.add_note("native fixture peer cleanup failed")

'''
edit("    def close_writers(self) -> None:\n",method+"    def close_writers(self) -> None:\n")
old_positive='''                finally:
                    eof.set()
                    await asyncio.gather(native, work, return_exceptions=True)
                    rpc.cancel()
                    await asyncio.gather(rpc, return_exceptions=True)
                    if result is not None:
                        result.close()
                    rig.close()
'''
new_positive='''                finally:
                    eof.set()
                    try:
                        await rig.pipes.finish_peer(native, primary=sys.exception())
                    finally:
                        await asyncio.gather(work, return_exceptions=True)
                        rpc.cancel()
                        await asyncio.gather(rpc, return_exceptions=True)
                        if result is not None:
                            result.close()
                        rig.close()
'''
edit(old_positive,new_positive)
old_negative='''                finally:
                    await asyncio.gather(native, return_exceptions=True)
                    rpc.cancel()
                    await asyncio.gather(rpc, return_exceptions=True)
                    rig.close()
'''
new_negative='''                finally:
                    try:
                        await rig.pipes.finish_peer(native, primary=sys.exception())
                    finally:
                        rpc.cancel()
                        await asyncio.gather(rpc, return_exceptions=True)
                        rig.close()
'''
edit(old_negative,new_negative)
test='''def test_pregrant_fixture_failure_preserves_primary_and_joins_actual_pipe_reader(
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
'''
append="\n\n"+test
source+=append
ast.parse(source)
inverse=source[:-len(append)]
for old,new in reversed(edits):
 assert inverse.count(new)==1,new[:100]
 inverse=inverse.replace(new,old,1)
assert inverse.encode("utf-8")==before
(E/"SCRIPTED_EDITS.json").write_text(json.dumps([{"before":a,"after":b} for a,b in edits],indent=2)+"\n",encoding="utf-8",newline="\n")
(E/"ADDED_CONTROL.py").write_text(test,encoding="utf-8",newline="\n")
(E/"PRE_FORMAT.py").write_text(source,encoding="utf-8",newline="\n")
assert p.read_bytes()==before
p.write_text(source,encoding="utf-8",newline="\n")
print("SOURCE1_IMPLEMENTED",hashlib.sha256(p.read_bytes()).hexdigest())
