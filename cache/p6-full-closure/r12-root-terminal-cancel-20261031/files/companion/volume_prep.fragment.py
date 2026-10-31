# Inserted only into the closed native driver; uses its unchanged fixed helpers.
def prepare_owned_volume():
    """Initialize only the empty same-volume RW root; no recursive/path chown."""
    assert os.getresuid() == os.getresgid() == (0, 0, 0)
    before_view = context_mount_view()
    descriptors = []
    result = None
    try:
        for path in ("/scratch", "/run/trader-brain-context"):
            descriptors.append(
                os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
            )
        rw, ro = descriptors
        before = file_stamp(os.fstat(rw))
        assert before == file_stamp(os.fstat(ro))
        assert (
            before
            == file_stamp(os.lstat("/scratch"))
            == file_stamp(os.lstat("/run/trader-brain-context"))
        )
        assert stat.S_ISDIR(before[2]) and not before[2] & 0o022 and before[5] >= 2
        assert (before[0], before[1]) == (
            before_view["/scratch"]["device"],
            before_view["/scratch"]["inode"],
        )
        assert os.listdir(rw) == os.listdir(ro) == []
        assert not os.fstatvfs(rw).f_flag & os.ST_RDONLY
        assert os.fstatvfs(ro).f_flag & os.ST_RDONLY
        # The immutable host wrapper created/inspected this one fresh named volume,
        # and bound only its two exact views. Native identity/emptiness fence first.
        os.fchown(rw, 0, 0)
        os.fchmod(rw, 0o755)
        os.fsync(rw)
        after = file_stamp(os.fstat(rw))
        assert after == file_stamp(os.fstat(ro))
        assert (
            after
            == file_stamp(os.lstat("/scratch"))
            == file_stamp(os.lstat("/run/trader-brain-context"))
        )
        assert after[:2] == before[:2] and after[5:8] == before[5:8]
        assert after[2:5] == [stat.S_IFDIR | 0o755, 0, 0]
        assert os.listdir(rw) == os.listdir(ro) == []
        assert context_mount_view() == before_view
        result = {
            "status": "IR26_OWNED_VOLUME_PREP",
            "rw_path": "/scratch",
            "ro_path": "/run/trader-brain-context",
            "before_full_stamp": before,
            "after_full_stamp": after,
            "mount_before": before_view,
            "mount_after": context_mount_view(),
            "empty_before": True,
            "empty_after": True,
            "aliases_path_fd_full_identity_held": True,
            "rw_native_writable": True,
            "ro_native_readonly": True,
        }
    finally:
        closed = []
        for descriptor in descriptors:
            os.close(descriptor)
            try:
                os.fstat(descriptor)
            except OSError as error:
                assert error.errno == errno.EBADF
                closed.append(True)
            else:
                raise AssertionError("OWNED_VOLUME_PREP_FD_NOT_CLOSED")
        if result is not None:
            result["fds_closed"] = closed
    assert result is not None
    return result
