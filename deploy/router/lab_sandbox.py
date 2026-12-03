# Existing deploy leaves use the original namespace layout without an initializer.
# ruff: noqa: INP001
"""Native syscall restriction for the closed pipe-only LAB workloads.

Call in that child after its owner establishes no_new_privs and before exec.
This leaf creates no process, changes no identity/limits and makes no readiness
claim. BACKTEST_JOB and synchronous MODEL_INFERENCE use identical restrictions.
It denies socket operations, including AF_UNIX; Core's event loop stays outside.
File permissions, clear groups, closed inherited FDs and read-only source remain
the original owner's obligations. Ordinary read/write on an inherited socket
would still work; this is not a filesystem, database or mount boundary.
"""

from __future__ import annotations

import ctypes
import errno
import os
import sys
from dataclasses import dataclass
from typing import Final, Literal

# Filter semantics and inheritance:
# https://docs.kernel.org/userspace-api/seccomp_filter.html
# Native syscall numbers (Linux UAPI, v6.12; AArch64 uses asm-generic numbering):
# https://github.com/torvalds/linux/blob/v6.12/arch/x86/entry/syscalls/syscall_64.tbl
# https://github.com/torvalds/linux/blob/v6.12/arch/x86/include/uapi/asm/unistd.h
# https://github.com/torvalds/linux/blob/v6.12/include/uapi/asm-generic/unistd.h
# https://github.com/torvalds/linux/blob/v6.12/scripts/syscall.tbl
# Arches = ELF machine | __AUDIT_ARCH_64BIT | __AUDIT_ARCH_LE; structures/constants:
# https://github.com/torvalds/linux/blob/v6.12/include/uapi/linux/audit.h
# https://github.com/torvalds/linux/blob/v6.12/include/uapi/linux/elf-em.h
# https://github.com/torvalds/linux/blob/v6.12/include/uapi/linux/seccomp.h
# https://github.com/torvalds/linux/blob/v6.12/include/uapi/linux/prctl.h
# https://github.com/torvalds/linux/blob/v6.12/include/uapi/linux/filter.h
# https://github.com/torvalds/linux/blob/v6.12/include/uapi/linux/bpf_common.h
# TSYNC's positive failing-TID result:
# https://github.com/torvalds/linux/blob/v6.12/kernel/seccomp.c
_PR_GET_NO_NEW_PRIVS: Final = 39
_SET_MODE_FILTER: Final = 1
_FILTER_FLAG_TSYNC: Final = 1
_KILL_PROCESS: Final = 0x80000000
_ERRNO: Final = 0x00050000
_ALLOW: Final = 0x7FFF0000
_LD_W_ABS: Final = 0x20
_JMP_JEQ_K: Final = 0x15
_JMP_JGE_K: Final = 0x35
_RET_K: Final = 0x06
_ARCH_OFFSET: Final = 4
_NR_OFFSET: Final = 0
_UNSUPPORTED_NR: Final = 512
_LP64_BYTES: Final = 8
_SOCK_FILTER_BYTES: Final = 8
_SOCK_FPROG_BYTES: Final = 16
_FILTER_POINTER_OFFSET: Final = 8
_WORKLOADS: Final = ("BACKTEST_JOB", "MODEL_INFERENCE")


class LabSandboxError(RuntimeError):
    """The required child restriction was not installed; the caller must not exec."""


@dataclass(frozen=True, slots=True)
class LabSandboxPolicy:
    workload: Literal["BACKTEST_JOB", "MODEL_INFERENCE"]

    def __post_init__(self) -> None:
        if self.workload not in _WORKLOADS:
            raise ValueError("LAB sandbox requires a closed pipe-only workload")


@dataclass(frozen=True, slots=True)
class _NativeAbi:
    audit_arch: int
    seccomp: int
    denied: tuple[int, ...]


_X86_64: Final = _NativeAbi(
    audit_arch=0xC000003E,
    seccomp=317,
    denied=(
        41,  # socket
        42,  # connect
        43,  # accept
        44,  # sendto
        45,  # recvfrom
        46,  # sendmsg
        47,  # recvmsg
        48,  # shutdown
        49,  # bind
        50,  # listen
        51,  # getsockname
        52,  # getpeername
        53,  # socketpair
        54,  # setsockopt
        55,  # getsockopt
        101,  # ptrace
        288,  # accept4
        299,  # recvmmsg
        307,  # sendmmsg
        310,  # process_vm_readv
        311,  # process_vm_writev
        425,  # io_uring_setup
        426,  # io_uring_enter
        427,  # io_uring_register
        438,  # pidfd_getfd
    ),
)
_AARCH64: Final = _NativeAbi(
    audit_arch=0xC00000B7,
    seccomp=277,
    denied=(
        117,  # ptrace
        198,  # socket
        199,  # socketpair
        200,  # bind
        201,  # listen
        202,  # accept
        203,  # connect
        204,  # getsockname
        205,  # getpeername
        206,  # sendto
        207,  # recvfrom
        208,  # setsockopt
        209,  # getsockopt
        210,  # shutdown
        211,  # sendmsg
        212,  # recvmsg
        242,  # accept4
        243,  # recvmmsg
        269,  # sendmmsg
        270,  # process_vm_readv
        271,  # process_vm_writev
        425,  # io_uring_setup
        426,  # io_uring_enter
        427,  # io_uring_register
        438,  # pidfd_getfd
    ),
)


class _SockFilter(ctypes.Structure):
    _fields_ = (
        ("code", ctypes.c_ushort),
        ("jt", ctypes.c_ubyte),
        ("jf", ctypes.c_ubyte),
        ("k", ctypes.c_uint32),
    )


class _SockFprog(ctypes.Structure):
    _fields_ = (("len", ctypes.c_ushort), ("filter", ctypes.POINTER(_SockFilter)))


def _native_abi() -> _NativeAbi:
    if (
        sys.platform != "linux"
        or sys.byteorder != "little"
        or ctypes.sizeof(ctypes.c_void_p) != _LP64_BYTES
        or ctypes.sizeof(ctypes.c_long) != _LP64_BYTES
        or ctypes.sizeof(_SockFilter) != _SOCK_FILTER_BYTES
        or ctypes.sizeof(_SockFprog) != _SOCK_FPROG_BYTES
        or _SockFprog.filter.offset != _FILTER_POINTER_OFFSET
    ):
        raise LabSandboxError("LAB_SANDBOX_UNSUPPORTED_NATIVE_ABI")
    machine = os.uname().machine
    if machine == "x86_64":
        return _X86_64
    if machine == "aarch64":
        return _AARCH64
    raise LabSandboxError("LAB_SANDBOX_UNSUPPORTED_NATIVE_ABI")


def _program(abi: _NativeAbi) -> tuple[ctypes.Array[_SockFilter], _SockFprog]:
    instructions = [
        _SockFilter(_LD_W_ABS, 0, 0, _ARCH_OFFSET),
        _SockFilter(_JMP_JEQ_K, 1, 0, abi.audit_arch),
        _SockFilter(_RET_K, 0, 0, _KILL_PROCESS),
        _SockFilter(_LD_W_ABS, 0, 0, _NR_OFFSET),
        # Reject x32's high bit, the legacy x86 range 512..547 even without that
        # bit, and unsupported future numbers. Foreign compat arch dies above.
        _SockFilter(_JMP_JGE_K, 0, 1, _UNSUPPORTED_NR),
        _SockFilter(_RET_K, 0, 0, _KILL_PROCESS),
    ]
    for number in abi.denied:
        instructions.extend(
            (
                _SockFilter(_JMP_JEQ_K, 0, 1, number),
                _SockFilter(_RET_K, 0, 0, _ERRNO | errno.EPERM),
            )
        )
    instructions.append(_SockFilter(_RET_K, 0, 0, _ALLOW))
    filters = (_SockFilter * len(instructions))(*instructions)
    return filters, _SockFprog(len(filters), filters)


def apply_lab_sandbox(policy: LabSandboxPolicy) -> None:
    """Install the fixed child filter, or raise visibly before the original exec.

    TSYNC requires every current thread to share the filter; any nonzero result
    is failure, including a positive unsynchronized thread ID. The filter and
    no_new_privs are inherited across the original exec and cannot be relaxed.
    ptrace/process_vm and pidfd_getfd are denied to prevent importing sockets or
    manipulating another process. This does not restrict paths opened via /proc.
    """
    if policy.workload not in _WORKLOADS:
        raise ValueError("LAB sandbox requires a closed pipe-only workload")
    abi = _native_abi()
    filters, program = _program(abi)
    try:
        libc = ctypes.CDLL(None, use_errno=True)
        prctl, syscall = libc.prctl, libc.syscall
    except (OSError, AttributeError) as error:
        raise LabSandboxError("LAB_SANDBOX_KERNEL_INTERFACE_UNAVAILABLE") from error
    prctl.restype, syscall.restype = ctypes.c_int, ctypes.c_long
    ctypes.set_errno(0)
    observed = prctl(
        ctypes.c_int(_PR_GET_NO_NEW_PRIVS),
        ctypes.c_ulong(0),
        ctypes.c_ulong(0),
        ctypes.c_ulong(0),
        ctypes.c_ulong(0),
    )
    if observed != 1:
        raise LabSandboxError(
            f"LAB_SANDBOX_NNP_REQUIRED result={observed} errno={ctypes.get_errno()}"
        )
    ctypes.set_errno(0)
    result = syscall(
        ctypes.c_long(abi.seccomp),
        ctypes.c_uint(_SET_MODE_FILTER),
        ctypes.c_uint(_FILTER_FLAG_TSYNC),
        ctypes.byref(program),
    )
    if result != 0:
        raise LabSandboxError(
            f"LAB_SANDBOX_INSTALL_FAILED result={result} errno={ctypes.get_errno()}"
        )
    # Keep the backing array alive through the kernel's copy above.
    del filters
