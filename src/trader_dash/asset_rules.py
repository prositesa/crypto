"""Static-asset rules of the portal bundle and its asset manifest (Phase 17, task FN2).

The portal is a React + TypeScript bundle built on the development host and served as pinned
static files by the router portal service (decision PORTAL-REACT-TS-20261108). This module is the
pure checker of those files; it builds nothing, needs no Node and opens no network connection.

``scan_asset`` applies the FN2 asset rules to one file:

* no ``http://``/``https://`` (nor ``ws``/``wss``/``ftp``) URL and no protocol-relative reference,
  except the exact SVG/XML namespace names of ``ALLOWED_NAMESPACE_NAMES``. A URL is read up to its
  token boundary and compared whole, so a namespace used as a prefix of another address is
  refused and a scheme inside a longer word is not a URL;
* no ``innerHTML``, ``outerHTML``, ``insertAdjacentHTML``, ``dangerouslySetInnerHTML`` or
  ``document.write``;
* no ``eval``, ``new Function``/``Function(...)`` or ``setTimeout``/``setInterval`` with a string;
* in HTML and SVG: no ``on*`` attribute, no inline ``<script>``, no ``javascript:`` address, no
  ``style=`` attribute and no ``<style>`` element;
* no ``type=password`` and no field whose name contains ``password``;
* no source-map reference and no source-map file;
* no demo dataset marker;
* text assets are UTF-8 and every file has a suffix of the closed set ``KIND_BY_SUFFIX``.

In HTML and SVG the address, protocol-relative and password rules also read every attribute value
as the browser reads it: character references resolved, tab and newline removed from an address,
and a backslash taken for a slash at the start of a relative address. ``https&#58;//``,
``&#47;&#47;`` and ``pass&#119;ord`` are therefore found although the raw text does not show them.

Third-party files (a vendor chunk such as React DOM or Lightweight Charts, and the licence notices
that ship with it) are scanned like every other file. React DOM handles
``dangerouslySetInnerHTML`` and creates elements through ``innerHTML`` by design, and its
production error text, a vendor ``@license`` header and every licence notice name an address that
is never fetched, so such a file breaks ``EXTERNAL_URL`` or ``UNSAFE_HTML_SINK``. The only way to
accept such a finding is a reviewed ``AssetAllowance`` row: the file's path and sha256, the exact
finding (line, rule, detail) and the reason it is harmless. ``apply_allowances`` removes exactly
the findings that rows name; a row exists only for ``ALLOWABLE_RULES``, covers only a file that the
manifest lists under a third-party licence (never ``PROJECT``), and a row that covers nothing (the
bytes changed, the file is gone, the finding no longer occurs) is reported itself, so a row cannot
outlive its file. First-party files have no allowance: their findings are removed by changing the
asset. The reviewed rows are ``THIRD_PARTY_ALLOWANCES`` in this module and change only in a
reviewed commit together with the file they name.

``AssetManifest`` is the model of ``assets.lock.json`` (path, sha256, size, licence), and
``verify_manifest`` requires the manifest to equal the files exactly and every cacheable asset to
carry the first ``HASH_NAME_HEX`` hex digits of its sha256 in its name.
"""

import enum
import hashlib
import json
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping
    from pathlib import Path

MANIFEST_NAME: Final = "assets.lock.json"
MANIFEST_FORMAT: Final = 1
HASH_NAME_HEX: Final = 16
MAX_PATH_LENGTH: Final = 200
MAX_DETAIL_LENGTH: Final = 80


class AssetRule(enum.StrEnum):
    """The closed set of asset findings."""

    EXTERNAL_URL = "EXTERNAL_URL"
    UNSAFE_HTML_SINK = "UNSAFE_HTML_SINK"
    DYNAMIC_CODE = "DYNAMIC_CODE"
    EVENT_HANDLER_ATTRIBUTE = "EVENT_HANDLER_ATTRIBUTE"
    INLINE_SCRIPT = "INLINE_SCRIPT"
    INLINE_STYLE = "INLINE_STYLE"
    PASSWORD_FIELD = "PASSWORD_FIELD"  # noqa: S105 - a rule name, not a credential
    SOURCE_MAP = "SOURCE_MAP"
    DEMO_DATASET = "DEMO_DATASET"
    NOT_UTF8 = "NOT_UTF8"
    UNKNOWN_ASSET_TYPE = "UNKNOWN_ASSET_TYPE"


class AssetKind(enum.StrEnum):
    """How a file of the bundle is read."""

    HTML = "html"
    SCRIPT = "script"
    STYLE = "style"
    DATA = "data"
    SVG = "svg"
    TEXT = "text"
    BINARY = "binary"


# The closed suffix set of the bundle. A binary asset (font, raster image) is pinned by the
# manifest only; its bytes are not text and are not scanned.
KIND_BY_SUFFIX: Final[dict[str, AssetKind]] = {
    ".html": AssetKind.HTML,
    ".js": AssetKind.SCRIPT,
    ".css": AssetKind.STYLE,
    ".json": AssetKind.DATA,
    ".svg": AssetKind.SVG,
    ".txt": AssetKind.TEXT,
    ".woff2": AssetKind.BINARY,
    ".png": AssetKind.BINARY,
    ".ico": AssetKind.BINARY,
}
SOURCE_MAP_SUFFIX: Final = ".map"
_MARKUP_KINDS: Final = frozenset({AssetKind.HTML, AssetKind.SVG})

# The only absolute addresses a bundle may contain: namespace NAMES (never fetched) that markup
# and the React DOM runtime use. A URL token is allowed only when its scheme is exactly
# NAMESPACE_SCHEME and the rest of the WHOLE token is one of these names, case-sensitively. The
# names are kept without their scheme because the source tree holds no URL literal (the scope
# law SCOPE-URL of tests/architecture/rules/scope.py).
NAMESPACE_SCHEME: Final = "http"
ALLOWED_NAMESPACE_NAMES: Final = frozenset(
    {
        "www.w3.org/2000/svg",
        "www.w3.org/1999/xlink",
        "www.w3.org/1999/xhtml",
        "www.w3.org/1998/Math/MathML",
        "www.w3.org/XML/1998/namespace",
        "www.w3.org/2000/xmlns/",
    }
)

# A URL token: a network scheme that does not continue a longer scheme word, then everything up
# to the first character that cannot be part of an address in markup, script or style text.
_URL_RE: Final = re.compile(r"(?i)(?<![a-z0-9+.\-])(?:https?|wss?|ftp)://[^\s\"'`<>()\\]*")
# `//host/...` in the places where a browser reads an address.
_PROTOCOL_RELATIVE_RE: Final = re.compile(
    r"(?i)(?:(?<![\w$\-])(?:src|href|action|formaction|poster|srcset|data|xlink:href)"
    r"\s*=\s*[\"'`]?\s*|(?<![\w$\-])url\(\s*[\"']?\s*|@import\s+[\"']\s*)//"
)
_HTML_SINK_RE: Final = re.compile(
    r"(?<![\w$])(?:innerHTML|outerHTML|insertAdjacentHTML|dangerouslySetInnerHTML)(?![\w$])"
)
_DOCUMENT_WRITE_RE: Final = re.compile(r"(?<![\w$])document\s*\.\s*write(?:ln)?\s*\(")
_EVAL_RE: Final = re.compile(r"(?<![\w$])eval(?![\w$])")
_NEW_FUNCTION_RE: Final = re.compile(r"(?<![\w$])new\s+Function(?![\w$])")
_FUNCTION_CALL_RE: Final = re.compile(r"(?<![\w$.])Function\s*\(")
_STRING_TIMER_RE: Final = re.compile(r"(?<![\w$])set(?:Timeout|Interval)\s*\(\s*[\"'`]")
_PASSWORD_TYPE_RE: Final = re.compile(r"(?i)(?<![\w$\-])type\s*[=:]\s*[\"'`]?password(?![\w$])")
_PASSWORD_NAME_RE: Final = re.compile(r"(?i)(?<![\w$\-])name\s*[=:]\s*[\"'`]?[\w\-.\[\]]*password")
_SOURCE_MAP_RE: Final = re.compile(r"[#@]\s*sourceMappingURL\s*=")
# "مثال متحرك" is the notice of the design mock-up's demo data (plan C16: no demo dataset ships).
_DEMO_RE: Final = re.compile(
    r"(?i)(?<![a-z0-9])(?:demo[-_ ]?(?:data(?:set)?|mode)|data-demo)(?![a-z0-9])|مثال متحرك"
)

_TEXT_RULES: Final[tuple[tuple[AssetRule, re.Pattern[str]], ...]] = (
    (AssetRule.EXTERNAL_URL, _PROTOCOL_RELATIVE_RE),
    (AssetRule.UNSAFE_HTML_SINK, _HTML_SINK_RE),
    (AssetRule.UNSAFE_HTML_SINK, _DOCUMENT_WRITE_RE),
    (AssetRule.DYNAMIC_CODE, _EVAL_RE),
    (AssetRule.DYNAMIC_CODE, _NEW_FUNCTION_RE),
    (AssetRule.DYNAMIC_CODE, _FUNCTION_CALL_RE),
    (AssetRule.DYNAMIC_CODE, _STRING_TIMER_RE),
    (AssetRule.PASSWORD_FIELD, _PASSWORD_TYPE_RE),
    (AssetRule.PASSWORD_FIELD, _PASSWORD_NAME_RE),
    (AssetRule.SOURCE_MAP, _SOURCE_MAP_RE),
    (AssetRule.DEMO_DATASET, _DEMO_RE),
)
_ADDRESS_NOISE_RE: Final = re.compile(r"[\x00-\x20]+")
# The URL parser removes every ASCII tab and newline from an address before it reads it.
_URL_NOISE_RE: Final = re.compile(r"[\t\n\r]")
# A relative address that starts with two slashes names another host; for an http(s) page the URL
# parser takes a backslash for a slash there ("special" schemes of the URL standard).
_RELATIVE_START_RE: Final = re.compile(r"[\\/]{2}")


@dataclass(frozen=True, slots=True, order=True)
class AssetFinding:
    """One broken asset rule: where it is and the text that broke it (bounded)."""

    name: str
    line: int
    rule: AssetRule
    detail: str


def _detail(text: str) -> str:
    return " ".join(text.split())[:MAX_DETAIL_LENGTH]


def _line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _is_allowed_address(token: str) -> bool:
    scheme, _, name = token.partition("://")
    return scheme == NAMESPACE_SCHEME and name in ALLOWED_NAMESPACE_NAMES


def _scan_text(name: str, text: str) -> "Iterator[AssetFinding]":
    for match in _URL_RE.finditer(text):
        token = match.group(0)
        if not _is_allowed_address(token):
            yield AssetFinding(
                name, _line_of(text, match.start()), AssetRule.EXTERNAL_URL, _detail(token)
            )
    for rule, pattern in _TEXT_RULES:
        for match in pattern.finditer(text):
            yield AssetFinding(name, _line_of(text, match.start()), rule, _detail(match.group(0)))


class _MarkupScanner(HTMLParser):
    """The element and attribute rules of an HTML or SVG file."""

    def __init__(self, name: str, kind: AssetKind) -> None:
        super().__init__(convert_charrefs=True)
        self._name = name
        self._kind = kind
        self._external_script_open = False
        self.findings: list[AssetFinding] = []

    def _add(self, rule: AssetRule, detail: str) -> None:
        self.findings.append(AssetFinding(self._name, self.getpos()[0], rule, _detail(detail)))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        names = {attribute for attribute, _ in attrs}
        if tag == "script":
            external = self._kind is AssetKind.HTML and "src" in names
            self._external_script_open = external
            if not external:
                self._add(AssetRule.INLINE_SCRIPT, "<script>")
        if tag == "style":
            self._add(AssetRule.INLINE_STYLE, "<style>")
        for attribute, value in attrs:
            self._check_attribute(tag, attribute, value or "")

    def _check_attribute(self, tag: str, attribute: str, value: str) -> None:
        """The rules of one attribute on its DECODED value (character references resolved).

        That is the value the browser reads; the raw text scan cannot see an address or a field
        type that is spelled with character references.
        """
        if attribute.startswith("on"):
            self._add(AssetRule.EVENT_HANDLER_ATTRIBUTE, f"<{tag} {attribute}=>")
        if attribute == "style":
            self._add(AssetRule.INLINE_STYLE, f"<{tag} style=>")
        for url in _URL_RE.finditer(_URL_NOISE_RE.sub("", value)):
            if not _is_allowed_address(url.group(0)):
                self._add(AssetRule.EXTERNAL_URL, url.group(0))
        address = _ADDRESS_NOISE_RE.sub("", value).lower()
        if address.startswith("javascript:"):
            self._add(AssetRule.INLINE_SCRIPT, f"<{tag} {attribute}=javascript:>")
        if _RELATIVE_START_RE.match(address):
            self._add(AssetRule.EXTERNAL_URL, f"<{tag} {attribute}=//>")
        if attribute == "type" and address == "password":
            self._add(AssetRule.PASSWORD_FIELD, f"<{tag} type=password>")
        if attribute == "name" and "password" in address:
            self._add(AssetRule.PASSWORD_FIELD, f"<{tag} name=password>")

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self._external_script_open = False

    def handle_data(self, data: str) -> None:
        if self._external_script_open and data.strip():
            self._add(AssetRule.INLINE_SCRIPT, "<script src=> with a body")


def asset_kind(name: str) -> AssetKind | None:
    """The kind of a bundle file by its exact suffix, or None outside the closed set."""
    return KIND_BY_SUFFIX.get(PurePosixPath(name).suffix)


def scan_asset(name: str, data: bytes) -> tuple[AssetFinding, ...]:
    """Every asset rule the file ``name`` with the bytes ``data`` breaks, in a stable order."""
    if PurePosixPath(name).suffix == SOURCE_MAP_SUFFIX:
        return (AssetFinding(name, 1, AssetRule.SOURCE_MAP, "a source-map file"),)
    kind = asset_kind(name)
    if kind is None:
        return (AssetFinding(name, 1, AssetRule.UNKNOWN_ASSET_TYPE, _detail(name)),)
    if kind is AssetKind.BINARY:
        return ()
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        return (AssetFinding(name, 1, AssetRule.NOT_UTF8, f"byte offset {error.start}"),)
    findings = set(_scan_text(name, text))
    if kind in _MARKUP_KINDS:
        scanner = _MarkupScanner(name, kind)
        scanner.feed(text)
        scanner.close()
        findings.update(scanner.findings)
    return tuple(sorted(findings))


def scan_assets(files: "Mapping[str, bytes]") -> tuple[AssetFinding, ...]:
    """``scan_asset`` over every file of a bundle, the manifest file excepted."""
    findings: list[AssetFinding] = []
    for name in sorted(files):
        if name != MANIFEST_NAME:
            findings.extend(scan_asset(name, files[name]))
    return tuple(findings)


# --- the asset manifest (assets.lock.json) ------------------------------------------------------


class AssetManifestError(ValueError):
    """The manifest, one of its rows, an allowance row or the asset tree is not what the schema
    allows."""


class Licence(enum.StrEnum):
    """The closed set of licences an asset of the bundle may carry (SPDX names; PROJECT is ours)."""

    PROJECT = "PROJECT"
    MIT = "MIT"
    APACHE_2_0 = "Apache-2.0"
    OFL_1_1 = "OFL-1.1"


class ManifestRule(enum.StrEnum):
    """The closed set of differences between the manifest and the files."""

    MISSING_FILE = "MISSING_FILE"
    EXTRA_FILE = "EXTRA_FILE"
    SIZE_MISMATCH = "SIZE_MISMATCH"
    SHA256_MISMATCH = "SHA256_MISMATCH"
    NAME_NOT_CONTENT_HASHED = "NAME_NOT_CONTENT_HASHED"


@dataclass(frozen=True, slots=True, order=True)
class ManifestFinding:
    """One difference between the manifest and the files."""

    path: str
    rule: ManifestRule
    detail: str


_PATH_RE: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9._\-]*(?:/[A-Za-z0-9][A-Za-z0-9._\-]*)*")
_SHA256_RE: Final = re.compile(r"[0-9a-f]{64}")
_HASHED_NAME_RE: Final = re.compile(
    rf"[A-Za-z0-9][A-Za-z0-9._\-]*\.(?P<digest>[0-9a-f]{{{HASH_NAME_HEX}}})\.[a-z0-9]+"
)
# The entry documents are served uncached under a fixed name; every other asset is cacheable
# ("immutable on hashed static files") and must carry its content hash in its name.
UNCACHED_SUFFIXES: Final = frozenset({".html"})
_ENTRY_KEYS: Final = ("path", "sha256", "size", "licence")
_MANIFEST_KEYS: Final = ("format", "assets")


def _check_path(path: object) -> str:
    if not isinstance(path, str) or len(path) > MAX_PATH_LENGTH or not _PATH_RE.fullmatch(path):
        raise AssetManifestError(f"asset path is not a plain relative path: {path!r}")
    if path == MANIFEST_NAME:
        raise AssetManifestError("the manifest does not list itself")
    return path


def _check_row(path: object, sha256: object, size: object, licence: object) -> None:
    name = _check_path(path)
    if not isinstance(sha256, str) or not _SHA256_RE.fullmatch(sha256):
        raise AssetManifestError(f"{name}: sha256 is not 64 lower-case hex digits")
    if type(size) is not int or size < 0:
        raise AssetManifestError(f"{name}: size is not a non-negative integer")
    if not isinstance(licence, Licence):
        raise AssetManifestError(f"{name}: licence is outside the closed set")


@dataclass(frozen=True, slots=True)
class AssetEntry:
    """One row of the manifest: a file, its sha256, its size in bytes and its licence."""

    path: str
    sha256: str
    size: int
    licence: Licence

    def __post_init__(self) -> None:
        _check_row(self.path, self.sha256, self.size, self.licence)


@dataclass(frozen=True, slots=True)
class AssetManifest:
    """``assets.lock.json``: the rows in strictly ascending path order, each path once."""

    assets: tuple[AssetEntry, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.assets, tuple):
            raise AssetManifestError("assets is not a tuple of rows")
        folded: set[str] = set()
        previous: str | None = None
        for entry in self.assets:
            if not isinstance(entry, AssetEntry):
                raise AssetManifestError("a manifest row is not an AssetEntry")
            if previous is not None and entry.path <= previous:
                raise AssetManifestError(f"{entry.path}: rows are not in ascending path order")
            if entry.path.casefold() in folded:
                raise AssetManifestError(f"{entry.path}: differs from another row only by case")
            folded.add(entry.path.casefold())
            previous = entry.path


def sha256_hex(data: bytes) -> str:
    """The lower-case hex sha256 of ``data``."""
    return hashlib.sha256(data).hexdigest()


def entry_for(path: str, data: bytes, licence: Licence) -> AssetEntry:
    """The manifest row of the file ``path`` holding ``data``."""
    return AssetEntry(path=path, sha256=sha256_hex(data), size=len(data), licence=licence)


def hashed_name(path: str, data: bytes) -> str:
    """``path`` with the first ``HASH_NAME_HEX`` hex digits of its sha256 before its suffix."""
    _check_path(path)
    pure = PurePosixPath(path)
    if not pure.suffix or not pure.stem:
        raise AssetManifestError(f"{path}: a content-hashed name needs a stem and a suffix")
    return pure.with_name(f"{pure.stem}.{sha256_hex(data)[:HASH_NAME_HEX]}{pure.suffix}").as_posix()


def is_cacheable(path: str) -> bool:
    """True for every asset except the entry documents, which keep a fixed name."""
    return PurePosixPath(path).suffix not in UNCACHED_SUFFIXES


def _embedded_digest(path: str) -> str | None:
    match = _HASHED_NAME_RE.fullmatch(PurePosixPath(path).name)
    return None if match is None else match.group("digest")


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise AssetManifestError(f"duplicate key in the manifest: {key!r}")
        result[key] = value
    return result


def _exact_keys(value: object, keys: tuple[str, ...], what: str) -> dict[str, object]:
    if not isinstance(value, dict) or tuple(value) != keys:
        raise AssetManifestError(f"{what} must be an object with exactly the keys {list(keys)}")
    return value


def _parse_entry(value: object) -> AssetEntry:
    row = _exact_keys(value, _ENTRY_KEYS, "a manifest row")
    path = _check_path(row["path"])
    sha256, size, licence = row["sha256"], row["size"], row["licence"]
    if not isinstance(sha256, str) or type(size) is not int or not isinstance(licence, str):
        raise AssetManifestError(f"{path}: sha256/licence must be strings and size an integer")
    try:
        known = Licence(licence)
    except ValueError:
        raise AssetManifestError(f"{path}: licence is outside the closed set") from None
    return AssetEntry(path=path, sha256=sha256, size=size, licence=known)


def parse_manifest(data: bytes) -> AssetManifest:
    """The validated manifest held by the bytes of ``assets.lock.json``."""
    try:
        document = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_object)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise AssetManifestError(f"the manifest is not UTF-8 JSON: {error}") from None
    top = _exact_keys(document, _MANIFEST_KEYS, "the manifest")
    if type(top["format"]) is not int or top["format"] != MANIFEST_FORMAT:
        raise AssetManifestError(f"the manifest format is not {MANIFEST_FORMAT}")
    rows = top["assets"]
    if not isinstance(rows, list):
        raise AssetManifestError("assets must be a list of rows")
    return AssetManifest(assets=tuple(_parse_entry(row) for row in rows))


def render_manifest(manifest: AssetManifest) -> bytes:
    """The canonical bytes of the manifest; ``parse_manifest`` reads them back unchanged."""
    document = {
        "format": MANIFEST_FORMAT,
        "assets": [
            {
                "path": entry.path,
                "sha256": entry.sha256,
                "size": entry.size,
                "licence": entry.licence.value,
            }
            for entry in manifest.assets
        ],
    }
    return (json.dumps(document, indent=2, ensure_ascii=True) + "\n").encode("utf-8")


def verify_manifest(
    root_files: "Mapping[str, bytes]", manifest: AssetManifest
) -> tuple[ManifestFinding, ...]:
    """Every difference between the files under the static root and the manifest.

    ``root_files`` maps each file's POSIX path relative to the static root to its bytes; the
    manifest file itself is not a row and is ignored. An empty result means the manifest equals
    the files exactly and every cacheable asset carries its content hash in its name.
    """
    files = {path: data for path, data in root_files.items() if path != MANIFEST_NAME}
    findings: list[ManifestFinding] = []

    def add(path: str, rule: ManifestRule, detail: str) -> None:
        findings.append(ManifestFinding(path, rule, detail))

    listed: set[str] = set()
    for entry in manifest.assets:
        listed.add(entry.path)
        _verify_entry(entry, files.get(entry.path), add)
    for path in files:
        if path not in listed:
            add(path, ManifestRule.EXTRA_FILE, "a file the manifest does not list")
    return tuple(sorted(findings))


def _verify_entry(
    entry: AssetEntry, data: bytes | None, add: "Callable[[str, ManifestRule, str], None]"
) -> None:
    if data is None:
        add(entry.path, ManifestRule.MISSING_FILE, "a manifest row without its file")
    else:
        if len(data) != entry.size:
            add(entry.path, ManifestRule.SIZE_MISMATCH, f"file {len(data)}, manifest {entry.size}")
        actual = sha256_hex(data)
        if actual != entry.sha256:
            add(entry.path, ManifestRule.SHA256_MISMATCH, f"file {actual}")
    if is_cacheable(entry.path) and _embedded_digest(entry.path) != entry.sha256[:HASH_NAME_HEX]:
        add(
            entry.path,
            ManifestRule.NAME_NOT_CONTENT_HASHED,
            f"the name must embed {entry.sha256[:HASH_NAME_HEX]}",
        )


def load_tree(root: "Path") -> dict[str, bytes]:
    """The bytes of every regular file under ``root``, keyed by its relative POSIX path.

    A symbolic link is refused: the manifest pins files, not what a link points at.
    """
    files: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise AssetManifestError(f"a symbolic link in the asset tree: {path.name}")
        if path.is_file():
            files[path.relative_to(root).as_posix()] = path.read_bytes()
    return files


# --- reviewed findings of third-party files ------------------------------------------------------

# The only rules a reviewed third-party file may break (module docstring). Dynamic code (the CSP
# has no unsafe-eval), inline markup content, password fields, source maps, demo data, non-UTF-8
# text and unknown file types have no allowance in any file.
ALLOWABLE_RULES: Final = frozenset({AssetRule.EXTERNAL_URL, AssetRule.UNSAFE_HTML_SINK})


class AllowanceRule(enum.StrEnum):
    """Why an allowance row covers nothing; each such row is a finding of its own."""

    STALE_ALLOWANCE = "STALE_ALLOWANCE"
    NOT_THIRD_PARTY = "NOT_THIRD_PARTY"


def _check_allowance_fields(
    path: object, digest: object, line: object, rule: object, detail: object, reason: object
) -> None:
    name = _check_path(path)
    if not isinstance(digest, str) or not _SHA256_RE.fullmatch(digest):
        raise AssetManifestError(f"{name}: the allowance sha256 is not 64 lower-case hex digits")
    if type(line) is not int or line < 1:
        raise AssetManifestError(f"{name}: the allowance line is not a positive integer")
    if not isinstance(rule, AssetRule) or rule not in ALLOWABLE_RULES:
        raise AssetManifestError(f"{name}: no allowance exists for the rule {rule!r}")
    if not isinstance(detail, str) or not detail or detail != _detail(detail):
        raise AssetManifestError(f"{name}: the allowance detail is not the detail of a finding")
    if not isinstance(reason, str) or not reason.strip():
        raise AssetManifestError(f"{name}: an allowance names why its finding is harmless")


@dataclass(frozen=True, slots=True, order=True)
class AssetAllowance:
    """One reviewed finding of one exact third-party file (a vendor chunk or a licence notice).

    The row covers the finding with exactly its ``line``, ``rule`` and ``detail`` in the file
    ``path`` while that file's bytes have the sha256 ``sha256``; ``reason`` says why the finding is
    harmless there. A finding is reported once per line and detail, so one row covers every
    occurrence of its detail on that line of those exact bytes.
    """

    path: str
    sha256: str
    line: int
    rule: AssetRule
    detail: str
    reason: str

    def __post_init__(self) -> None:
        _check_allowance_fields(
            self.path, self.sha256, self.line, self.rule, self.detail, self.reason
        )


@dataclass(frozen=True, slots=True, order=True)
class AllowanceFinding:
    """An allowance row that covers no finding, and why."""

    allowance: AssetAllowance
    rule: AllowanceRule


# The reviewed rows. Empty until the first vendor chunk or notice file exists; a row is added
# only in a reviewed commit together with the exact file it names.
THIRD_PARTY_ALLOWANCES: Final[tuple[AssetAllowance, ...]] = ()


def _check_allowance_table(allowances: object) -> None:
    if not isinstance(allowances, tuple):
        raise AssetManifestError("the allowances are not a tuple of rows")
    previous: tuple[str, str, int, str, str] | None = None
    for row in allowances:
        if not isinstance(row, AssetAllowance):
            raise AssetManifestError("an allowance row is not an AssetAllowance")
        key = (row.path, row.sha256, row.line, row.rule.value, row.detail)
        if previous is not None and key <= previous:
            raise AssetManifestError(f"{row.path}: allowance rows are not ascending, each once")
        previous = key


def _allowance_problem(
    row: AssetAllowance,
    root_files: "Mapping[str, bytes]",
    licences: "Mapping[str, Licence]",
    present: set[tuple[str, int, AssetRule, str]],
) -> AllowanceRule | None:
    data = root_files.get(row.path)
    if data is None or sha256_hex(data) != row.sha256:
        return AllowanceRule.STALE_ALLOWANCE
    if licences.get(row.path, Licence.PROJECT) is Licence.PROJECT:
        return AllowanceRule.NOT_THIRD_PARTY
    key = (row.path, row.line, row.rule, row.detail)
    return None if key in present else AllowanceRule.STALE_ALLOWANCE


def apply_allowances(
    findings: tuple[AssetFinding, ...],
    root_files: "Mapping[str, bytes]",
    manifest: AssetManifest,
    allowances: tuple[AssetAllowance, ...],
) -> tuple[tuple[AssetFinding, ...], tuple[AllowanceFinding, ...]]:
    """The findings that no allowance covers, and every allowance row that covers nothing.

    ``findings`` are the findings of ``root_files`` (``scan_assets``). A row covers the finding
    with its exact path, line, rule and detail only while the file's bytes still have the row's
    sha256 and ``manifest`` lists the path under a third-party licence. A row that covers nothing
    is reported: ``STALE_ALLOWANCE`` for changed or removed bytes or a finding that no longer
    occurs, ``NOT_THIRD_PARTY`` for a ``PROJECT`` file or a file the manifest does not list.
    """
    _check_allowance_table(allowances)
    licences = {entry.path: entry.licence for entry in manifest.assets}
    present = {(finding.name, finding.line, finding.rule, finding.detail) for finding in findings}
    covered: set[tuple[str, int, AssetRule, str]] = set()
    problems: list[AllowanceFinding] = []
    for row in allowances:
        problem = _allowance_problem(row, root_files, licences, present)
        if problem is None:
            covered.add((row.path, row.line, row.rule, row.detail))
        else:
            problems.append(AllowanceFinding(row, problem))
    remaining = tuple(
        finding
        for finding in findings
        if (finding.name, finding.line, finding.rule, finding.detail) not in covered
    )
    return remaining, tuple(sorted(problems))
