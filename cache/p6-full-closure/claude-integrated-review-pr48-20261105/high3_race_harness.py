from pathlib import Path
p=Path(__file__).parent/'high3-repair/v2/files/tests/unit/service/test_safety_boot.py'
s=p.read_text(encoding='utf-8');a=s.index('@pytest.mark.parametrize("contender"')
new='''class _NativeCustodyRace:
    """Delegating native instrumentation, bounded scheduling and exact cleanup."""

    def __init__(self, directory: Path) -> None:
        from threading import Lock  # noqa: PLC0415

        from trader.execution.ejournal import JournalCustody, StateDirectory  # noqa: PLC0415

        self.custody = JournalCustody(directory, os.geteuid())
        native = self.custody._directory
        assert type(native) is StateDirectory
        self.watched, self.descriptor = native, self.custody._lock
        self.held = os.fstat(self.descriptor)
        self.entered, self.second_started, self.second_checked = Event(), Event(), Event()
        self.release, self.native_closed = Event(), Event()
        self.observations = Lock()
        self.checks = 0
        self.closes: list[tuple[int, int]] = []
        self.original_check, self.original_close = StateDirectory.file_check, os.close

    def checked(self, native: object, name: str, fd: int) -> None:
        from trader.execution.ejournal import StateDirectory  # noqa: PLC0415

        assert isinstance(native, StateDirectory)
        self.original_check(native, name, fd)  # Actual inode/owner/path checks.
        if native is self.watched and name == ".journal.lock" and fd == self.descriptor:
            with self.observations:
                self.checks += 1
                first = self.checks == 1
            if first:
                self.entered.set()
            else:
                self.second_checked.set()
            assert self.release.wait(timeout_s())

    def closed(self, fd: int) -> None:
        identity = None
        if fd == self.descriptor:
            info = os.fstat(fd)
            identity = info.st_dev, info.st_ino
        self.original_close(fd)  # Never fake a close or its return value.
        if identity is not None and identity == (self.held.st_dev, self.held.st_ino):
            with self.observations:
                self.closes.append(identity)
            self.native_closed.set()

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from trader.execution.ejournal import StateDirectory  # noqa: PLC0415

        def checked(native: StateDirectory, name: str, fd: int) -> None:
            self.checked(native, name, fd)

        monkeypatch.setattr(StateDirectory, "file_check", checked)
        monkeypatch.setattr(os, "close", self.closed)

    def attempt(self, action: str, started: Event | None = None) -> tuple[str, object]:
        if started is not None:
            started.set()
        try:
            if action == "take":
                return "taken", self.custody.take(os.geteuid())
            self.custody.close()
        except (OSError, SinkFailureError) as error:
            return "error", error
        else:
            return "closed", None

    def run(self, contender: str) -> list[tuple[str, object]]:
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(self.attempt, "take")
            pending = [first]
            try:
                assert self.entered.wait(timeout_s())
                pending.append(pool.submit(self.attempt, contender, self.second_started))
                assert self.second_started.wait(timeout_s())
                # Real bounded observation only, never a forged positive wait.
                # Old take/take reaches another actual check; old close closesFD.
                observed = self.second_checked if contender == "take" else self.native_closed
                observed.wait(timeout_s() / 2)
            finally:
                self.release.set()
                outcomes = [future.result(timeout_s()) for future in pending]
        return outcomes

    @staticmethod
    def returned(outcomes: list[tuple[str, object]]) -> list[tuple[object, int]]:
        from trader.execution.ejournal import StateDirectory  # noqa: PLC0415

        taken: list[tuple[object, int]] = []
        for kind, value in outcomes:
            if kind == "taken":
                assert isinstance(value, tuple)
                assert len(value) == 2
                native, fd = value
                assert type(native) is StateDirectory
                assert type(fd) is int
                taken.append((native, fd))
        return taken

    def cleanup(self, taken: list[tuple[object, int]]) -> None:
        from trader.execution.ejournal import StateDirectory  # noqa: PLC0415

        self.custody.close()
        seen: set[tuple[int, int]] = set()
        for native, fd in taken:
            assert isinstance(native, StateDirectory)
            identity = id(native), fd
            if identity not in seen:
                seen.add(identity)
                self.original_close(fd)
                native.close()
        self.watched.close()


@pytest.mark.parametrize("contender", ["take", "close"])
def test_native_custody_one_use_is_serialized_across_real_syscalls(
    inputs: Inputs, monkeypatch: pytest.MonkeyPatch, contender: str
) -> None:
    _settings, _store, directory = inputs
    previous(inputs)
    race = _NativeCustodyRace(directory)
    race.install(monkeypatch)
    taken: list[tuple[object, int]] = []
    try:
        outcomes = race.run(contender)
        taken = race.returned(outcomes)
        assert len(taken) == 1, outcomes
        errors = [value for kind, value in outcomes if kind == "error"]
        if contender == "take":
            assert len(errors) == 1
            assert isinstance(errors[0], SinkFailureError)
            assert str(errors[0]) == "JOURNAL_CUSTODY_CONSUMED"
        else:
            assert errors == []
            assert [kind for kind, _value in outcomes].count("closed") == 1
        assert race.closes == []
        final_stat = os.fstat(taken[0][1])
        assert (final_stat.st_dev, final_stat.st_ino) == (race.held.st_dev, race.held.st_ino)
    finally:
        # Old unsafe output may alias the same actual owner. Cleanup closes
        # each real owner once, never an unrelated reused numeric descriptor.
        race.cleanup(taken)
'''
p.write_text(s[:a]+new,encoding='utf-8')
print('Native harness responsibilities separated; whole old prefix retained')
