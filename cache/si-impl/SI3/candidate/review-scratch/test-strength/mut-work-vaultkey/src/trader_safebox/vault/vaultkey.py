"""The documented tvk1 key envelope and bounded FIFO intake, independent of storage.

Owner: linux-design/result.json, VAULT DESIGN FOR LINUX sections 4 and 11;
si-design/PLAN.md SI3 retargets that design into this closed safe-box package.

Only the future local ``vault new-key`` command may call ``render_text``. This
foundation adds no command, signer, encryption, environment read or persistence. Wiping
overwrites the owned buffer; Python cannot wipe a caller's immutable input or
temporary strings, nor guarantee removal of copies made by the interpreter.
"""

import base64
import binascii
import errno
import hashlib
import hmac
import os
import re
import secrets
import stat
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from enum import StrEnum
from typing import Final, NoReturn, Self

from trader_safebox.vault.scrub import Masker

KEY_BYTES: Final = 32
KEY_TEXT_CHARS: Final = 55
ENCODED_KEY_CHARS: Final = 43
CHECK_BYTES: Final = 4
ENCODED_CHECK_CHARS: Final = 6
KEY_PREFIX: Final = "tvk1."
CHECK_DOMAIN: Final = b"trader-vault/1/check"
MAX_KEY_INTAKE_BYTES: Final = 1024  # LX-L6's documented 1 KiB pipe payload cap.
_PAYLOAD_SPLIT_PARTS: Final = 3  # Two LF-terminated lines leave one final empty split part.
_REDACTED: Final = "***"
_NOT_COPYABLE: Final = "a VaultKey cannot be pickled or copied"
_BASE64URL: Final = re.compile(r"[A-Za-z0-9_-]+", flags=re.ASCII)


class KeyMalformedReason(StrEnum):
    """The four documented safe reasons; none carries input fragments."""

    PREFIX = "prefix"
    LENGTH = "length"
    CHARSET = "charset"
    CHECK = "check"


class VaultKeyMalformedError(ValueError):
    """A malformed key envelope, with only a closed reason safe to display."""

    def __init__(self, reason: KeyMalformedReason) -> None:
        self.reason = reason
        super().__init__(f"vault key malformed: {reason.value}")


class VaultKeyWipedError(ValueError):
    """An explicitly wiped key cannot be read or rendered again."""


def _encode(value: bytes | bytearray | memoryview) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _check(value: bytes | bytearray | memoryview) -> str:
    digest = hashlib.sha256(CHECK_DOMAIN)
    digest.update(value)
    return _encode(digest.digest()[:CHECK_BYTES])


def _key_text(value: bytes | bytearray | memoryview) -> str:
    return KEY_PREFIX + _encode(value) + "." + _check(value)


def _shape(text: str) -> KeyMalformedReason | None:
    """Validate the fixed shape without performing a coercion or raising."""
    if len(text) != KEY_TEXT_CHARS:
        return KeyMalformedReason.LENGTH
    if not text.startswith(KEY_PREFIX):
        return KeyMalformedReason.PREFIX
    encoded, separator, check = text[len(KEY_PREFIX) :].partition(".")
    if not separator or "." in check:
        return KeyMalformedReason.CHARSET
    if len(encoded) != ENCODED_KEY_CHARS or len(check) != ENCODED_CHECK_CHARS:
        return KeyMalformedReason.LENGTH
    if _BASE64URL.fullmatch(encoded) is None or _BASE64URL.fullmatch(check) is None:
        return KeyMalformedReason.CHARSET
    return None


def _decode(text: str) -> tuple[bytearray | None, KeyMalformedReason | None]:
    """Return refusals, so a malformed input frame is absent from its traceback."""
    problem = _shape(text)
    if problem is not None:
        return None, problem
    encoded, _, check = text[len(KEY_PREFIX) :].partition(".")
    try:
        decoded = bytearray(base64.b64decode(encoded + "=", altchars=b"-_", validate=True))
    except binascii.Error:
        return None, KeyMalformedReason.CHARSET
    # RFC 4648's unused padding bits must also be canonical. Otherwise different
    # strings name one key, hiding a typing error from the checksum.
    if len(decoded) != KEY_BYTES or not hmac.compare_digest(_encode(decoded), encoded):
        decoded[:] = bytes(len(decoded))
        return None, KeyMalformedReason.CHARSET
    if not hmac.compare_digest(_check(decoded), check):
        decoded[:] = bytes(len(decoded))
        return None, KeyMalformedReason.CHECK
    return decoded, None


class VaultKey:
    """A 32-byte key with explicit text export and best-effort owned-buffer wiping."""

    __slots__ = ("_buffer", "_wiped")

    def __init__(self, value: object) -> None:
        """Copy exactly 32 bytes; no integer, text or implicit conversion is accepted."""
        if not isinstance(value, bytes | bytearray | memoryview):
            del value
            raise TypeError("a VaultKey is built from bytes")
        window = memoryview(value)
        del value
        try:
            if window.nbytes != KEY_BYTES:
                raise VaultKeyMalformedError(KeyMalformedReason.LENGTH)
            self._buffer = bytearray(window)
            self._wiped = False
        finally:
            window.release()

    @classmethod
    def generate(cls) -> Self:
        """Obtain the documented 32 bytes from the operating system's CSPRNG."""
        return cls(secrets.token_bytes(KEY_BYTES))

    @classmethod
    def parse(cls, text: str) -> Self:
        """Parse exact canonical tvk1 text; refuse whitespace and alternate encodings."""
        if type(text) is not str:
            del text
            raise TypeError("vault key text must be a string")
        decoded, problem = _decode(text)
        del text
        if problem is not None:
            raise VaultKeyMalformedError(problem)
        if decoded is None:
            raise RuntimeError("vault key decoder returned no result")
        try:
            return cls(decoded)
        finally:
            decoded[:] = bytes(len(decoded))

    @property
    def is_wiped(self) -> bool:
        """Whether the owned buffer has been explicitly cleared."""
        return self._wiped

    def _require_value(self) -> None:
        if self._wiped:
            raise VaultKeyWipedError("the vault key was wiped")

    @contextmanager
    def view(self) -> Iterator[memoryview]:
        """Expose a read-only borrowed buffer, released when the block ends."""
        self._require_value()
        window = memoryview(self._buffer).toreadonly()
        try:
            yield window
        finally:
            window.release()

    def render_text(self) -> str:
        """Explicit export reserved for the future local ``vault new-key`` command."""
        with self.view() as value:
            return _key_text(value)

    def register_with(self, masker: Masker) -> None:
        """Register raw and complete tvk1 renderings before any output is produced.

        This does not invoke the public ``render_text`` export reserved for the
        future local new-key command. Masker necessarily keeps immutable copies.
        """
        with self.view() as value:
            masker.add(bytes(value))
            masker.add(_key_text(value))

    def wipe(self) -> None:
        """Zero the owned buffer in place; safe for partial construction and repeats."""
        buffer = getattr(self, "_buffer", None)
        if buffer is not None:
            buffer[:] = bytes(len(buffer))
        self._wiped = True

    def __enter__(self) -> Self:
        """Enter a block that wipes the key on normal or exceptional exit."""
        self._require_value()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.wipe()

    def __del__(self) -> None:
        self.wipe()

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, VaultKey):
            return NotImplemented
        if self._wiped or other.is_wiped:
            return False
        with self.view() as mine, other.view() as theirs:
            return hmac.compare_digest(mine, theirs)

    def __hash__(self) -> NoReturn:
        raise TypeError("a VaultKey is not hashable")

    def __repr__(self) -> str:
        return _REDACTED

    def __str__(self) -> str:
        return _REDACTED

    def __format__(self, format_spec: str) -> str:
        del format_spec
        return _REDACTED

    def __reduce__(self) -> NoReturn:
        raise TypeError(_NOT_COPYABLE)

    def __reduce_ex__(self, protocol: object) -> NoReturn:
        del protocol
        raise TypeError(_NOT_COPYABLE)

    def __copy__(self) -> NoReturn:
        raise TypeError(_NOT_COPYABLE)

    def __deepcopy__(self, memo: dict[int, object]) -> NoReturn:
        del memo
        raise TypeError(_NOT_COPYABLE)


class IntakeProblem(StrEnum):
    """Closed diagnostics: no payload, OS exception text or secret fragment is stored."""

    KEY_MISSING = "KEY_MISSING"
    KEY_MALFORMED = "KEY_MALFORMED"
    FD_NOT_FIFO = "FD_NOT_FIFO"
    PAYLOAD_LIMIT = "PAYLOAD_LIMIT"
    PAYLOAD_FORMAT = "PAYLOAD_FORMAT"
    PAYLOAD_ASCII = "PAYLOAD_ASCII"
    READ_FAILED = "READ_FAILED"


@dataclass(frozen=True, slots=True)
class KeyIntake:
    """The documented current/next keys and closed problems; no signing authority."""

    current: VaultKey | None
    next: VaultKey | None
    problems: tuple[IntakeProblem, ...]


def _refused_intake(problem: IntakeProblem) -> KeyIntake:
    return KeyIntake(None, None, (problem,))


def _parse_intake(payload: bytearray) -> KeyIntake:
    if not payload:
        return _refused_intake(IntakeProblem.KEY_MISSING)
    try:
        text = payload.decode("ascii")
    except UnicodeDecodeError:
        return _refused_intake(IntakeProblem.PAYLOAD_ASCII)
    lines = text.split("\n")
    if (
        len(lines) != _PAYLOAD_SPLIT_PARTS
        or lines[-1] != ""
        or not lines[0].startswith("current=")
        or not lines[1].startswith("next=")
    ):
        return _refused_intake(IntakeProblem.PAYLOAD_FORMAT)
    current_text = lines[0][len("current=") :]
    next_text = lines[1][len("next=") :]
    current = None
    next_key = None
    try:
        if current_text:
            current = VaultKey.parse(current_text)
        if next_text:
            next_key = VaultKey.parse(next_text)
    except VaultKeyMalformedError:
        if current is not None:
            current.wipe()
        if next_key is not None:
            next_key.wipe()
        return _refused_intake(IntakeProblem.KEY_MALFORMED)
    if current is None and next_key is None:
        return _refused_intake(IntakeProblem.KEY_MISSING)
    return KeyIntake(current, next_key, ())


def read_key_intake(fd: int) -> KeyIntake:
    """Own and close a FIFO fd; parse the fixed ASCII payload without environment reads.

    The inherited writer must finish its documented two-line pipe payload and
    close. No new read deadline is introduced here. At most the documented1KiB
    is read: filling that whole buffer already makes the fixed two-key envelope
    impossible (each key is at most55chars), and is refused without reading more.
    """
    if type(fd) is not int:
        return _refused_intake(IntakeProblem.KEY_MISSING)
    payload = bytearray()
    try:
        try:
            observed = os.fstat(fd)
        except (OSError, OverflowError, ValueError):
            return _refused_intake(IntakeProblem.KEY_MISSING)
        if not stat.S_ISFIFO(observed.st_mode):
            return _refused_intake(IntakeProblem.FD_NOT_FIFO)
        try:
            while len(payload) < MAX_KEY_INTAKE_BYTES:
                chunk = os.read(fd, MAX_KEY_INTAKE_BYTES - len(payload))
                if not chunk:
                    break
                payload.extend(chunk)
                del chunk
        except OSError as error:
            problem = (
                IntakeProblem.KEY_MISSING
                if error.errno == errno.EBADF
                else IntakeProblem.READ_FAILED
            )
            return _refused_intake(problem)
        if len(payload) == MAX_KEY_INTAKE_BYTES:
            return _refused_intake(IntakeProblem.PAYLOAD_LIMIT)
        return _parse_intake(payload)
    finally:
        payload[:] = bytes(len(payload))
        with suppress(OSError, OverflowError, ValueError):
            os.close(fd)
