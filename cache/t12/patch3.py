def edit(path, pairs):
    s = open(path, encoding="utf-8", newline="").read()
    for old, new in pairs:
        assert old in s, (path, old[:70])
        s = s.replace(old, new, 1)
    open(path, "w", encoding="utf-8", newline="").write(s)


edit(
    "tests/unit/marketdata/test_book_sync_core.py",
    [
        (
            "    assert world.world.view.book(BTC, None) is not None\n    view = world.world.view.book(BTC, None)\n    assert (view is not None and view.last_update_id == 105) or view.last_update_id == 100",
            "    view = world.world.view.book(BTC, None)\n    assert view is not None\n    assert view.last_update_id == 105  # the foreign event was not applied",
        ),
    ],
)
edit(
    "tests/unit/marketdata/bookrig.py",
    [
        (
            '    sync.set_fault_sink(\n        lambda link, generation, symbols: rig.supervisor.restart_link(\n            link, generation, f"{len(symbols)} books broke together"\n        )\n    )\n',
            '\n    def restart(link: str, generation: int, symbols: tuple[str, ...]) -> None:\n        rig.supervisor.restart_link(link, generation, f"{len(symbols)} books broke together")\n\n    sync.set_fault_sink(restart)\n',
        ),
    ],
)
print("ok")
