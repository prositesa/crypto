

def test_probe_store_reports_the_unknown_device_warn_once_per_file(
    clock: ManualClock, data_dir: Path, wal_database: DatabaseSettings
) -> None:
    """Reviewer probe (not in the real tree): the store-level WARN report and its per-file key."""
    mounts = local_disk_mounts(data_dir, device_path=None, source="/dev/disk/by-label/trader")
    with Store(clock, mounts=mounts) as store:
        store.open_reader(wal_database)
        (assessment,) = store.volume_assessments
        assert (assessment.grade, assessment.label) == (VolumeGrade.WARN, VOLUME_DEVICE_UNKNOWN_LABEL)
        store.open_reader(wal_database)
        assert len(store.volume_assessments) == 1
