def test_internal_constructor_new_is_refused_before_any_foreign_hook_or_native_open(
    tmp_path: Path, kind: str, raises: bool
) -> None:
    # The child owns the native __new__ slot mutation; the parent stays pristine.
    script = """import errno, hashlib, inspect, json, os, pathlib, sys
import pytest
from trader_dash import assets

expected_path, expected_sha, kind, raw_raises = sys.argv[1:]
raises = {"False": False, "True": True}[raw_raises]
source = pathlib.Path(assets.__file__).resolve()
assert str(source) == expected_path
assert hashlib.sha256(source.read_bytes()).hexdigest() == expected_sha

def fd_state():
    result = {}
    for path in pathlib.Path("/proc/self/fd").iterdir():
        descriptor = int(path.name)
        try:
            info = os.fstat(descriptor)
        except OSError as error:
            if error.errno != errno.EBADF:
                raise
        else:
            result[descriptor] = (info.st_dev, info.st_ino, info.st_mode)
    return result

healthy = assets.PortalAssets().select("/")
owner = assets._Handle if kind == "handle" else assets.PortalAsset
original_new = inspect.getattr_static(owner, "__new__")
foreign, opened = [], []
original_open = os.open
previous = sys.getprofile()
before = fd_state()

def donor(cls, *_args, **_kwargs):
    foreign.append("FOREIGN_NEW")
    if raises:
        raise LookupError("synthetic constructor DATA")
    return object.__new__(cls)

def observe(_frame, event, argument):
    if event == "c_call" and argument is original_open:
        opened.append("OPEN")

with pytest.MonkeyPatch.context() as patch:
    patch.setattr(owner, "__new__", staticmethod(donor))
    sys.setprofile(observe)
    try:
        try:
            assets.PortalAssets()
        except assets.PortalAssetsHeldError as error:
            outcome = error
        else:
            outcome = None
    finally:
        sys.setprofile(previous)
after_failure = fd_state()
print(json.dumps({
    "format": "assets-constructor-mutation/v1", "kind": kind, "raises": raises,
    "source_path": str(source),
    "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
    "healthy": type(healthy) is assets.PortalAsset,
    "held": type(outcome) is assets.PortalAssetsHeldError,
    "foreign": foreign, "opened": opened, "same_fds": before == after_failure,
    "namespace_restored": inspect.getattr_static(owner, "__new__") is original_new,
    "profile_restored": sys.getprofile() is previous,
}, sort_keys=True))
"""
    assets.PortalAssets()
    before = _fd_state()
    source = Path(assets.__file__).resolve()
    source_sha = hashlib.sha256(source.read_bytes()).hexdigest()
    command = [sys.executable, "-I", "-c", script, str(source), source_sha, kind, str(raises)]
    done = _asset_command(command, cwd=tmp_path, logs=tmp_path / "constructor-mutation")
    observed = json.loads(done.stdout)
    after_failure = _fd_state()
    restored = assets.PortalAssets().select("/")
    after_restore = _fd_state()
    assert type(observed) is dict
    assert set(observed) == {
        "format",
        "kind",
        "raises",
        "source_path",
        "source_sha256",
        "healthy",
        "held",
        "foreign",
        "opened",
        "same_fds",
        "namespace_restored",
        "profile_restored",
    }
    assert observed["format"] == "assets-constructor-mutation/v1"
    assert observed["kind"] == kind
    assert observed["raises"] is raises
    assert observed["source_path"] == str(source)
    assert observed["source_sha256"] == source_sha
    assert observed["healthy"] is True
    assert observed["held"] is True
    assert observed["foreign"] == []
    assert observed["opened"] == []
    assert observed["same_fds"] is True
    assert observed["namespace_restored"] is True
    assert observed["profile_restored"] is True
    assert type(restored) is assets.PortalAsset
    assert before == after_failure == after_restore
