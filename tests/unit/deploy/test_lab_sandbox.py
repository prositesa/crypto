# Existing deploy tests use the original namespace layout without an initializer.
# ruff: noqa: INP001
"""Actual Linux child restrictions; no privileged launch/UID/mount isolation claim.

Deliberately retained test pipe readers and a UDP socket are controls, not the
production FD set. The original supervisor must close every non-job descriptor.
"""

from __future__ import annotations

import os
import signal
import sys
from pathlib import Path

import pytest
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import run_owned

ROOT = Path(__file__).resolve().parents[3]
PAYLOAD = b"original recorded public input\n"
WAIT_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000

# This second interpreter has only the inherited filter, not an imported leaf or
# monkeypatched syscall API. Its fixed input/output coordinates are the job ABI.
AFTER_EXEC = r"""
import ctypes,errno,fcntl,json,math,os,socket,stat,sys
out_reader,err_reader,udp_fd,udp_port=map(int,sys.argv[1:])
expected=b'original recorded public input\n'
for descriptor in (8,9):
    assert stat.S_ISREG(os.fstat(descriptor).st_mode)
    assert fcntl.fcntl(descriptor,fcntl.F_GETFL)&os.O_ACCMODE == os.O_RDONLY
    assert os.fstat(descriptor).st_size == len(expected)
assert os.pread(8,4096,0) == expected
assert os.read(9,4096) == expected
for writer,reader,data in ((10,out_reader,b'output'),(11,err_reader,b'diagnostic')):
    assert os.write(writer,data) == len(data)
    assert os.read(reader,64) == data
    os.close(writer)
    assert os.read(reader,1) == b''
    os.close(reader)
assert math.sqrt(81) == 9
denied=[]
for family in (socket.AF_INET,socket.AF_INET6):
    for kind in (socket.SOCK_STREAM,socket.SOCK_DGRAM):
        try:
            created=socket.socket(family,kind)
        except OSError as error:
            assert error.errno == errno.EPERM
            denied.append([family,kind])
        else:
            created.close()
            raise AssertionError('new network socket was permitted')
try:
    pair=socket.socketpair()
except OSError as error:
    assert error.errno == errno.EPERM
else:
    for item in pair:
        item.close()
    raise AssertionError('new AF_UNIX socketpair was permitted')
libc=ctypes.CDLL(None,use_errno=True)
libc.syscall.restype=ctypes.c_long
native=os.uname().machine
numbers=(42,46,47,101,310,311) if native=='x86_64' else (203,211,212,117,270,271)
for number in (*numbers,425,426,427,438):
    ctypes.set_errno(0)
    result=libc.syscall(ctypes.c_long(number),ctypes.c_long(-1),ctypes.c_long(0),
                        ctypes.c_long(0),ctypes.c_long(0),ctypes.c_long(0),ctypes.c_long(0))
    assert result == -1 and ctypes.get_errno() == errno.EPERM,(number,result,ctypes.get_errno())
# A real pre-filter UDP socket bound to itself; without this filter the packet
# would go only to this owned fixture. A bad-FD rejection cannot pass this check.
import struct
address=ctypes.create_string_buffer(
    struct.pack('=HH4s8s',socket.AF_INET,socket.htons(udp_port),socket.inet_aton('127.0.0.1'),b'\0'*8))
libc.sendto.restype=ctypes.c_ssize_t
ctypes.set_errno(0)
sent=libc.sendto(ctypes.c_int(udp_fd),ctypes.c_char_p(b'x'),ctypes.c_size_t(1),
                 ctypes.c_int(0),ctypes.byref(address),ctypes.c_uint(16))
assert sent == -1 and ctypes.get_errno() == errno.EPERM
os.close(udp_fd)
os.close(8)
os.close(9)
os.write(1,(json.dumps({'new_sockets_denied':len(denied),'udp_denied':True,
                       'uring_denied':True,'inherited_io':True,'exec_inherited':True})+'\n').encode('ascii'))
"""

CHILD = r"""
import ctypes,errno,fcntl,mmap,os,resource,socket,sys
root,mode,source,after_exec,workload=sys.argv[1:]
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
sys.path.insert(0,root)
from deploy.router import lab_sandbox as sandbox
policy=sandbox.LabSandboxPolicy(workload=workload)
libc=ctypes.CDLL(None,use_errno=True)
libc.prctl.restype=ctypes.c_int
libc.syscall.restype=ctypes.c_long
assert libc.prctl(ctypes.c_int(38),ctypes.c_ulong(1),ctypes.c_ulong(0),
                  ctypes.c_ulong(0),ctypes.c_ulong(0)) == 0
native=os.uname().machine
if mode=='install-failure':
    # An actual prior kernel filter refuses the production install syscall.
    # It allows PR_GET_NO_NEW_PRIVS, so failure must be visible at installation.
    seccomp_number=317 if native=='x86_64' else 277
    code=(sandbox._SockFilter*4)(
        sandbox._SockFilter(0x20,0,0,0),
        sandbox._SockFilter(0x15,0,1,seccomp_number),
        sandbox._SockFilter(0x06,0,0,0x00050000|errno.EACCES),
        sandbox._SockFilter(0x06,0,0,0x7fff0000))
    program=sandbox._SockFprog(len(code),code)
    assert libc.prctl(ctypes.c_int(22),ctypes.c_ulong(2),ctypes.byref(program),
                      ctypes.c_ulong(0),ctypes.c_ulong(0)) == 0
    try:
        sandbox.apply_lab_sandbox(policy)
    except sandbox.LabSandboxError as error:
        os.write(2,(str(error)+'\n').encode('ascii'))
        raise SystemExit(78)
    raise AssertionError('EXEC_REACHED_WITHOUT_REQUIRED_FILTER')
if mode in ('legacy-range','x32','compat'):
    if mode=='compat':
        # Native x86-64 code invokes i386 getpid through int80: no pointer args.
        memory=mmap.mmap(-1,4096,prot=mmap.PROT_READ|mmap.PROT_WRITE|mmap.PROT_EXEC)
        memory.write(b'\xf3\x0f\x1e\xfa\xb8\x14\x00\x00\x00\xcd\x80\xc3')
        entry=ctypes.CFUNCTYPE(ctypes.c_long)(ctypes.addressof(ctypes.c_char.from_buffer(memory)))
    sandbox.apply_lab_sandbox(policy)
    if mode=='compat':
        entry()
    else:
        number=512 if mode=='legacy-range' else 0x40000000+39
        libc.syscall(ctypes.c_long(number),ctypes.c_long(0),ctypes.c_long(0),ctypes.c_long(0))
    raise AssertionError('UNSUPPORTED_ABI_REACHED')
assert mode=='exercise'
udp=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
udp.bind(('127.0.0.1',0))
udp_port=udp.getsockname()[1]
udp_fd=udp.detach()
# Relocate all fixture FDs before occupying8/9/10/11, so accidental low-FD
# overlap cannot close another fixture. Only these deliberate controls survive exec.
job=os.open(source,os.O_RDONLY|os.O_CLOEXEC)
recipe=os.open(source,os.O_RDONLY|os.O_CLOEXEC)
out_reader,out_writer=os.pipe2(os.O_CLOEXEC)
err_reader,err_writer=os.pipe2(os.O_CLOEXEC)
originals=(job,recipe,out_writer,err_writer,out_reader,err_reader,udp_fd)
safe=[]
try:
    for descriptor in originals:
        safe.append(fcntl.fcntl(descriptor,fcntl.F_DUPFD_CLOEXEC,32))
    for target,descriptor in zip((8,9,10,11),safe[:4],strict=True):
        os.dup2(descriptor,target,inheritable=True)
    for descriptor in safe[4:]:
        os.set_inheritable(descriptor,True)
    for descriptor in originals:
        if descriptor not in (8,9,10,11):
            os.close(descriptor)
    for descriptor in safe[:4]:
        os.close(descriptor)
    sandbox.apply_lab_sandbox(policy)
    os.execv(sys.executable,[sys.executable,'-I','-c',after_exec,
                            *map(str,safe[4:]),str(udp_port)])
finally:
    # exec success replaces the process. Every error exits this owned child;
    # never retry numeric fixture closes after the low-slot remapping.
    pass
"""


def command(tmp_path: Path, mode: str, *, workload: str = "BACKTEST_JOB") -> list[str]:
    compile(CHILD, "<lab-sandbox-child>", "exec")
    compile(AFTER_EXEC, "<lab-sandbox-after-exec>", "exec")
    source = tmp_path / "original-batch"
    source.write_bytes(PAYLOAD)
    return [sys.executable, "-I", "-c", CHILD, str(ROOT), mode, str(source), AFTER_EXEC, workload]


@pytest.mark.parametrize("workload", ["BACKTEST_JOB", "MODEL_INFERENCE"])
def test_filter_survives_exec_and_denies_network_while_original_pipe_and_file_io_work(
    tmp_path: Path, workload: str
) -> None:
    result = run_owned(command(tmp_path, "exercise", workload=workload), timeout_s=WAIT_SECONDS)
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""
    assert '"new_sockets_denied": 4' in result.stdout
    assert '"udp_denied": true' in result.stdout
    assert '"uring_denied": true' in result.stdout
    assert '"inherited_io": true' in result.stdout
    assert '"exec_inherited": true' in result.stdout


@pytest.mark.parametrize("workload", ["BACKTEST_JOB", "MODEL_INFERENCE"])
def test_actual_kernel_installation_failure_stops_before_exec_and_remains_visible(
    tmp_path: Path, workload: str
) -> None:
    result = run_owned(
        command(tmp_path, "install-failure", workload=workload), timeout_s=WAIT_SECONDS
    )
    assert result.returncode == 78
    assert result.stdout == ""
    assert "LAB_SANDBOX_INSTALL_FAILED result=-1 errno=13" in result.stderr
    assert "EXEC_REACHED" not in result.stderr


@pytest.mark.parametrize("mode", ["legacy-range", "x32", "compat"])
@pytest.mark.parametrize("workload", ["BACKTEST_JOB", "MODEL_INFERENCE"])
def test_unsupported_syscall_range_and_compat_cannot_bypass_native_filter(
    tmp_path: Path, mode: str, workload: str
) -> None:
    if mode != "legacy-range" and os.uname().machine != "x86_64":
        pytest.skip("x32/int80 controls execute only on their actual native x86-64 host")
    result = run_owned(command(tmp_path, mode, workload=workload), timeout_s=WAIT_SECONDS)
    assert result.returncode == -signal.SIGSYS
    assert "UNSUPPORTED_ABI_REACHED" not in result.stderr


def test_unknown_workload_refuses_before_kernel_install_or_exec(tmp_path: Path) -> None:
    result = run_owned(command(tmp_path, "exercise", workload="UNDECLARED"), timeout_s=WAIT_SECONDS)
    assert result.returncode != 0
    assert result.stdout == ""
    assert "closed pipe-only workload" in result.stderr
