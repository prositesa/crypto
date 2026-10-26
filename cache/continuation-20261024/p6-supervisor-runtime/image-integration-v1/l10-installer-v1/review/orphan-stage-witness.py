# READ-ONLY REVIEW WITNESS PROPOSAL; NOT EXECUTED; reuse existing release-tool fixtures.
def test_failed_stage_open_does_not_poison_subsequent_install(root, monkeypatch):
    import errno
    original = release.Directory.child
    failed = False

    def fail_once(directory, name, *, group=None):
        nonlocal failed
        if directory is root and name.startswith("stage-") and not failed:
            failed = True
            raise OSError(errno.EMFILE, "synthetic stage-open failure")
        return original(directory, name, group=group)

    monkeypatch.setattr(release.Directory, "child", fail_once)
    receiver = release.Receiver(root, UnitCommands(), None, None)
    data = bundle()
    with pytest.raises(OSError):
        receiver.install(data)
    monkeypatch.setattr(release.Directory, "child", original)
    observed = None
    try:
        observed = receiver.install(data)
    except OSError:
        pass
    assert observed is not None, "failed stage creation left an inventory-poisoning orphan"
    assert observed["state"] == "STAGED"
