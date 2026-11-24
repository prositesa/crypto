"""Apply exact bounded Root composition edits to this CACHE proposal only."""

from pathlib import Path

OUT = Path(__file__).parent
SRC = OUT / "source"


def edit(relative: str, old: str, new: str, count: int = 1) -> None:
    path = SRC / relative
    value = path.read_text(encoding="utf-8")
    assert value.count(old) == count, (relative, old[:75], value.count(old))
    path.write_text(value.replace(old, new), encoding="utf-8", newline="\n")


kernel = "deploy/router/supervisor.py"
edit(kernel, '    keys: KeyPayload, metadata: tuple[int, ...] | None = None\n) -> int:\n', '    keys: KeyPayload, metadata: tuple[int, ...] | None = None, *, activation: SboxActivation | None = None\n) -> int:\n')
marker = 'def run_sbox_bootstrap(  # noqa: C901, PLR0912, PLR0915'
path = SRC / kernel
value = path.read_text()
position = value.index(marker)
protocol = '''class SboxActivation(Protocol):
    @property
    def command(self) -> tuple[str, ...]: ...
    @property
    def fds(self) -> tuple[int, ...]: ...
    def tick(self, now: int, pid: int, start: int) -> None: ...
    def close(self, deadline: int) -> None: ...


'''
value = value[:position] + protocol + value[position:]
path.write_text(value, encoding="utf-8", newline="\n")
edit(kernel, '        ("/opt/sbox-bootstrap/venv/bin/python", "-I", "-B", "-m", "trader_safebox.bootstrap"),\n', '        (("/opt/sbox-bootstrap/venv/bin/python", "-I", "-B", "-m", "trader_safebox.bootstrap")\n         if activation is None else activation.command),\n')
edit(kernel, '            ready, _, _ = select.select([child.log_fd], [], [], 0.1)\n', '''            if activation is not None and group.bound:
                if group.start is None:
                    raise SupervisorError("sbox activation birth unavailable")
                activation.tick(last_clock, group.pid, group.start)
            ready, _, _ = select.select(
                [child.log_fd, *(() if activation is None else activation.fds)], [], [], 0.1
            )
''')
# Only the owned sbox log descriptor is drained here; web/helper FDs stay their owner's.
edit(kernel, '            if ready:\n                # Fixed bounded drain only; never print child bytes, payload or secrets.\n', '            if child.log_fd in ready:\n                # Fixed bounded drain only; never print child bytes, payload or secrets.\n')
edit(kernel, '                _sbox_group_reap(group, child, until, last_clock)\n', '                _sbox_group_reap(group, child, until, last_clock)\n            if activation is not None:\n                activation.close(_sbox_now(last_clock) + APPLICATION_GRACE * NS)\n')

image = "deploy/router/supervisor_image.py"
edit(image, '        return k.run_sbox_bootstrap(keys, metadata)\n', '''        release_owner = _image_module(LIB / "sbox_release.py", "_trader_sbox_release")
        activation = release_owner.prepare(k)
        return k.run_sbox_bootstrap(keys, metadata, activation=activation)
''')
edit(image, '    if kind == "safebox":\n        if arguments and arguments[0] == "pair":\n', '''    if kind == "safebox":
        if tuple(arguments) == ("approval-key-init",):
            kernel = load_kernel()
            live = _sbox_live_role(kernel)
            role = live()
            owner = _image_module(LIB / "sbox_release.py", "_trader_sbox_release")
            result = owner.approval_key_init(kernel, role)
            sys.stdout.write(json.dumps(result, sort_keys=True, separators=(",", ":")) + "\\n")
            return 0
        if arguments and arguments[0] == "pair":
''')

# The existing runtime builder is mechanics reused after first-IMAGE eligibility;
# no _Verified/signature/BrainRelease record is fabricated for SafeBox first boot.
builder = "deploy/router/brain_release.py"
text = (SRC / builder).read_text()
typing_line = next(line for line in text.splitlines() if line.startswith("from typing import "))
if "Protocol" not in typing_line:
    edit(builder, typing_line, typing_line + ", Protocol")
edit(builder, 'def _runtime_check(release: Path, verified: _Verified) -> None:\n', '''class RuntimeContents(Protocol):
    @property
    def contents(self) -> tuple[tuple[str, bytes], ...]: ...


def _runtime_check(release: Path, verified: RuntimeContents) -> None:
''')
edit(builder, 'def _build_runtime(stage: Path, verified: _Verified) -> None:\n', 'def _build_runtime(stage: Path, verified: RuntimeContents) -> None:\n')

# Root-only init records remain0400. Only this specific releases parent admits
# active service traversal0711; every other private directory retains0700.
state = "deploy/router/safebox_state.py"
edit(state, '    releases = _child_directory(mounted, "releases", ROOT_UID)\n', '    releases = _release_directory(mounted)\n')
text = (SRC / state).read_text()
insert = text.index('\ndef _regular(parent: int, name: str, uid: int, mode: int, *, single: bool) -> int:')
function = '''
def _release_directory(parent: int) -> int:
    try:
        os.stat("releases", dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        _publish_directory(parent, "releases", ROOT_UID)
    descriptor = os.open("releases", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent)
    info = os.fstat(descriptor)
    if (not stat.S_ISDIR(info.st_mode) or (info.st_uid, info.st_gid) != (ROOT_UID, ROOT_UID)
        or stat.S_IMODE(info.st_mode) not in {MODE_DIRECTORY, 0o711}
        or snapshot(info) != snapshot(os.stat("releases", dir_fd=parent, follow_symlinks=False))):
        os.close(descriptor)
        raise InitControlError("init release directory refused")
    return descriptor

'''
text = text[:insert] + function + text[insert:]
text = text.replace('_existing_directory(mounted, "releases", ROOT_UID, MODE_DIRECTORY)', '_release_directory(mounted)')
(SRC / state).write_text(text, encoding="utf-8", newline="\n")
print("Prepared original Root loop/image/builder/metadata composition; CACHE only")
