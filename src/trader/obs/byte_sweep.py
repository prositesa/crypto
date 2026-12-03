r"""Sweep byte stores for registered canary values, raw and transformed (Phase 18 FN15).

Owner document: .cache/p17-design/PLAN.md FN15 (canaries are searched for in the journals, in
core.db and market.db bytes, in bundles). ``sink_scanner`` finds secret-SHAPED text; this module
finds REGISTERED values in bytes, in every encoding of a closed set, the way the registered-value
``Masker`` of ``trader.admin.vault.scrub`` does for text. It is the detector only: no store of the
running product is wired to it here.

For each canary the needle set is, for the value itself and for each decoded form of it:

* the bytes as given (``RAW``), or for text its UTF-8, UTF-16-LE and UTF-16-BE bytes;
* for text, the body of the JSON string ``json.dumps`` writes for it, without its two quotes:
  with ``\uXXXX`` escapes as ASCII (``ensure_ascii=True``, ``JSON_ASCII``) and with the
  characters kept as UTF-8 (``ensure_ascii=False``, ``JSON_UTF8``); each is registered only where
  it differs from the plain text, so a text JSON leaves as it is keeps its one ``UTF8`` label;
  for ASCII text that JSON escapes (a control character such as a line break, a quote or a
  backslash) the two bodies are the same bytes, so that one needle is registered under both
  labels and each occurrence of it is reported twice, once as ``JSON_ASCII`` and once as
  ``JSON_UTF8``;
* lower and upper hex;
* base64 and base64url: the value's own encoding with and without padding, and the fragment
  that is the same whatever precedes and follows it when the value sits at byte offset 0, 1 or
  2 (mod 3) inside a larger encoded buffer;
* percent-encoding with upper and lower hex digits.

Decoded forms: a value that is itself hex text, base64 or base64url text, or a PEM block also
registers the bytes it decodes to, with the same encodings.

A finding carries the canary's index, the form and encoding labels, the path and the byte
offset; never the value, a needle or a digest. Opens are read-only. A path that is missing,
unreadable, not a regular file or a link is an explicit ``SweepError``; ``SweepResult.clean`` is
true only with no finding, no error and no truncation. An empty tree is clean with
``files_swept == 0``: a caller that expects a store checks that count.

Limits, stated plainly: only the listed encodings are known (a compressed, encrypted or split
value passes); a value that SQLite spreads over overflow pages is cut by page pointers and is
not found as one run; hex, base64, percent and JSON renderings are searched as ASCII or UTF-8
only, not as UTF-16; a JSON string body is searched only as ``json.dumps`` spells it, so another
encoder's choices (``\/`` for a slash, upper-case ``\uXXXX`` digits) are not found, nor is a
JSON string encoded twice; a PEM re-wrapped at another line width matches neither its text nor
its decoded body; a file that changes during the sweep is read as it was served; the needle set
holds copies of the canaries in memory, so it is meant for synthetic canaries.
"""

import base64
import binascii
import json
import os
import re
import stat
from collections.abc import Callable, Generator, Iterable
from contextlib import closing
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Final, cast

MIN_CANARY_BYTES: Final = 8
DEFAULT_CHUNK_BYTES: Final = 1 << 20
MAX_CHUNK_BYTES: Final = 1 << 26
MAX_FINDINGS: Final = 10_000
BYTES_LABEL: Final = "<bytes>"


class CanaryForm(StrEnum):
    """Which bytes of a canary were encoded: the value itself or what it decodes to."""

    VALUE = "VALUE"
    HEX_DECODED = "HEX_DECODED"
    BASE64_DECODED = "BASE64_DECODED"
    PEM_DECODED = "PEM_DECODED"


class SweepEncoding(StrEnum):
    """Closed vocabulary of needle encodings."""

    RAW = "RAW"
    UTF8 = "UTF8"
    UTF16_LE = "UTF16_LE"
    UTF16_BE = "UTF16_BE"
    HEX_LOWER = "HEX_LOWER"
    HEX_UPPER = "HEX_UPPER"
    BASE64_PADDED = "BASE64_PADDED"
    BASE64_UNPADDED = "BASE64_UNPADDED"
    BASE64_ALIGN0 = "BASE64_ALIGN0"
    BASE64_ALIGN1 = "BASE64_ALIGN1"
    BASE64_ALIGN2 = "BASE64_ALIGN2"
    BASE64URL_PADDED = "BASE64URL_PADDED"
    BASE64URL_UNPADDED = "BASE64URL_UNPADDED"
    BASE64URL_ALIGN0 = "BASE64URL_ALIGN0"
    BASE64URL_ALIGN1 = "BASE64URL_ALIGN1"
    BASE64URL_ALIGN2 = "BASE64URL_ALIGN2"
    PERCENT_UPPER = "PERCENT_UPPER"
    PERCENT_LOWER = "PERCENT_LOWER"
    JSON_ASCII = "JSON_ASCII"
    JSON_UTF8 = "JSON_UTF8"


class SweepErrorReason(StrEnum):
    """Why a path was not swept; no operating-system message is kept."""

    MISSING = "MISSING"
    UNREADABLE = "UNREADABLE"
    NOT_REGULAR_FILE = "NOT_REGULAR_FILE"
    NOT_A_DIRECTORY = "NOT_A_DIRECTORY"
    LINK_NOT_FOLLOWED = "LINK_NOT_FOLLOWED"


@dataclass(frozen=True, slots=True)
class SweepFinding:
    """One needle occurrence; no canary bytes are retained by this record."""

    canary: int
    form: CanaryForm
    encoding: SweepEncoding
    path: str
    offset: int

    def __post_init__(self) -> None:
        if type(self.form) is not CanaryForm or type(self.encoding) is not SweepEncoding:
            raise ValueError("form/encoding must be closed labels")
        if (
            type(self.canary) is not int
            or type(self.offset) is not int
            or self.canary < 0
            or self.offset < 0
        ):
            raise ValueError("canary/offset must be native non-negative integers")
        if type(self.path) is not str:
            raise ValueError("path must be a native str")


@dataclass(frozen=True, slots=True)
class SweepError:
    """One path that could not be swept."""

    path: str
    reason: SweepErrorReason

    def __post_init__(self) -> None:
        if type(self.path) is not str or type(self.reason) is not SweepErrorReason:
            raise ValueError("path/reason must be a native str and a closed reason")


@dataclass(frozen=True, slots=True)
class SweepResult:
    """Outcome of one sweep: findings, unswept paths and what was actually read."""

    findings: tuple[SweepFinding, ...]
    errors: tuple[SweepError, ...]
    files_swept: int
    bytes_swept: int
    truncated: bool

    @property
    def clean(self) -> bool:
        """True only when nothing was found, nothing was skipped and nothing was cut."""
        return not self.findings and not self.errors and not self.truncated


_URLSAFE: Final = bytes.maketrans(b"+/", b"-_")
_STANDARD_TEXT: Final = str.maketrans("-_", "+/")
_UNRESERVED: Final = frozenset(
    b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~"
)
_HEX_TEXT: Final = re.compile(r"(?:[0-9A-Fa-f]{2})+")
_BASE64_TEXT: Final = re.compile(r"([A-Za-z0-9+/]+|[A-Za-z0-9_-]+)(={0,2})")
_PEM_BLOCK: Final = re.compile(r"-----BEGIN ([A-Z0-9 ]+)-----(.*?)-----END \1-----", re.DOTALL)
# Leading characters of base64(pad + value) that depend on the pad bytes, by pad length, and
# trailing characters (padding included) that depend on what follows, by (pad + value) % 3.
_ALIGN_LEAD: Final = (0, 2, 3)
_ALIGN_TAIL: Final = (0, 3, 2)


def _utf16(raw: bytes, codec: str) -> bytes:
    return raw.decode("utf-8").encode(codec)


def _unpadded(raw: bytes) -> bytes:
    return base64.b64encode(raw).rstrip(b"=")


def _aligned(raw: bytes, shift: int) -> bytes:
    encoded = base64.b64encode(bytes(shift) + raw)
    return encoded[_ALIGN_LEAD[shift] : len(encoded) - _ALIGN_TAIL[(shift + len(raw)) % 3]]


def _percent(raw: bytes, digits: bytes) -> bytes:
    out = bytearray()
    for byte in raw:
        if byte in _UNRESERVED:
            out.append(byte)
        else:
            out += b"%" + digits[byte >> 4 : (byte >> 4) + 1] + digits[byte & 15 : (byte & 15) + 1]
    return bytes(out)


def _json_body(raw: bytes, *, ensure_ascii: bool) -> bytes:
    """The JSON string ``json.dumps`` writes for the text, without its two quotes."""
    body = json.dumps(raw.decode("utf-8"), ensure_ascii=ensure_ascii)[1:-1]
    return body.encode("ascii" if ensure_ascii else "utf-8")


# Read at call time by CanaryNeedles: every label here yields one needle per applicable form.
# Two labels can yield the same bytes (JSON_ASCII and JSON_UTF8 of ASCII text that JSON escapes):
# that needle then holds both owners and each occurrence is reported under both labels.
_ENCODERS: Final[dict[SweepEncoding, Callable[[bytes], bytes]]] = {
    SweepEncoding.RAW: bytes,
    SweepEncoding.UTF8: bytes,
    SweepEncoding.UTF16_LE: lambda raw: _utf16(raw, "utf-16-le"),
    SweepEncoding.UTF16_BE: lambda raw: _utf16(raw, "utf-16-be"),
    SweepEncoding.HEX_LOWER: binascii.hexlify,
    SweepEncoding.HEX_UPPER: lambda raw: binascii.hexlify(raw).upper(),
    SweepEncoding.BASE64_PADDED: base64.b64encode,
    SweepEncoding.BASE64_UNPADDED: _unpadded,
    SweepEncoding.BASE64_ALIGN0: lambda raw: _aligned(raw, 0),
    SweepEncoding.BASE64_ALIGN1: lambda raw: _aligned(raw, 1),
    SweepEncoding.BASE64_ALIGN2: lambda raw: _aligned(raw, 2),
    SweepEncoding.BASE64URL_PADDED: lambda raw: base64.b64encode(raw).translate(_URLSAFE),
    SweepEncoding.BASE64URL_UNPADDED: lambda raw: _unpadded(raw).translate(_URLSAFE),
    SweepEncoding.BASE64URL_ALIGN0: lambda raw: _aligned(raw, 0).translate(_URLSAFE),
    SweepEncoding.BASE64URL_ALIGN1: lambda raw: _aligned(raw, 1).translate(_URLSAFE),
    SweepEncoding.BASE64URL_ALIGN2: lambda raw: _aligned(raw, 2).translate(_URLSAFE),
    SweepEncoding.PERCENT_UPPER: lambda raw: _percent(raw, b"0123456789ABCDEF"),
    SweepEncoding.PERCENT_LOWER: lambda raw: _percent(raw, b"0123456789abcdef"),
    SweepEncoding.JSON_ASCII: lambda raw: _json_body(raw, ensure_ascii=True),
    SweepEncoding.JSON_UTF8: lambda raw: _json_body(raw, ensure_ascii=False),
}
_TEXT_ONLY: Final = frozenset(
    {
        SweepEncoding.UTF8,
        SweepEncoding.UTF16_LE,
        SweepEncoding.UTF16_BE,
        SweepEncoding.JSON_ASCII,
        SweepEncoding.JSON_UTF8,
    }
)
_BINARY_ONLY: Final = frozenset({SweepEncoding.RAW})
# Read at call time by CanaryNeedles: a label here is registered only where its needle differs
# from the plain UTF-8 bytes, so a text JSON leaves as it is is not reported twice. ASCII text
# that JSON escapes has one body under both labels: one needle, each occurrence reported twice.
_ONLY_WHEN_ESCAPED: Final = frozenset({SweepEncoding.JSON_ASCII, SweepEncoding.JSON_UTF8})


def _from_hex(text: str) -> bytes | None:
    if _HEX_TEXT.fullmatch(text) is None:
        return None
    return bytes.fromhex(text)


def _from_base64(text: str) -> bytes | None:
    match = _BASE64_TEXT.fullmatch(text)
    if match is None:
        return None
    body, padding = match.group(1), match.group(2)
    if len(body) % 4 == 1 or (padding and (len(body) + len(padding)) % 4):
        return None
    try:
        return base64.b64decode(
            body.translate(_STANDARD_TEXT) + "=" * (-len(body) % 4), validate=True
        )
    except ValueError:  # binascii.Error is a ValueError
        return None


def _from_pem(text: str) -> bytes | None:
    match = _PEM_BLOCK.search(text)
    if match is None:
        return None
    # A PEM kept inside a JSON string has the two characters backslash and n as line breaks.
    return _from_base64("".join(match.group(2).replace("\\n", "\n").split()))


# Read at call time by CanaryNeedles, like _ENCODERS.
_DECODERS: Final[dict[CanaryForm, Callable[[str], bytes | None]]] = {
    CanaryForm.HEX_DECODED: _from_hex,
    CanaryForm.BASE64_DECODED: _from_base64,
    CanaryForm.PEM_DECODED: _from_pem,
}

_Owner = tuple[int, CanaryForm, SweepEncoding]


def _forms(value: object) -> list[tuple[CanaryForm, bytes, bool]]:
    if type(value) is str:
        try:
            raw = value.encode("utf-8")
        except UnicodeEncodeError:
            raise ValueError("a text canary must be encodable as UTF-8") from None
        is_text = True
    elif type(value) is bytes:
        raw = value
        is_text = False
    else:
        raise TypeError("a canary must be a native str or bytes")
    if len(raw) < MIN_CANARY_BYTES:
        raise ValueError("a canary must be at least MIN_CANARY_BYTES bytes long")
    forms = [(CanaryForm.VALUE, raw, is_text)]
    try:
        ascii_text = raw.decode("ascii")
    except UnicodeDecodeError:
        return forms
    for form, decoder in _DECODERS.items():
        decoded = decoder(ascii_text)
        if decoded is not None and len(decoded) >= MIN_CANARY_BYTES:
            forms.append((form, decoded, False))
    return forms


class CanaryNeedles:
    """The needle set of registered canaries; its repr and labels expose no canary bytes."""

    __slots__ = ("_by_bytes", "_count", "_labels", "_max_length")

    def __init__(self, canaries: Iterable[str | bytes]) -> None:
        """Derive every needle of every canary; a short or non-native canary is refused."""
        if type(canaries) in (str, bytes):
            raise TypeError("canaries must be an iterable of values, not one value")
        by_bytes: dict[bytes, list[_Owner]] = {}
        labels: list[frozenset[tuple[CanaryForm, SweepEncoding]]] = []
        for index, value in enumerate(canaries):
            own: set[tuple[CanaryForm, SweepEncoding]] = set()
            for form, raw, is_text in _forms(value):
                excluded = _BINARY_ONLY if is_text else _TEXT_ONLY
                for encoding, encoder in _ENCODERS.items():
                    if encoding in excluded:
                        continue
                    needle = encoder(raw)
                    if len(needle) < MIN_CANARY_BYTES:
                        continue
                    if encoding in _ONLY_WHEN_ESCAPED and needle == raw:
                        continue
                    by_bytes.setdefault(needle, []).append((index, form, encoding))
                    own.add((form, encoding))
            labels.append(frozenset(own))
        if not labels:
            raise ValueError("at least one canary is required")
        self._by_bytes = by_bytes
        self._labels = tuple(labels)
        self._count = len(labels)
        self._max_length = max(len(needle) for needle in by_bytes)

    def __repr__(self) -> str:
        """Counts only."""
        return f"CanaryNeedles(canaries={self._count}, needles={len(self._by_bytes)})"

    @property
    def canary_count(self) -> int:
        """Number of registered canaries."""
        return self._count

    def labels(self, canary: int) -> frozenset[tuple[CanaryForm, SweepEncoding]]:
        """Return the (form, encoding) labels searched for one canary index."""
        if type(canary) is not int or not 0 <= canary < self._count:
            raise ValueError("canary must be a registered index")
        return self._labels[canary]

    def _scan(
        self, buffer: bytes, base: int, fresh_from: int, path: str, out: list[SweepFinding]
    ) -> bool:
        """Append occurrences that end after ``fresh_from``; return True when cut at the cap."""
        for needle, owners in self._by_bytes.items():
            position = buffer.find(needle, max(0, fresh_from - len(needle) + 1))
            while position != -1:
                for index, form, encoding in owners:
                    if len(out) >= MAX_FINDINGS:
                        return True
                    out.append(SweepFinding(index, form, encoding, path, base + position))
                position = buffer.find(needle, position + 1)
        return False


def _carry_length(max_needle_length: int) -> int:
    """Bytes kept from one chunk to the next so a needle across the boundary is whole."""
    return max_needle_length - 1


def _needles(needles: object) -> CanaryNeedles:
    if type(needles) is not CanaryNeedles:
        raise TypeError("needles must be a CanaryNeedles")
    return needles


def _path_text(path: object) -> str:
    try:
        text = os.fspath(path)  # type: ignore[call-overload]
    except TypeError:
        raise TypeError("path must be a str or a str path object") from None
    if type(text) is not str:
        raise TypeError("path must be a str or a str path object")
    return text


def _ordered(findings: list[SweepFinding]) -> tuple[SweepFinding, ...]:
    return tuple(sorted(findings, key=lambda row: (row.offset, row.canary, row.form, row.encoding)))


def sweep_bytes(needles: CanaryNeedles, data: bytes, *, label: str = BYTES_LABEL) -> SweepResult:
    """Sweep one in-memory byte string; ``label`` is reported as the path."""
    owner = _needles(needles)
    if type(data) is not bytes:
        raise TypeError("data must be native bytes")
    if type(label) is not str:
        raise TypeError("label must be a native str")
    found: list[SweepFinding] = []
    truncated = owner._scan(data, 0, 0, label, found)  # noqa: SLF001 - same module
    return SweepResult(_ordered(found), (), 0, len(data), truncated)


def _failed(path: str, reason: SweepErrorReason) -> SweepResult:
    return SweepResult((), (SweepError(path, reason),), 0, 0, truncated=False)


def _kind(path: str, *, dir_fd: int | None = None) -> int | SweepErrorReason:
    """Classify a name without following its final link; a held parent anchors tree names."""
    try:
        if dir_fd is None:
            return os.lstat(path).st_mode
        return os.stat(path, dir_fd=dir_fd, follow_symlinks=False).st_mode
    except FileNotFoundError:
        return SweepErrorReason.MISSING
    except (OSError, ValueError):
        return SweepErrorReason.UNREADABLE


def _chunk_size(chunk_size: object) -> int:
    if type(chunk_size) is not int or not 1 <= chunk_size <= MAX_CHUNK_BYTES:
        raise ValueError("chunk_size must be a native integer from 1 to MAX_CHUNK_BYTES")
    return chunk_size


def _sweep_file(
    owner: CanaryNeedles,
    path: str,
    chunk_size: int,
    budget: int,
    *,
    dir_fd: int | None = None,
    name: str | None = None,
) -> SweepResult:
    source = path if name is None else name
    mode = _kind(source, dir_fd=dir_fd)
    if isinstance(mode, SweepErrorReason):
        return _failed(path, mode)
    if not stat.S_ISREG(mode):
        return _failed(path, SweepErrorReason.NOT_REGULAR_FILE)
    carry = _carry_length(owner._max_length)  # noqa: SLF001 - same module
    found: list[SweepFinding] = []
    errors: tuple[SweepError, ...] = ()
    truncated = False
    swept = 0
    tail = b""
    descriptor: int | None = None
    try:
        descriptor = os.open(
            source,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
            dir_fd=dir_fd,
        )
        # The opened object, rather than the earlier pathname observation, is authoritative.
        # NONBLOCK prevents a FIFO replacement from blocking before this check.
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            return _failed(path, SweepErrorReason.NOT_REGULAR_FILE)
        with os.fdopen(descriptor, "rb", closefd=False) as handle:
            while not truncated:
                chunk = handle.read(chunk_size)
                if not chunk:
                    break
                buffer = tail + chunk
                truncated = owner._scan(  # noqa: SLF001 - same module
                    buffer, swept - len(tail), len(tail), path, found
                )
                swept += len(chunk)
                tail = buffer[max(0, len(buffer) - carry) :] if carry else b""
    except (OSError, ValueError):
        errors = (SweepError(path, SweepErrorReason.UNREADABLE),)
    finally:
        if descriptor is not None:
            os.close(descriptor)
    if len(found) > budget:
        del found[budget:]
        truncated = True
    return SweepResult(_ordered(found), errors, 0 if errors else 1, swept, truncated)


def sweep_file(
    needles: CanaryNeedles,
    path: str | os.PathLike[str],
    *,
    chunk_size: int = DEFAULT_CHUNK_BYTES,
) -> SweepResult:
    """Sweep one regular file read-only in bounded chunks; a needle across chunks is found."""
    return _sweep_file(_needles(needles), _path_text(path), _chunk_size(chunk_size), MAX_FINDINGS)


def sweep_tree(
    needles: CanaryNeedles,
    root: str | os.PathLike[str],
    *,
    chunk_size: int = DEFAULT_CHUNK_BYTES,
) -> SweepResult:
    """Sweep every regular file under ``root`` in sorted order; links are reported, not followed."""
    owner = _needles(needles)
    top = _path_text(root)
    size = _chunk_size(chunk_size)
    mode = _kind(top)
    if isinstance(mode, SweepErrorReason):
        return _failed(top, mode)
    if not stat.S_ISDIR(mode):
        return _failed(top, SweepErrorReason.NOT_A_DIRECTORY)
    findings: list[SweepFinding] = []
    errors: list[SweepError] = []
    files = 0
    swept = 0
    truncated = False

    # fwalk holds each real directory while it is yielded. Relative no-follow opens use
    # that descriptor even if a pathname is renamed or replaced during traversal.
    # Closing the generator also retires ancestor descriptors when a finding cap stops us.
    pending = {str(Path(top))}
    try:
        # CPython 3.14 Lib/os.py fwalk is a generator: close runs its FD-stack finally.
        # Typeshed exposes only Iterator, omitting that real cleanup operation.
        rows = cast(
            "Generator[tuple[str, list[str], list[str], int]]",
            os.fwalk(top, follow_symlinks=False),
        )
        with closing(rows) as walk:
            for directory, subdirectories, names, parent in walk:
                pending.discard(str(Path(directory)))
                subdirectories.sort()
                for name in subdirectories:
                    child = str(Path(directory, name))
                    child_mode = _kind(name, dir_fd=parent)
                    if isinstance(child_mode, SweepErrorReason):
                        errors.append(SweepError(child, child_mode))
                    elif stat.S_ISLNK(child_mode):
                        errors.append(SweepError(child, SweepErrorReason.LINK_NOT_FOLLOWED))
                    else:
                        pending.add(child)
                for name in sorted(names):
                    if truncated:
                        break
                    one = _sweep_file(
                        owner,
                        str(Path(directory, name)),
                        size,
                        MAX_FINDINGS - len(findings),
                        dir_fd=parent,
                        name=name,
                    )
                    findings.extend(one.findings)
                    errors.extend(one.errors)
                    files += one.files_swept
                    swept += one.bytes_swept
                    truncated = one.truncated
                if truncated:
                    break
    except OSError:
        # The root can vanish or become unreadable after its initial classification.
        # Keep completed file results, but never turn a failed traversal into clean data.
        errors.append(SweepError(top, SweepErrorReason.UNREADABLE))
    if not truncated:
        reported = {str(Path(error.path)) for error in errors}
        # fwalk may skip a disappeared/refused/replaced directory. It cannot become a
        # successful empty scan: every admitted but unvisited directory is an error.
        errors.extend(
            SweepError(path, SweepErrorReason.UNREADABLE) for path in sorted(pending - reported)
        )
    return SweepResult(tuple(findings), tuple(errors), files, swept, truncated)
