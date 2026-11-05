from pathlib import Path
p=Path(__file__).parent/'high3-repair/causal-old4c/files/tests/unit/service/test_safety_boot_causal.py'
s=p.read_text(encoding='utf-8').replace('from trader.execution.ejournal import EmergencyJournal','from trader.config.settings import Settings\nfrom trader.execution.ejournal import EmergencyJournal')
a=s.index('        directory = settings.bootstrap.data_path() / "emergency"');z=s.index('        current = directory /',a)
replacement='''        directory = settings.bootstrap.data_path() / "emergency"
        original, prefix = _previous_boot(settings, store, directory, torn=torn)
        previous = directory / (PRIOR_UUID + ".ejl")
'''
s=s[:a]+replacement+s[z:]
s=s.replace('    prealloc = settings.values["exec.ejournal.prealloc_mb"]\n','').replace('    spares = settings.values["exec.ejournal.spare_files"]\n','').replace('    assert type(prealloc) is int\n','').replace('    assert type(spares) is int\n','')
anchor='@pytest.mark.parametrize("torn", [False, True])'
helper='''def _previous_boot(
    settings: Settings, store: ExecutionStoreRuntime, directory: Path, *, torn: bool
) -> tuple[bytes, bytes]:
    """Construct previous-format native files through only existing4c producers."""
    budget = settings.values["exec.journal.db_timeout_ms"]
    prealloc = settings.values["exec.ejournal.prealloc_mb"]
    spares = settings.values["exec.ejournal.spare_files"]
    assert type(budget) is int
    assert type(prealloc) is int
    assert type(spares) is int
    directory.mkdir(mode=0o700)
    with closing(EmergencyJournal(
        directory, PRIOR_UUID, store.clock, owner_uid=os.geteuid(),
        prealloc_mb=prealloc, spare_files=spares,
    )) as prior:
        ControlFallback.provision(
            prior, StoreControlAudit(store.core_writer, timeout_ms=budget), timeout_ms=budget
        ).close()
        prior.reserve(safety_record())
    previous = directory / (PRIOR_UUID + ".ejl")
    original = previous.read_bytes()
    prefix = original.split(b"\\0", 1)[0]
    if torn:
        with previous.open("r+b") as native:
            native.seek(len(prefix))
            native.write(b'{"incomplete":')
            native.flush()
            os.fsync(native.fileno())
        original = previous.read_bytes()
    return original, prefix


'''
assert anchor in s;s=s.replace(anchor,helper+anchor);p.write_text(s,encoding='utf-8')
