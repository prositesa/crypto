"""SI6A4.7/Brain AMD6: a deny-only bridge from the actual owned pipe watcher.

Owner document: .cache/si-design/PLAN.md 4.7 and .cache/brain-design/PLAN.md B13.
A trusted factory must own the IMAGE session and supply its real cleanup task.
There is no default factory, CLI spawn, reaper, timeout or successful answer path.
A native Task is a completion seam, not an attestation that IMAGE/release pins hold.
No caller request can provide a session, observation flag or negative result.
"""

import asyncio
import os
import socket
from contextlib import suppress
from dataclasses import fields
from typing import Protocol

from trader_safebox.attestd.protocol import BoundCall, encode_call, encode_fault, fault_for_call
from trader_safebox.attestd.spawn_profile import LaunchProfile
from trader_safebox.attestd.tool_watch import (
    Framing,
    PipeObservation,
    StopReason,
    WatchLimits,
    watch_owned_pipe,
)


class ExecutionHeldError(RuntimeError):
    """No proven negative result is available; never echoes output or a port exception."""


def _profile_stamp(profile: LaunchProfile) -> tuple[object, ...]:
    return tuple(getattr(profile, field.name) for field in fields(LaunchProfile))


async def _join_owner(completion: asyncio.Task[None]) -> None:
    """Finish the held owner's cleanup despite caller cancellation, then propagate it.

    The factory contract requires this task to finish only after its actual session
    resources are released. No True flag, pre-made fault, host timer or reaper replaces it.
    """
    cancelled: list[asyncio.CancelledError] = []
    while True:
        try:
            await asyncio.shield(completion)
            break
        except asyncio.CancelledError as error:
            cancelled.append(error)
            if completion.cancelled():
                break
        except Exception:  # noqa: BLE001 - a trusted port's failure has no safe outward text
            failure = ExecutionHeldError("session cleanup failed")
            if cancelled:
                raise BaseExceptionGroup(
                    "session cancellation and cleanup", [*cancelled, failure]
                ) from None
            raise failure from None
        except BaseExceptionGroup as error:
            if cancelled:
                raise BaseExceptionGroup(
                    "session cancellation and cleanup", [*cancelled, error]
                ) from None
            raise
    if len(cancelled) == 1:
        raise cancelled[0]
    if cancelled:
        raise BaseExceptionGroup("session call cancellations", cancelled)


class OwnedCallSession:
    """In-process transfer from a trusted factory, never a wire/caller authority.

    Constructor refusal leaves ownership with the factory. After it returns this
    exact object, the execution bridge takes it once. The completion task must own
    cleanup of the remaining session/IMAGE resources and must not be cancelled by
    the factory. Fixture tasks prove component coordination only, not real child reaping.
    """

    __slots__ = (
        "_call",
        "_claimed",
        "_completion",
        "_control",
        "_finished",
        "_framing",
        "_limits",
        "_observation",
        "_pipe_taken",
        "_profile",
        "_read_fd",
        "_request",
        "_stamp",
    )

    def __init__(
        self,
        call: BoundCall,
        read_fd: int,
        control: socket.socket,
        *,
        framing: Framing,
        limits: WatchLimits,
        completion: asyncio.Task[None],
    ) -> None:
        fault_for_call(call)
        if type(read_fd) is not int or read_fd < 0 or type(control) is not socket.socket:
            raise ExecutionHeldError("invalid owned session descriptors")
        if type(framing) is not Framing or type(limits) is not WatchLimits:
            raise ExecutionHeldError("invalid owned session configuration")
        limits.__post_init__()
        if (
            type(completion) is not asyncio.Task
            or completion is asyncio.current_task()
            or completion.get_loop() is not asyncio.get_running_loop()
        ):
            raise ExecutionHeldError("native same-loop cleanup task required")
        self._call = call
        self._profile = call.profile
        self._stamp = _profile_stamp(call.profile)
        self._request = encode_call(call.request)
        self._read_fd: int | None = read_fd
        self._control = control
        self._framing = framing
        self._limits = limits
        self._completion = completion
        self._claimed = False
        self._pipe_taken = False
        self._observation: PipeObservation | None = None
        self._finished = False

    def claim(self) -> None:
        """Never take or close a session already owned by another invocation."""
        if self._claimed:
            raise ExecutionHeldError("session already claimed")
        self._claimed = True

    def _matches(self, call: BoundCall) -> bool:
        return (
            call is self._call
            and call.profile is self._profile
            and _profile_stamp(call.profile) == self._stamp
            and encode_call(call.request) == self._request
        )

    async def observe(self, call: BoundCall) -> None:
        """Only the same native call can transfer the actual pipe into the kernel."""
        if not self._claimed or self._pipe_taken or not self._matches(call):
            raise ExecutionHeldError("session is not bound to this call")
        descriptor = self._read_fd
        if descriptor is None:
            raise ExecutionHeldError("owned stdout unavailable")
        self._read_fd = None
        self._pipe_taken = True
        self._observation = await watch_owned_pipe(
            descriptor, self._control, framing=self._framing, limits=self._limits
        )

    def _release_descriptors(self) -> bool:
        failed = False
        if self._read_fd is not None:
            descriptor, self._read_fd = self._read_fd, None
            try:
                os.close(descriptor)
            except OSError:
                failed = True
        if self._control.fileno() >= 0:
            observation = self._observation
            if not self._pipe_taken or (
                observation is not None and not observation.control_eof_requested
            ):
                # A clean EOF is still unsupported by this deny-only adapter.
                with suppress(OSError):
                    self._control.shutdown(socket.SHUT_RDWR)
            try:
                self._control.close()
            except OSError:
                failed = True
        return failed

    async def finish(self) -> None:
        """Return only after the actual held task completes; no premature lease release."""
        if self._finished:
            return
        failed = self._release_descriptors()
        try:
            await _join_owner(self._completion)
        except BaseException as error:
            if failed:
                raise BaseExceptionGroup(
                    "session owner and descriptor cleanup",
                    [error, ExecutionHeldError("session descriptor cleanup failed")],
                ) from None
            raise
        if failed:
            raise ExecutionHeldError("session descriptor cleanup failed")
        self._finished = True

    def fault_payload(self, call: BoundCall) -> bytes:
        """Revalidate both identity and completed observation before wire projection."""
        observation = self._observation
        if (
            not self._finished
            or not self._matches(call)
            or type(observation) is not PipeObservation
            or observation.observation.reason is not StopReason.TOOL_EVENT
            or not observation.control_eof_requested
            or observation.control_close_failed
            or observation.stdout_close_failed
            or not self._completion.done()
            or self._completion.cancelled()
            or self._completion.exception() is not None
        ):
            raise ExecutionHeldError("no completed bound tool observation")
        return encode_fault(fault_for_call(call))


def _native_session(value: object) -> OwnedCallSession:
    if type(value) is not OwnedCallSession:
        raise ExecutionHeldError("native owned session required")
    return value


class SessionFactory(Protocol):
    """Trusted composition only; absent IMAGE/custody/release owners stay HELD.

    A failed/cancelled open must clean resources that it has not transferred. A
    returned OwnedCallSession transfers those handles and its same-loop cleanup
    task. No caller JSON, raw decoder or observed boolean can implement admission.
    """

    async def open(self, call: BoundCall) -> OwnedCallSession: ...


class ObservedToolFault:
    """Internal completed-session receipt, not user-supplied codec data."""

    __slots__ = ("_session",)

    def __init__(self, session: OwnedCallSession, call: BoundCall) -> None:
        if type(session) is not OwnedCallSession:
            raise ExecutionHeldError("invalid observed session")
        session.fault_payload(call)
        self._session = session

    def payload_for(self, call: BoundCall) -> bytes:
        return self._session.fault_payload(call)


class ToolFaultExecution:
    """Concrete pipe-to-denial component; never fabricates successful execution."""

    def __init__(self, factory: SessionFactory | None = None) -> None:
        self._factory = factory

    async def execute(self, call: BoundCall) -> ObservedToolFault:
        """Open once, watch once, finish once; no retry or account/profile switching."""
        fault_for_call(call)
        if call.profile.provider != "grok_cli":
            raise ExecutionHeldError("tool observer provider is not supported")
        factory = self._factory
        if factory is None:
            raise ExecutionHeldError("trusted pipe factory unavailable")
        session: OwnedCallSession | None = None
        claimed = False
        primary: BaseException | None = None
        try:
            session = _native_session(await factory.open(call))
            session.claim()
            claimed = True
            await session.observe(call)
        except asyncio.CancelledError as error:
            primary = error
            raise
        except Exception:  # noqa: BLE001 - generic failures are HELD, never a tool event
            primary = ExecutionHeldError("owned execution unavailable")
            raise primary from None
        except BaseException as error:
            primary = error
            raise
        finally:
            if session is not None and claimed:
                try:
                    await session.finish()
                except BaseException as error:
                    if primary is not None:
                        raise BaseExceptionGroup(
                            "owned execution and session cleanup", [primary, error]
                        ) from None
                    raise
        return ObservedToolFault(session, call)
