import errno, hashlib, inspect, json, os, pathlib, sys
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
