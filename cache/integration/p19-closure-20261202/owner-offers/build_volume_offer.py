"""Build an UNAPPLIED owner proposal from named Git objects; never edit the checkout."""

import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

SOURCE = Path("C:/Users/NSDAA/.codex/worktrees/phase19-closure/CRYPTO")
DEST = Path(__file__).parent
BASE = "19526bc0fc7aaee6745ea1646dadb7b8c81811dc"
PATHS = (
    "src/trader/store/constants.py",
    "src/trader/store/errors.py",
    "src/trader/store/volume.py",
    "src/trader/store/store.py",
    "tests/unit/store/test_volume.py",
)


def git(*args: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(SOURCE), *args], check=True, capture_output=True
    ).stdout


original = {path: git("show", f"{BASE}:{path}").decode("utf-8") for path in PATHS}
draft = original.copy()


def replace(path: str, before: str, after: str) -> None:
    if draft[path].count(before) != 1:
        raise RuntimeError(f"not one exact proposal span: {path}: {before[:60]!r}")
    draft[path] = draft[path].replace(before, after, 1)


constants = PATHS[0]
replace(constants, "MOUNTINFO_MOUNT_POINT_FIELD: Final = 4\n", "MOUNTINFO_MOUNT_POINT_FIELD: Final = 4\nMOUNTINFO_OPTIONS_FIELD: Final = 5\n")
replace(constants, "# The two fields that follow the hyphen and are read here: the file system type and the source.\nMOUNTINFO_TAIL_FIELDS: Final = 2\n", "# proc(5): type, source and super options follow the hyphen.\nMOUNTINFO_TAIL_FIELDS: Final = 3\nMOUNTINFO_SUPER_OPTIONS_FIELD: Final = 2\n")
replace(PATHS[1], '    VOLUME_NOT_LOCAL_DISK = "VOLUME_NOT_LOCAL_DISK"\n', '    VOLUME_NOT_LOCAL_DISK = "VOLUME_NOT_LOCAL_DISK"\n    STORE_READONLY = "STORE_READONLY"\n')

volume = PATHS[2]
replace(volume, "    MOUNTINFO_MOUNT_POINT_FIELD,\n", "    MOUNTINFO_MOUNT_POINT_FIELD,\n    MOUNTINFO_OPTIONS_FIELD,\n")
replace(volume, "    MOUNTINFO_SEPARATOR,\n", "    MOUNTINFO_SEPARATOR,\n    MOUNTINFO_SUPER_OPTIONS_FIELD,\n")
replace(volume, "    source: str\n\n\nclass VolumeGrade", "    source: str\n    mount_options: tuple[str, ...] = ()\n    super_options: tuple[str, ...] = ()\n\n\nclass VolumeGrade")
replace(volume, "def parse_mount_table(text: bytes)", '''def _options(field: bytes, number: int) -> tuple[str, ...]:
    """Decode each option after splitting the kernel's comma-delimited field."""
    parts = field.split(b",")
    if any(not part for part in parts):
        raise _malformed(number, "an empty mount option")
    options = tuple(_decode(part) for part in parts)
    if len({"ro", "rw"}.intersection(options)) != 1:
        raise _malformed(number, "mount options need exactly one ro or rw mode")
    return options


def parse_mount_table(text: bytes)''')
replace(volume, "        if len(tail) < MOUNTINFO_TAIL_FIELDS:\n            raise _malformed(number, \"no file system type and source after the separator\")\n", "        if len(tail) != MOUNTINFO_TAIL_FIELDS:\n            raise _malformed(number, \"expected type, source and super options after the separator\")\n")
replace(volume, "                source=_decode(tail[1]),\n", "                source=_decode(tail[1]),\n                mount_options=_options(fields[MOUNTINFO_OPTIONS_FIELD], number),\n                super_options=_options(tail[MOUNTINFO_SUPER_OPTIONS_FIELD], number),\n")
replace(volume, "def require_local_disk(path: Path, mounts: MountSource | None = None) -> VolumeAssessment:\n", '''def _require_write_options(entry: MountEntry) -> None:
    """FN23: writes require a writable mount with durable commit ordering."""
    options = set(entry.mount_options) | set(entry.super_options)
    if "ro" in options:
        raise StoreError(
            StoreRefusal.STORE_READONLY,
            f"{entry.mount_point} is mounted read-only; database writes are refused",
        )
    unsafe = options & {"nobarrier", "barrier=0", "data=writeback"}
    if unsafe:
        raise StoreError(
            StoreRefusal.VOLUME_NOT_LOCAL_DISK,
            f"{entry.mount_point} disables durable commit ordering ({', '.join(sorted(unsafe))}); "
            "database writes are refused (FN23)",
        )


def require_local_disk(
    path: Path, mounts: MountSource | None = None, *, for_write: bool = True
) -> VolumeAssessment:
''')
replace(volume, '    """Judge the volume of the database file ``path`` (module docstring) and grade it.\n', '''    """Judge the database volume; writers also require writable, durable mount options.

    ``for_write=False`` is only a volume assessment for the Store's actual mode=ro
    reader. It does not open a connection or grant permission to write.
''')
replace(volume, "    source = SystemMounts() if mounts is None else mounts\n    resolved = os.path.realpath(path)\n", "    if type(for_write) is not bool:\n        raise TypeError(\"for_write must be a native bool\")\n    source = SystemMounts() if mounts is None else mounts\n    resolved = os.path.realpath(path)\n")
replace(volume, "    device_path = _device_path(entry, source)\n", "    if for_write:\n        _require_write_options(entry)\n    device_path = _device_path(entry, source)\n")
replace(volume, "* ext4, xfs and btrfs are local disk file systems and are accepted;\n", "* ext4, xfs and btrfs are local disk file systems; writers additionally reject ro, nobarrier,\n  barrier=0 and data=writeback from either mount or super options (FN23);\n")

store = PATHS[3]
replace(store, '        volume = self._precheck(settings)\n        database = resolve_database_file(settings.path, create=False)\n', '        volume = self._precheck(settings, for_write=False)\n        database = resolve_database_file(settings.path, create=False)\n')
replace(store, "    def _precheck(self, settings: DatabaseSettings) -> VolumeAssessment:\n", "    def _precheck(self, settings: DatabaseSettings, *, for_write: bool = True) -> VolumeAssessment:\n")
replace(store, "        return require_local_disk(path, self._mounts)\n", "        return require_local_disk(path, self._mounts, for_write=for_write)\n")

tests = PATHS[4]
replace(tests, '            device="0:84", root="/", mount_point="/", file_system="overlay", source="overlay"\n', '''            device="0:84",
            root="/",
            mount_point="/",
            file_system="overlay",
            source="overlay",
            mount_options=("rw", "relatime"),
            super_options=("rw", "lowerdir=/x:/y", "upperdir=/z"),
''')
replace(tests, '            source="/dev/sdd",\n', '            source="/dev/sdd",\n            mount_options=("rw", "relatime"),\n            super_options=("rw",),\n')
replace(tests, '            source="C:\\\\",\n', '            source="C:\\\\",\n            mount_options=("ro", "noatime"),\n            super_options=("rw", "aname=drvfs;path=C:\\\\"),\n')
draft[tests] += '''

# FN23 mount options are judged before the writer may create a database or its lock.
def _option_mounts(
    directory: Path, *, mount_options: str = "rw,relatime", super_options: str = "rw"
) -> FakeMounts:
    fields = mount_line(str(directory), "ext4").split(" ")
    fields[5], fields[-1] = mount_options, super_options
    return FakeMounts([MEASURED_ROOT, " ".join(fields)], {"/sys/dev/block/8:1": NVME_DEVICE_PATH})


def test_mount_and_super_options_are_retained_and_decoded() -> None:
    mounts = _option_mounts(
        Path("/data"), mount_options="rw,noatime", super_options=r"rw,data=ordered,context=a\\040b"
    )
    entry = parse_mount_table(mounts.table)[-1]
    assert entry.mount_options == ("rw", "noatime")
    assert entry.super_options == ("rw", "data=ordered", "context=a b")


@pytest.mark.parametrize("field", ["mount_options", "super_options"])
@pytest.mark.parametrize("bad", ["", "rw,,relatime", "relatime", "rw,ro"])
def test_malformed_option_fields_are_refused(field: str, bad: str) -> None:
    options = {field: bad}
    mounts = _option_mounts(Path("/data"), **options)
    with pytest.raises(StoreError) as refused:
        parse_mount_table(mounts.table)
    assert refused.value.refusal is StoreRefusal.VOLUME_NOT_LOCAL_DISK


def test_mountinfo_without_super_options_is_refused() -> None:
    with pytest.raises(StoreError) as refused:
        parse_mount_table(b"30 1 8:1 / /data rw - ext4 /dev/sda1")
    assert refused.value.refusal is StoreRefusal.VOLUME_NOT_LOCAL_DISK


@pytest.mark.parametrize("field", ["mount_options", "super_options"])
@pytest.mark.parametrize("option", ["ro", "nobarrier", "barrier=0", "data=writeback"])
def test_unsafe_mount_options_refuse_before_database_or_lock_creation(
    clock: ManualClock, data_dir: Path, field: str, option: str
) -> None:
    value = option if option == "ro" else f"rw,{option}"
    options = {field: value}
    with Store(clock, mounts=_option_mounts(data_dir, **options)) as store:
        with pytest.raises(StoreError) as refused:
            store.open_writer(core_database_settings(data_dir))
        expected = (
            StoreRefusal.STORE_READONLY if option == "ro" else StoreRefusal.VOLUME_NOT_LOCAL_DISK
        )
        assert refused.value.refusal is expected
        assert store.volume_assessments == ()
    assert list(data_dir.iterdir()) == []


@pytest.mark.parametrize("options", ["rw", "rw,barrier=1", "rw,data=ordered", "rw,data=journal"])
def test_safe_durability_options_keep_the_local_disk_grade(tmp_path: Path, options: str) -> None:
    mounts = _option_mounts(tmp_path, super_options=options)
    assert require_local_disk(tmp_path / "core.db", mounts).grade is VolumeGrade.PASS


@pytest.mark.parametrize("option", ["ro", "rw,nobarrier", "rw,barrier=0", "rw,data=writeback"])
def test_read_only_inspection_does_not_require_a_writable_durable_mount(
    clock: ManualClock, wal_database: DatabaseSettings, option: str
) -> None:
    mounts = _option_mounts(wal_database.path.parent, super_options=option)
    with Store(clock, mounts=mounts) as store:
        reader = store.open_reader(wal_database)
        assert reader.query("PRAGMA quick_check") == [("ok",)]
        with pytest.raises(StoreError) as refused:
            reader.query("CREATE TABLE forbidden (id INTEGER)")
        assert refused.value.refusal is StoreRefusal.READ_ONLY_VIOLATION
'''

DEST.mkdir(parents=True, exist_ok=True)
patch_parts = []
files = []
ruff_checks = []
ruff = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe"
for path in PATHS:
    formatted = subprocess.run(
        [ruff, "format", "--no-cache", "--config", str(SOURCE / "pyproject.toml"),
         "--stdin-filename", path, "-"],
        cwd=SOURCE, input=draft[path].encode("utf-8"), capture_output=True, check=True,
    )
    draft[path] = formatted.stdout.decode("utf-8")
    lint = subprocess.run(
        [ruff, "check", "--no-cache", "--config", str(SOURCE / "pyproject.toml"),
         "--stdin-filename", path, "-"],
        cwd=SOURCE, input=draft[path].encode("utf-8"), capture_output=True,
    )
    ruff_checks.append({"path": path, "exit": lint.returncode,
                        "stdout": lint.stdout.decode("utf-8", errors="replace"),
                        "stderr": lint.stderr.decode("utf-8", errors="replace")})
    raw = draft[path].encode("utf-8")
    ast.parse(draft[path], filename=path)
    compile(draft[path], path, "exec")
    local = DEST / "draft" / path
    local.parent.mkdir(parents=True, exist_ok=True)
    local.write_bytes(raw)
    patch_parts.extend(difflib.unified_diff(
        original[path].splitlines(keepends=True), draft[path].splitlines(keepends=True),
        fromfile=f"a/{path}", tofile=f"b/{path}",
    ))
    files.append({"path": path, "base_sha256": hashlib.sha256(original[path].encode()).hexdigest(),
                  "proposed_sha256": hashlib.sha256(raw).hexdigest()})
patch = "".join(patch_parts).encode("utf-8")
patch_path = DEST / "volume-options.patch"
patch_path.write_bytes(patch)
check = subprocess.run(["git", "-C", str(SOURCE), "apply", "--check", str(patch_path)], capture_output=True)
result = {
    "kind": "OWNER_INTEGRATION_OFFER", "state": "UNAPPLIED_UNTESTED", "source": str(SOURCE),
    "base_head": BASE, "current_head_at_check": git("rev-parse", "HEAD").decode().strip(),
    "patch": str(patch_path), "patch_sha256": hashlib.sha256(patch).hexdigest(),
    "files": files, "apply_check_exit": check.returncode,
    "apply_check_stdout": check.stdout.decode("utf-8", errors="replace"),
    "apply_check_stderr": check.stderr.decode("utf-8", errors="replace"),
    "static_parse_compile": "PASS_ALL_5_DRAFT_FILES", "product_tests": "UNRUN",
    "ruff_stdin_original_path_checks": ruff_checks,
    "static_tool_note": "Original cache-path lint attempt could not create shared ruff cache. Retained failure; --no-cache stdin with original logical filenames uses the actual per-file test policy without editing source or caches. Scratch physical paths triggered namespace/test-policy false reports and were not treated as source lint results.",
    "requires_owner_adoption_or_release": list(PATHS),
    "scope_note": "Store.py three hunks distinguish mode=ro inspection from writer durability checks; no new opener or bypass. Original local-disk type/device/USB/path policy remains for both openers.",
    "remaining": ["Owner adopts or releases exact five paths/hunks", "full pre-gate and derived affected x86 B/A", "required native mount/runtime evidence", "service mapping STORE_READONLY to HALTED and existing safety journal", "final source review/phase acceptance"],
}
(DEST / "volume-options.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({key: result[key] for key in ("state", "patch_sha256", "apply_check_exit", "static_parse_compile")}, indent=2))
for lint in ruff_checks:
    if lint["exit"]:
        print(json.dumps(lint, indent=2))
if check.returncode:
    print(result["apply_check_stderr"])
    raise SystemExit(check.returncode)
