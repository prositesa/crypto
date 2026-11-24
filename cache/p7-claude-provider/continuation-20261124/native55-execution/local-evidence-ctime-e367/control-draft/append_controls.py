class _EvidenceRead(os.PathLike[str]):
    """Real Linux file/FD transport with declared per-API metadata DATA only."""

    __slots__ = (
        "closed", "ctime_offset", "field", "held_calls", "mutation", "named_calls", "opened", "path"
    )

    def __init__(
        self,
        path: Path,
        *,
        ctime_offset: int = 0,
        mutation: str = "none",
        field: str = "st_ctime_ns",
    ) -> None:
        self.path = path
        self.ctime_offset = ctime_offset
        self.mutation = mutation
        self.field = field
        self.named_calls = 0
        self.held_calls = 0
        self.opened: list[int] = []
        self.closed: list[int] = []

    def __fspath__(self) -> str:
        return os.fspath(self.path)

    def lstat(self) -> os.stat_result:
        self.named_calls += 1
        meta = self.path.lstat()
        meta = _changed_record_meta(meta, "st_ctime_ns", self.ctime_offset)
        if self.mutation == "named" and self.named_calls == 2:
            meta = _changed_record_meta(meta, self.field, 1)
        return meta

    def is_symlink(self) -> bool:
        return self.path.is_symlink()

    def is_junction(self) -> bool:
        return self.path.is_junction()

    def open(self, path: os.PathLike[str], flags: int) -> int:
        assert flags & os.O_NOFOLLOW
        assert flags & os.O_CLOEXEC
        descriptor = os.open(path, flags)
        self.opened.append(descriptor)
        return descriptor

    def fstat(self, descriptor: int) -> os.stat_result:
        self.held_calls += 1
        meta = os.fstat(descriptor)
        if self.mutation == "cross" or (
            self.mutation == "held" and self.held_calls == 2
        ):
            meta = _changed_record_meta(meta, self.field, 1)
        return meta

    def close(self, descriptor: int) -> None:
        os.close(descriptor)
        self.closed.append(descriptor)

    def bind(self, monkeypatch: pytest.MonkeyPatch, platform: str) -> None:
        monkeypatch.setattr(
            incident,
            "os",
            SimpleNamespace(
                name=platform,
                open=self.open,
                fstat=self.fstat,
                read=os.read,
                close=self.close,
                O_RDONLY=os.O_RDONLY,
                O_NOFOLLOW=os.O_NOFOLLOW,
                O_CLOEXEC=os.O_CLOEXEC,
                O_NONBLOCK=os.O_NONBLOCK,
            ),
        )

    def assert_retired(self) -> None:
        assert len(self.opened) == 1
        assert self.closed == self.opened
        with pytest.raises(OSError, match="Bad file descriptor") as caught:
            os.fstat(self.opened[0])
        assert caught.value.errno == errno.EBADF


def _changed_record_meta(meta: os.stat_result, field: str, delta: int) -> os.stat_result:
    """Use the existing stat_result sequence/ns constructor for declared API DATA."""
    values = list(meta)
    indexes = {
        "st_mode": 0,
        "st_ino": 1,
        "st_dev": 2,
        "st_nlink": 3,
        "st_uid": 4,
        "st_gid": 5,
        "st_size": 6,
    }
    nanoseconds = {
        "st_atime_ns": meta.st_atime_ns,
        "st_mtime_ns": meta.st_mtime_ns,
        "st_ctime_ns": meta.st_ctime_ns,
    }
    if field in indexes:
        values[indexes[field]] += delta
    else:
        nanoseconds[field] += delta
    return os.stat_result(values, nanoseconds)


def test_record_reader_reads_real_linux_fd_and_retires_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert sys.platform == "linux"
    path = tmp_path / "record.json"
    raw = b'{"actual":"fd-read"}'
    path.write_bytes(raw)
    view = _EvidenceRead(path)
    view.bind(monkeypatch, "posix")
    assert incident._read_record(cast("Path", view), len(raw)) == raw
    assert view.named_calls == view.held_calls == 2
    view.assert_retired()


def test_record_reader_accepts_stable_windows_cross_api_ctime_data_on_real_linux_fd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert sys.platform == "linux"
    path = tmp_path / "record.json"
    raw = b'{"actual":"fd-read"}'
    path.write_bytes(raw)
    view = _EvidenceRead(path, ctime_offset=1_000_000)
    view.bind(monkeypatch, "nt")
    assert incident._read_record(cast("Path", view), len(raw)) == raw
    assert view.named_calls == view.held_calls == 2
    view.assert_retired()


def test_record_reader_keeps_linux_cross_api_ctime_strict_and_retires_real_fd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert sys.platform == "linux"
    path = tmp_path / "record.json"
    raw = b'{"actual":"fd-read"}'
    path.write_bytes(raw)
    view = _EvidenceRead(path, ctime_offset=1_000_000)
    view.bind(monkeypatch, "posix")
    with pytest.raises(ValueError, match=r"^EVIDENCE$"):
        incident._read_record(cast("Path", view), len(raw))
    view.assert_retired()


@pytest.mark.parametrize("mutation", ["named", "held"])
@pytest.mark.parametrize("field", ["st_ctime_ns", "st_mtime_ns"])
def test_record_reader_keeps_each_api_ctime_and_mtime_change_strict_on_windows_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutation: str, field: str
) -> None:
    assert sys.platform == "linux"
    path = tmp_path / "record.json"
    raw = b'{"actual":"fd-read"}'
    path.write_bytes(raw)
    view = _EvidenceRead(path, ctime_offset=1_000_000, mutation=mutation, field=field)
    view.bind(monkeypatch, "nt")
    with pytest.raises(ValueError, match=r"^EVIDENCE$"):
        incident._read_record(cast("Path", view), len(raw))
    view.assert_retired()


@pytest.mark.parametrize(
    "field",
    ["st_dev", "st_ino", "st_mode", "st_uid", "st_gid", "st_nlink", "st_size", "st_mtime_ns"],
)
def test_record_reader_keeps_all_eight_cross_api_fields_strict_on_windows_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, field: str
) -> None:
    assert sys.platform == "linux"
    path = tmp_path / "record.json"
    raw = b'{"actual":"fd-read"}'
    path.write_bytes(raw)
    view = _EvidenceRead(path, ctime_offset=1_000_000, mutation="cross", field=field)
    view.bind(monkeypatch, "nt")
    with pytest.raises(ValueError, match=r"^EVIDENCE$"):
        incident._read_record(cast("Path", view), len(raw))
    view.assert_retired()
