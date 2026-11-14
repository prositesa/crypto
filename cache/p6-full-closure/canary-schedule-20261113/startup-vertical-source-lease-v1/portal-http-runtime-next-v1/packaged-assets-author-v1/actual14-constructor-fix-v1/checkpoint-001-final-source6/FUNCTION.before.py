def test_internal_constructor_new_is_refused_before_any_foreign_hook_or_native_open(
    monkeypatch: pytest.MonkeyPatch, kind: str, raises: bool
) -> None:
    assets.PortalAssets()
    owner = assets._Handle if kind == "handle" else assets.PortalAsset
    foreign: list[str] = []
    opened: list[str] = []
    original_open = os.open
    previous = sys.getprofile()
    before = _fd_state()

    def donor(cls: type[object], *_args: object, **_kwargs: object) -> object:
        foreign.append("FOREIGN_NEW")
        if raises:
            raise LookupError("synthetic constructor DATA")
        return object.__new__(cls)

    def observe(_frame: FrameType, event: str, argument: object) -> None:
        if event == "c_call" and argument is original_open:
            opened.append("OPEN")

    with monkeypatch.context() as patch:
        patch.setattr(owner, "__new__", staticmethod(donor))
        sys.setprofile(observe)
        try:
            try:
                assets.PortalAssets()
            except assets.PortalAssetsHeldError as error:
                outcome: assets.PortalAssetsHeldError | None = error
            else:
                outcome = None
        finally:
            sys.setprofile(previous)
    after_failure = _fd_state()
    restored = assets.PortalAssets().select("/")
    after_restore = _fd_state()
    assert type(outcome) is assets.PortalAssetsHeldError
    assert foreign == []
    assert opened == []
    assert type(restored) is assets.PortalAsset
    assert before == after_failure == after_restore
