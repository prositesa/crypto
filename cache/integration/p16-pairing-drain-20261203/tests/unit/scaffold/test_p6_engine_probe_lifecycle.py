"""Real x86 child, pidfd, deadline and pipe controls; no Docker or namespace changes."""

from __future__ import annotations

import errno
import os
import signal
import subprocess
import sys
from contextlib import suppress
from pathlib import Path

import pytest
from scripts import linux_gate as gate
from scripts import linux_p6_capabilities as capabilities

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS

_ROOT = Path(__file__).resolve().parents[3]
_PROGRAM = r"""
import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from scripts import linux_p6_engine_probe as probe
from scripts import linux_si9_root_control as control
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
mode = sys.argv[2]
timer = control._timer(1 if mode == 'timeout' else (FUNCTIONAL_JOURNAL_WAIT_MS + 999) // 1000)
owner = control._RoleChildren()
daemon = None
daemon_code = ("import signal,sys; signal.signal(signal.SIGTERM, lambda *_: sys.exit(0)); "
               "print('API listen on test', flush=True); signal.pause()")
try:
    daemon = probe._Daemon(timer, Path(sys.executable), ('-c', daemon_code),
                           {'PATH': '/usr/bin:/bin'})
    daemon.ready()
    child_code = ('import signal; signal.pause()' if mode == 'timeout' else
                  ('raise SystemExit(5)' if mode == 'failure' else "print('ok')"))
    try:
        output = daemon.command(Path(sys.executable), ('-c', child_code), {'PATH': '/usr/bin:/bin'})
    except probe.ProbeError:
        assert mode in ('timeout', 'failure')
    else:
        assert mode == 'complete' and output == b'ok\n'
    if mode == 'complete':
        daemon.stop()
finally:
    cleanup = control._role_containment_timer()
    try:
        owner.retire(cleanup)
    finally:
        os.close(cleanup)
        if daemon is not None:
            daemon.close()
        os.close(timer)
try:
    os.waitpid(-1, os.WNOHANG)
except ChildProcessError:
    pass
else:
    raise AssertionError('owned child remains')
"""
compile(_PROGRAM, "<p6-engine-owner-control>", "exec")

_GROUP_PROGRAM = r"""
import os, sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, sys.argv[1])
from scripts import linux_p6_capabilities as probe
from scripts import linux_si9_root_control as control
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
mode, root = sys.argv[2], Path(sys.argv[3])
parent_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
group = root / 'owned-group'
group.mkdir()
info = group.stat()
identity = (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid)
mount = root / 'owned-mount'
mount.mkdir()
mount_stat = mount.stat()
timer = control._timer((FUNCTIONAL_JOURNAL_WAIT_MS + 999) // 1000)
def fixture(_path, _identity):
    if mode == 'debt':
        (group / 'still-owned').write_bytes(b'x')
    if mode == 'after_ready':
        child = os.fork()
        if child == 0:
            import signal
            signal.pause()
            os._exit(1)
        (root / 'owned-grandchild.pid').write_text(str(child), encoding='ascii')
        return {'cleanup': 'COMPLETE', 'failure': {'message': 'after readiness'},
                'namespace_cleanup': 'PENDING_OWNED_DESCENDANT_RETIREMENT'}
    return {'cleanup': 'COMPLETE'}
probe._child = fixture
try:
    result = probe._run_owned(control, timer, SimpleNamespace(retiring=False), mount,
        (mount_stat.st_dev, mount_stat.st_ino), engine_group=(parent_fd, group.name, identity))
    if mode in ('removed', 'after_ready'):
        assert result['cgroup_cleanup'] == {'status': 'REMOVED'}
        assert not group.exists()
        if mode == 'after_ready':
            assert result['failure']['message'] == 'after readiness'
            assert result['namespace_cleanup'] == 'RETIRED_AFTER_OWNED_DESCENDANTS'
            child = int((root / 'owned-grandchild.pid').read_text(encoding='ascii'))
            try:
                fd = os.pidfd_open(child)
            except ProcessLookupError:
                pass
            else:
                os.close(fd)
                raise AssertionError('owned grandchild still exists')
    else:
        assert result['cleanup'] == 'DEBT'
        assert result['cgroup_cleanup']['status'] == 'REFUSED'
        assert (group / 'still-owned').read_bytes() == b'x'
finally:
    os.close(timer)
    os.close(parent_fd)
"""
compile(_GROUP_PROGRAM, "<p6-engine-cgroup-control>", "exec")

_PUBLISH_PROGRAM = r"""
import os, sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, sys.argv[1])
from scripts import linux_p6_capabilities as probe
from scripts import linux_si9_root_control as control
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
root = Path(sys.argv[2])
group = root / 'owned-group'
group.mkdir()
info = group.stat()
identity = (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid)
mount = root / 'owned-mount'
mount.mkdir()
mount_stat = mount.stat()
parent_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
timer = control._timer((FUNCTIONAL_JOURNAL_WAIT_MS + 999) // 1000)
# Replace only the child source seam; owner, pipe, pidfd and retirement remain real.
fixture = b"def child(*args): return {'cleanup':'COMPLETE', 'outcome':'completed'}\n"
compile(fixture, '<public-control-fixture>', 'exec')
control._role_source_data = lambda _path: fixture
try:
    try:
        probe._run_owned(control, timer, SimpleNamespace(retiring=False), mount,
            (mount_stat.st_dev, mount_stat.st_ino), engine_fds=(parent_fd, parent_fd, parent_fd),
            engine_group=(parent_fd, group.name, identity))
    except BaseExceptionGroup as errors:
        assert any('engine observation scope refused' in str(error) for error in errors.exceptions)
    else:
        raise AssertionError('non-root observation scope was accepted')
    assert not group.exists(), 'owner retirement did not run after publication refusal'
    assert not (root / 'p6-engine-observation.partial.json').exists()
    try:
        os.waitpid(-1, os.WNOHANG)
    except ChildProcessError:
        pass
    else:
        raise AssertionError('owned child remains')
finally:
    os.close(timer)
    os.close(parent_fd)
"""
compile(_PUBLISH_PROGRAM, "<p6-engine-publication-control>", "exec")


@pytest.mark.parametrize("mode", ["complete", "failure", "timeout"])
def test_real_owned_daemon_and_client_retire(mode: str) -> None:
    process = subprocess.Popen(
        [sys.executable, "-I", "-c", _PROGRAM, str(_ROOT), mode],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        stdout, stderr = process.communicate(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
    except subprocess.TimeoutExpired:
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        raise
    assert process.returncode == 0, (stdout, stderr)


def test_unwritable_parent_refuses_cgroup_before_any_child(tmp_path: Path) -> None:
    assert os.geteuid() != 0  # The normal Linux control user cannot bypass mode bits.
    parent = tmp_path / "delegated"
    parent.mkdir(mode=0o500)
    fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        result = capabilities._mkdir_engine_cgroup(fd, "p6-engine-" + "a" * 32)
        assert result == {"status": "REFUSED", "errno": errno.EACCES}
        assert list(parent.iterdir()) == []
    finally:
        os.close(fd)
        parent.chmod(0o700)


def test_failure_after_mkdir_keeps_group_and_fence_refuses(tmp_path: Path) -> None:
    assert os.geteuid() != 0
    parent = tmp_path / "delegated"
    parent.mkdir()
    parent_fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    name = "p6-engine-" + "b" * 32
    try:
        info = os.fstat(parent_fd)
        identity = (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid)
        assert capabilities._mkdir_engine_cgroup(parent_fd, name) is None
        group = parent / name
        group.chmod(0o000)
        with pytest.raises(PermissionError):
            os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC, dir_fd=parent_fd)
        with pytest.raises(gate.InfraError, match="retirement unproved"):
            gate._p6_owned_cgroup_absent(parent_fd, name, identity)
        assert group.is_dir()
    finally:
        os.close(parent_fd)
        if (parent / name).exists():
            (parent / name).chmod(0o700)


@pytest.mark.parametrize("mode", ["removed", "debt", "after_ready"])
def test_real_owned_child_retires_before_group_or_preserves_debt(tmp_path: Path, mode: str) -> None:
    process = subprocess.Popen(
        [sys.executable, "-I", "-c", _GROUP_PROGRAM, str(_ROOT), mode, str(tmp_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        stdout, stderr = process.communicate(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
    except subprocess.TimeoutExpired:
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        raise
    assert process.returncode == 0, (stdout, stderr)


def test_publication_refusal_still_retires_actual_owned_child(tmp_path: Path) -> None:
    assert os.geteuid() != 0
    process = subprocess.Popen(
        [sys.executable, "-I", "-c", _PUBLISH_PROGRAM, str(_ROOT), str(tmp_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        stdout, stderr = process.communicate(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
    except subprocess.TimeoutExpired:
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        raise
    assert process.returncode == 0, (stdout, stderr)
