import pathlib

p = pathlib.Path("tests/unit/marketdata/test_static_rules.py")
t = p.read_text(encoding="utf-8")


def rep(old: str, new: str) -> None:
    global t
    assert old in t, old[:90]
    t = t.replace(old, new, 1)


rep(
    """Static rules of the hub package (tasks T10 to T13): what it may import, what it may not call.""",
    """Static rules of the hub package (tasks T10 to T14): what it may import, what it may not call.""",
)
rep(
    """topcheck; the verdict publisher of task T13) are synchronous: only the feeds, the loop monitor, the
supervisor, the snapshot scheduler and the session of the hub use ``asyncio`` (the other
asynchronous modules of task T13, the reconciler, the refreshers, the clock keeper and the metered
REST port, only define coroutines).""",
    """topcheck; the verdict publisher of task T13; the candle store and its packed series of task T14)
are synchronous: only the feeds, the loop monitor, the supervisor, the snapshot scheduler, the
session of the hub, the history bootstrap and the candle keeper use ``asyncio`` (the other
asynchronous modules of task T13, the reconciler, the refreshers, the clock keeper and the metered
REST port, only define coroutines).""",
)
rep(
    """    "topcheck",
    "publisher",
)
ASYNC_MODULES: Final = frozenset({"feeds", "loopmon", "supervisor", "snapshots", "session"})
ALLOWED_ROOTS: Final = frozenset(
    {
        "asyncio",
        "collections",""",
    """    "topcheck",
    "publisher",
    "candle_series",
    "candle_store",
)
ASYNC_MODULES: Final = frozenset(
    {"feeds", "loopmon", "supervisor", "snapshots", "session", "history", "candle_keeper"}
)
ALLOWED_ROOTS: Final = frozenset(
    {
        "array",
        "asyncio",
        "bisect",
        "collections",""",
)
rep(
    """@pytest.mark.parametrize("path", MODULES, ids=lambda path: path.stem)
def test_every_module_names_its_owner_document_and_its_phase""",
    """def test_the_modules_of_task_t14_exist() -> None:
    names = {path.stem for path in MODULES}
    assert names >= {"candle_series", "candle_store", "history", "candle_keeper"}


@pytest.mark.parametrize("path", MODULES, ids=lambda path: path.stem)
def test_every_module_names_its_owner_document_and_its_phase""",
)
rep(
    """def test_only_the_feeds_the_monitor_the_supervisor_the_scheduler_and_the_session_use_asyncio() -> (
    None
):""",
    """def test_only_the_asynchronous_modules_use_asyncio() -> None:""",
)
p.write_text(t, encoding="utf-8", newline="\n")
print("patched")
