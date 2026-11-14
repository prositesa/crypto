from pathlib import Path
p=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-portal-arabic-assets/tests/unit/dash/test_assets.py")
s=p.read_text(encoding="utf-8")
s=s.replace("if TYPE_CHECKING:\n", "if TYPE_CHECKING:\n    from _typeshed import TraceFunction\n\n",1)
start=s.index("def test_actual_read_source_hold_uses_only_retained_original_retirement(")
stop=s.index('\n\n@pytest.mark.parametrize("kind"',start)
s=s[:start]+'''def test_actual_read_source_hold_uses_only_retained_original_retirement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, via_owner: bool, mutation: str
) -> None:
    assets.PortalAssets()
    row = _spec(("app.js",))
    foreign: list[str] = []
    owned: dict[int, tuple[int, int, int]] = {}
    with _asset_files(tmp_path) as files:
        before = _fd_state()
        with monkeypatch.context() as patch:
            with _repair_source_observer(patch, mutation, owned, foreign) as changed:
                try:
                    if via_owner:
                        assets.PortalAssets()
                    else:
                        assets._read(files.descriptor, row)
                except assets.PortalAssetsHeldError as error:
                    outcome: assets.PortalAssetsHeldError | None = error
                else:
                    outcome = None
            after_failure = _fd_state()
            _repair_cleanup_extras(before, owned)
        healthy_value = assets.PortalAssets().select("/")
        restored = assets._read(files.descriptor, row)
        after_restore = _fd_state()
    assert changed == ["CHANGED"]
    assert type(outcome) is assets.PortalAssetsHeldError
    assert foreign == []
    assert owned
    assert before == after_failure == after_restore
    assert type(healthy_value) is assets.PortalAsset
    assert restored == _package_root().joinpath(*row.relative).read_bytes()
''' +s[stop:]
start=s.index("def test_open_allocation_primary_keeps_native_close_secondary_and_owned_debt(")
s=s[:start]+'''def test_open_allocation_primary_keeps_native_close_secondary_and_owned_debt(
    tmp_path: Path,
) -> None:
    row = _spec(("app.js",))
    primary = MemoryError("synthetic allocation DATA")
    secondary = OSError("synthetic original-close DATA")
    owned: dict[int, tuple[int, int, int]] = {}
    with _asset_files(tmp_path) as files:
        before = _fd_state()
        with _repair_allocation_and_close_fault(primary, secondary, owned) as effects:
            try:
                assets._read(files.descriptor, row)
            except MemoryError as error:
                outcome: MemoryError | None = error
            else:
                outcome = None
        after_failure = _fd_state()
        _repair_cleanup_extras(before, owned)
        healthy = assets._read(files.descriptor, row)
        after_restore = _fd_state()
    assert effects == ["ALLOCATED", "CLOSE_ATTEMPTED"]
    assert outcome is primary
    assert outcome.__cause__ is secondary
    assert set(after_failure) - set(before) == set(owned)
    assert before == after_restore
    assert healthy == _package_root().joinpath(*row.relative).read_bytes()
'''
s+='''

@contextmanager
def _repair_source_observer(
    patch: pytest.MonkeyPatch,
    mutation: str,
    owned: dict[int, tuple[int, int, int]],
    foreign: list[str],
) -> Iterator[list[str]]:
    read_code = assets._read_bytes.__code__
    init_code = assets._Handle.__init__.__code__
    native_read, native_stat = os.read, os.fstat
    foreign_code = _repair_foreign.__code__
    changed: list[str] = []
    previous = sys.getprofile()

    def observe(frame: FrameType, event: str, argument: object) -> None:
        if event == "call" and frame.f_code is foreign_code:
            foreign.append("FOREIGN")
        if event == "call" and frame.f_code is init_code:
            descriptor = frame.f_locals["descriptor"]
            info = native_stat(descriptor)
            owned[descriptor] = (info.st_dev, info.st_ino, info.st_mode)
        if event == "c_call" and frame.f_code is read_code and argument is native_read and not changed:
            changed.append("CHANGED")
            if mutation == "field":
                patch.setattr(assets._Handle, "descriptor", property(_repair_foreign))
            elif mutation in {"finish-code", "close-code"}:
                target = assets._finish if mutation == "finish-code" else assets._close_all
                patch.setattr(target, "__code__", foreign_code)
            else:
                patch.setattr(assets, mutation, _repair_foreign)

    sys.setprofile(observe)
    try:
        yield changed
    finally:
        sys.setprofile(previous)


@contextmanager
def _repair_allocation_and_close_fault(
    primary: MemoryError,
    secondary: OSError,
    owned: dict[int, tuple[int, int, int]],
) -> Iterator[list[str]]:
    init_code, open_code = assets._Handle.__init__.__code__, assets._open.__code__
    native_close, native_stat = os.close, os.fstat
    effects: list[str] = []
    previous, previous_trace = sys.getprofile(), sys.gettrace()

    def close_observer(frame: FrameType, event: str, argument: object) -> None:
        if event == "c_call" and frame.f_code is open_code and argument is native_close:
            effects.append("CLOSE_ATTEMPTED")
            raise secondary

    def allocation_observer(frame: FrameType, event: str, _argument: object) -> None:
        if event == "call" and frame.f_code is init_code and not effects:
            descriptor = frame.f_locals["descriptor"]
            info = native_stat(descriptor)
            owned[descriptor] = (info.st_dev, info.st_ino, info.st_mode)
            effects.append("ALLOCATED")
            raise primary

    def trace(frame: FrameType, event: str, argument: object) -> TraceFunction | None:
        if event == "exception" and frame.f_code is open_code:
            error = argument[1] if isinstance(argument, tuple) else None
            if error is primary:
                sys.setprofile(close_observer)
        return trace

    sys.settrace(trace)
    sys.setprofile(allocation_observer)
    try:
        yield effects
    finally:
        sys.setprofile(previous)
        sys.settrace(previous_trace)
'''
p.write_bytes(s.encode("utf-8"))

