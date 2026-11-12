"""FN15 byte-store sweep: synthetic canaries planted in real SQLite, journal and bundle bytes.

Every plant is produced here with the standard library, the way a real producer would write it,
and the detector is judged on the bytes of the real file. No real secret is used.
"""

import ast
import base64
import dataclasses
import json
import re
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing
from pathlib import Path
from typing import Any, Self, cast
from urllib.parse import quote

import pytest

from tests.conftest import PROJECT_ROOT
from tests.security import test_secret_sinks as sinks
from trader.obs import byte_sweep
from trader.obs.byte_sweep import (
    BYTES_LABEL,
    CanaryForm,
    CanaryNeedles,
    SweepEncoding,
    SweepError,
    SweepErrorReason,
    SweepFinding,
    SweepResult,
    sweep_bytes,
    sweep_file,
    sweep_tree,
)

VALUES = tuple(value for _, value in sinks.CANARIES)
E = SweepEncoding

# What each canary decodes to, written out by hand from the constants of test_secret_sinks.
_RAW = bytes([255]) * 32
_RSA_BODY = bytes(range(256)) * 4 + bytes(range(167))
_ESCAPED_RSA_PEM = sinks._RSA_PEM.replace("\n", "\\n")
DECODED: dict[str, dict[CanaryForm, bytes]] = {
    sinks._B64: {CanaryForm.BASE64_DECODED: _RAW},
    sinks._B64URL: {CanaryForm.BASE64_DECODED: _RAW},
    sinks._HEX: {
        CanaryForm.HEX_DECODED: bytes(range(32)),
        CanaryForm.BASE64_DECODED: base64.b64decode(sinks._HEX),
    },
    # "Ab" * 32 is hex text as well as base64 text.
    sinks._KEY_ID: {
        CanaryForm.HEX_DECODED: bytes([0xAB]) * 32,
        CanaryForm.BASE64_DECODED: base64.b64decode(sinks._KEY_ID),
    },
    sinks._GITHUB: {CanaryForm.BASE64_DECODED: base64.urlsafe_b64decode(sinks._GITHUB)},
    sinks._SK: {CanaryForm.BASE64_DECODED: base64.urlsafe_b64decode(sinks._SK + "=")},
    sinks._WIREGUARD: {CanaryForm.BASE64_DECODED: bytes([7]) * 32},
    sinks._PEM: {CanaryForm.PEM_DECODED: _RAW},
    sinks._RSA_PEM: {CanaryForm.PEM_DECODED: _RSA_BODY},
    sinks._PKCS8_PEM: {CanaryForm.PEM_DECODED: _RSA_BODY},
    _ESCAPED_RSA_PEM: {CanaryForm.PEM_DECODED: _RSA_BODY},
    sinks._SSH: {CanaryForm.PEM_DECODED: _RAW},
}
TEXT_ENCODINGS = frozenset({E.UTF8, E.UTF16_LE, E.UTF16_BE, E.JSON_ESCAPED})
_NEIGHBOUR = bytes([255]) * 5


def _in_larger_base64(
    raw: bytes, shift: int, encode: Callable[[bytes], bytes]
) -> tuple[bytes, int]:
    """Encode all-ones bytes + raw + all-ones bytes; raw starts at byte 3 + shift."""
    before = _NEIGHBOUR[: 3 + shift]
    # The first character that holds only bits of raw: ceil(8 * len(before) / 6).
    return encode(before + raw + _NEIGHBOUR), -(-8 * len(before) // 6)


def _json_string_body(raw: bytes) -> tuple[bytes, int]:
    """The note of a real JSON-lines record, as it stands between its quotes."""
    line = json.dumps({"note": raw.decode("utf-8")})
    start = len('{"note": "')
    assert line[start - 1] == '"'
    assert line.endswith('"}')
    return line[start:-2].encode("ascii"), 0


def _lower_percent(raw: bytes) -> bytes:
    return re.sub(r"%[0-9A-F]{2}", lambda found: found.group().lower(), quote(raw, safe="")).encode(
        "ascii"
    )


# encoding -> (plant, offset of the needle inside the plant), by an independent producer.
PRODUCERS: dict[SweepEncoding, Callable[[bytes], tuple[bytes, int]]] = {
    E.RAW: lambda raw: (raw, 0),
    E.UTF8: lambda raw: (raw, 0),
    E.UTF16_LE: lambda raw: (raw.decode("utf-8").encode("utf-16-le"), 0),
    E.UTF16_BE: lambda raw: (raw.decode("utf-8").encode("utf-16-be"), 0),
    E.HEX_LOWER: lambda raw: (raw.hex().encode("ascii"), 0),
    E.HEX_UPPER: lambda raw: (raw.hex().upper().encode("ascii"), 0),
    E.BASE64_PADDED: lambda raw: (base64.standard_b64encode(raw), 0),
    E.BASE64_UNPADDED: lambda raw: (base64.standard_b64encode(raw).rstrip(b"="), 0),
    E.BASE64_ALIGN0: lambda raw: _in_larger_base64(raw, 0, base64.standard_b64encode),
    E.BASE64_ALIGN1: lambda raw: _in_larger_base64(raw, 1, base64.standard_b64encode),
    E.BASE64_ALIGN2: lambda raw: _in_larger_base64(raw, 2, base64.standard_b64encode),
    E.BASE64URL_PADDED: lambda raw: (base64.urlsafe_b64encode(raw), 0),
    E.BASE64URL_UNPADDED: lambda raw: (base64.urlsafe_b64encode(raw).rstrip(b"="), 0),
    E.BASE64URL_ALIGN0: lambda raw: _in_larger_base64(raw, 0, base64.urlsafe_b64encode),
    E.BASE64URL_ALIGN1: lambda raw: _in_larger_base64(raw, 1, base64.urlsafe_b64encode),
    E.BASE64URL_ALIGN2: lambda raw: _in_larger_base64(raw, 2, base64.urlsafe_b64encode),
    E.PERCENT_UPPER: lambda raw: (quote(raw, safe="").encode("ascii"), 0),
    E.PERCENT_LOWER: lambda raw: (_lower_percent(raw), 0),
    E.JSON_ESCAPED: _json_string_body,
}


@dataclasses.dataclass(frozen=True)
class Plant:
    form: CanaryForm
    encoding: SweepEncoding
    data: bytes
    offset: int

    @property
    def text(self) -> str | None:
        """The plant as text when it is printable ASCII, else None."""
        if all(32 <= byte < 127 for byte in self.data):
            return self.data.decode("ascii")
        return None


def _form_bytes(value: str) -> dict[CanaryForm, bytes]:
    return {CanaryForm.VALUE: value.encode("utf-8"), **DECODED.get(value, {})}


def _plants(value: str) -> list[Plant]:
    plants = []
    for form, raw in _form_bytes(value).items():
        for encoding, produce in PRODUCERS.items():
            # The canaries are text: the value has no RAW label, decoded bytes no text labels.
            if encoding is E.RAW if form is CanaryForm.VALUE else encoding in TEXT_ENCODINGS:
                continue
            data, offset = produce(raw)
            # A JSON body equal to the UTF-8 bytes is the UTF-8 needle: no second label.
            if encoding is E.JSON_ESCAPED and data == raw:
                continue
            plants.append(Plant(form, encoding, data, offset))
    return plants


def _occurrences(haystack: bytes, needle: bytes) -> list[int]:
    found = []
    position = haystack.find(needle)
    while position != -1:
        found.append(position)
        position = haystack.find(needle, position + 1)
    return found


def _rows(result: SweepResult) -> set[tuple[int, CanaryForm, SweepEncoding, str, int]]:
    return {(f.canary, f.form, f.encoding, f.path, f.offset) for f in result.findings}


def _assert_found(
    result: SweepResult, canary: int, plant: Plant, path: Path | str, stored: bytes, least: int = 1
) -> None:
    """Every place the plant really is in the stored bytes has its labelled finding."""
    places = _occurrences(stored, plant.data)
    assert len(places) >= least, (plant.form, plant.encoding)
    rows = _rows(result)
    for place in places:
        expected = (canary, plant.form, plant.encoding, str(path), place + plant.offset)
        assert expected in rows, expected


def _database(path: Path, *, pragma: str = "") -> sqlite3.Connection:
    connection = sqlite3.connect(path, isolation_level=None)
    try:
        # One 64 KiB page holds each row whole: no overflow page cuts a plant.
        connection.execute("PRAGMA page_size = 65536")
        if pragma:
            connection.execute(pragma)
        connection.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY, note TEXT, body BLOB)")
    except BaseException:
        connection.close()
        raise
    return connection


def _insert(connection: sqlite3.Connection, plants: list[Plant]) -> None:
    connection.execute("BEGIN")
    for plant in plants:
        connection.execute("INSERT INTO notes (body) VALUES (?)", (plant.data,))
        if plant.text is not None:
            connection.execute("INSERT INTO notes (note) VALUES (?)", (plant.text,))
    connection.execute("COMMIT")


def _journal_lines(value: str, plants: list[Plant]) -> Iterator[tuple[list[Plant], bytes]]:
    """One JSON line per note: the canary itself, then every plant that is text.

    Each note is serialized by ``json.dumps`` as a real journal writer would; the plants expected
    for a line are those whose bytes are the note as it stands between its quotes (the
    JSON_ESCAPED plant when escaping changed it). A note with no expected plant fails the test.
    """
    notes = [value, *(plant.data.decode("utf-8") for plant in plants if plant.text is not None)]
    for number, note in enumerate(notes):
        line = json.dumps({"seq": number, "kind": "NOTE", "note": note})
        assert json.loads(line)["note"] == note
        body = json.dumps(note)[1:-1].encode("ascii")
        expected = [plant for plant in plants if plant.data == body and plant.offset == 0]
        assert expected, (number, len(note))
        yield expected, line.encode("ascii") + b"\n"


def _check_journal(needles: CanaryNeedles, index: int, plants: list[Plant], journal: Path) -> None:
    lines = list(_journal_lines(VALUES[index], plants))
    journal.write_bytes(b"".join(line for _, line in lines))
    stored = journal.read_bytes()
    result = sweep_file(needles, journal, chunk_size=512)
    assert result.errors == ()
    for expected, _ in lines:
        for plant in expected:
            _assert_found(result, index, plant, journal, stored)
    # The line holding the canary itself is found as the value, PEM blocks included: by its
    # JSON body when escaping changed it, else by its UTF-8 bytes.
    assert {(plant.form, plant.encoding) for plant in lines[0][0]} & {
        (CanaryForm.VALUE, E.JSON_ESCAPED),
        (CanaryForm.VALUE, E.UTF8),
    }


def test_label_set_of_every_canary_is_the_documented_closed_set() -> None:
    needles = CanaryNeedles(VALUES)
    assert needles.canary_count == len(VALUES) == 19
    assert set(DECODED) <= set(VALUES)
    for index, value in enumerate(VALUES):
        expected = {(plant.form, plant.encoding) for plant in _plants(value)}
        assert needles.labels(index) == expected, index
        forms = {form for form, _ in expected}
        assert forms == {CanaryForm.VALUE, *DECODED.get(value, {})}
    assert len(SweepEncoding) == len(PRODUCERS) == 19
    # JSON_ESCAPED is a label exactly of the canaries that JSON escaping changes: the PEM blocks
    # (real line breaks, or backslashes in the escaped copy) and the OpenSSH key.
    escaped = {
        index
        for index in range(len(VALUES))
        if (CanaryForm.VALUE, E.JSON_ESCAPED) in needles.labels(index)
    }
    assert escaped == {
        index for index, value in enumerate(VALUES) if json.dumps(value)[1:-1] != value
    }
    assert {VALUES[index] for index in escaped} == {
        sinks._PEM,
        sinks._RSA_PEM,
        sinks._PKCS8_PEM,
        _ESCAPED_RSA_PEM,
        sinks._SSH,
    }


@pytest.mark.parametrize("index", range(len(VALUES)))
def test_every_encoding_of_a_canary_is_found_in_real_stores(index: int, tmp_path: Path) -> None:
    needles = CanaryNeedles(VALUES)
    plants = _plants(VALUES[index])
    with_text = [plant for plant in plants if plant.text is not None]
    assert with_text

    # A rollback-journal database: BLOB and TEXT cells in the main file.
    main = tmp_path / "core.db"
    with closing(_database(main)) as connection:
        _insert(connection, plants)
    stored = main.read_bytes()
    result = sweep_file(needles, main, chunk_size=1 << 16)
    assert result.errors == ()
    assert (result.files_swept, result.bytes_swept) == (1, len(stored))
    for plant in plants:
        _assert_found(result, index, plant, main, stored, 2 if plant.text is not None else 1)

    # A WAL database with the writer still connected: the rows are in the sidecar only.
    wal_dir = tmp_path / "wal"
    wal_dir.mkdir()
    wal_db = wal_dir / "market.db"
    with closing(_database(wal_db, pragma="PRAGMA journal_mode = WAL")) as connection:
        connection.execute("PRAGMA wal_autocheckpoint = 0")
        _insert(connection, plants)
        sidecar = wal_dir / "market.db-wal"
        stored = sidecar.read_bytes()
        in_main = wal_db.read_bytes()
        result = sweep_tree(needles, wal_dir, chunk_size=1 << 16)
    assert result.errors == ()
    assert result.files_swept == 3
    for plant in plants:
        assert plant.data not in in_main
        _assert_found(result, index, plant, sidecar, stored, 2 if plant.text is not None else 1)

    # UTF-16 databases keep the TEXT value itself in UTF-16.
    for codec, encoding in (("UTF-16le", E.UTF16_LE), ("UTF-16be", E.UTF16_BE)):
        wide = tmp_path / f"{encoding.value}.db"
        with closing(_database(wide, pragma=f"PRAGMA encoding = '{codec}'")) as connection:
            connection.execute("INSERT INTO notes (note) VALUES (?)", (VALUES[index],))
        plant = next(p for p in plants if p.encoding is encoding)
        _assert_found(sweep_file(needles, wide), index, plant, wide, wide.read_bytes())

    # A JSON-lines journal: the canary itself and every text plant, each as json.dumps wrote it.
    _check_journal(needles, index, plants, tmp_path / "journal.jsonl")

    # A nested bundle: every plant, binary ones included, in a file two directories down.
    bundle = tmp_path / "bundle"
    deep = bundle / "layer1" / "data"
    deep.mkdir(parents=True)
    (bundle / "manifest.json").write_text('{"schema": 1, "layers": ["layer1"]}', encoding="utf-8")
    blob = deep / "state.bin"
    blob.write_bytes(b"".join(b"\x00\x01head" + plant.data + b"tail\x02" for plant in plants))
    stored = blob.read_bytes()
    result = sweep_tree(needles, bundle, chunk_size=1024)
    assert result.errors == ()
    assert result.files_swept == 2
    for plant in plants:
        _assert_found(result, index, plant, blob, stored)
    assert {finding.path for finding in result.findings} == {str(blob)}


def test_a_bytes_canary_is_swept_as_raw_bytes_without_text_encodings() -> None:
    needles = CanaryNeedles([bytes(range(200, 232))])
    labels = needles.labels(0)
    assert {form for form, _ in labels} == {CanaryForm.VALUE}
    assert {encoding for _, encoding in labels} == set(SweepEncoding) - TEXT_ENCODINGS
    data = b"\x00" * 7 + bytes(range(200, 232)) + b"\x00"
    assert _rows(sweep_bytes(needles, data)) == {
        (0, CanaryForm.VALUE, E.RAW, BYTES_LABEL, 7),
    }


def test_one_plain_plant_gives_exactly_one_finding() -> None:
    needles = CanaryNeedles(["canary value #1!"])
    result = sweep_bytes(needles, b"xx" + b"canary value #1!" + b"yy", label="frame")
    assert result.findings == (SweepFinding(0, CanaryForm.VALUE, E.UTF8, "frame", 2),)
    assert (result.errors, result.files_swept, result.bytes_swept) == ((), 0, 20)
    assert not result.clean


def test_a_multi_line_or_non_ascii_text_canary_is_found_in_a_json_journal() -> None:
    """Review measurement: these values in a json.dumps record gave zero findings before."""
    unicode_value = "caf\u00e9 r\u00e9sum\u00e9 key\nsecond line"
    values = [sinks._RSA_PEM, sinks._PKCS8_PEM, unicode_value]
    needles = CanaryNeedles(values)
    for index, value in enumerate(values):
        record = json.dumps({"note": value}).encode("ascii")
        assert value.encode("utf-8") not in record
        result = sweep_bytes(needles, record)
        assert _rows(result) == {
            (index, CanaryForm.VALUE, E.JSON_ESCAPED, BYTES_LABEL, len('{"note": "'))
        }, index


CONTROL_VALUE = sinks._PEM


@pytest.mark.parametrize("encoding", list(SweepEncoding))
def test_mutant_without_one_encoding_misses_its_plant(
    encoding: SweepEncoding, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lesson 81/46: removing an encoder from the needle set turns its positive check RED."""
    plant = next(p for p in _plants(CONTROL_VALUE) if p.encoding is encoding)
    stored = b"\x07filler\x00" + plant.data + b"\x00end"
    _assert_found(
        sweep_bytes(CanaryNeedles([CONTROL_VALUE]), stored), 0, plant, BYTES_LABEL, stored
    )

    kept = {
        label: encoder for label, encoder in byte_sweep._ENCODERS.items() if label is not encoding
    }
    assert len(kept) == len(byte_sweep._ENCODERS) - 1
    monkeypatch.setattr(byte_sweep, "_ENCODERS", kept)
    mutant = sweep_bytes(CanaryNeedles([CONTROL_VALUE]), stored)
    with pytest.raises(AssertionError):
        _assert_found(mutant, 0, plant, BYTES_LABEL, stored)
    assert all(finding.encoding is not encoding for finding in mutant.findings)


@pytest.mark.parametrize(
    ("form", "value"),
    [
        (CanaryForm.HEX_DECODED, sinks._HEX),
        (CanaryForm.BASE64_DECODED, sinks._WIREGUARD),
        (CanaryForm.PEM_DECODED, sinks._SSH),
    ],
)
def test_mutant_without_one_decoder_misses_the_decoded_bytes(
    form: CanaryForm, value: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    plant = next(p for p in _plants(value) if p.form is form and p.encoding is E.HEX_UPPER)
    stored = b"key=" + plant.data + b";"
    _assert_found(sweep_bytes(CanaryNeedles([value]), stored), 0, plant, BYTES_LABEL, stored)

    kept = {label: decoder for label, decoder in byte_sweep._DECODERS.items() if label is not form}
    monkeypatch.setattr(byte_sweep, "_DECODERS", kept)
    mutant = sweep_bytes(CanaryNeedles([value]), stored)
    with pytest.raises(AssertionError):
        _assert_found(mutant, 0, plant, BYTES_LABEL, stored)


def test_a_needle_across_a_chunk_boundary_is_found_once(tmp_path: Path) -> None:
    long_value = "long-canary " + "0123456789" * 5
    short_value = "short #1"
    needles = CanaryNeedles([long_value, short_value])
    long_bytes = long_value.encode("utf-8")
    path = tmp_path / "journal.bin"
    chunk = 64
    whole = sweep_bytes(needles, b"")
    # Every start from fully inside chunk 1 to fully inside chunk 2, each cut point included.
    for start in range(chunk - len(long_bytes) - 2, chunk + 3):
        data = bytearray(b"." * (3 * chunk))
        data[start : start + len(long_bytes)] = long_bytes
        if start > chunk:
            # The short needle lies wholly in the bytes carried over to the next read.
            data[chunk - 9 : chunk - 1] = short_value.encode("utf-8")
        path.write_bytes(bytes(data))
        whole = sweep_bytes(needles, bytes(data), label=str(path))
        chunked = sweep_file(needles, path, chunk_size=chunk)
        assert chunked.findings == whole.findings, start
        assert [f for f in chunked.findings if f.canary == 0] == [
            SweepFinding(0, CanaryForm.VALUE, E.UTF8, str(path), start)
        ], start
        assert sum(f.canary == 1 and f.encoding is E.UTF8 for f in chunked.findings) == (
            start > chunk
        ), start
        assert chunked.bytes_swept == 3 * chunk
    # One byte per read still finds it.
    assert sweep_file(needles, path, chunk_size=1).findings == whole.findings


def test_mutant_without_the_chunk_overlap_misses_a_needle_on_the_boundary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    needles = CanaryNeedles(["canary value #1!"])
    path = tmp_path / "journal.bin"
    path.write_bytes(b"." * 60 + b"canary value #1!" + b"." * 60)
    expected = (SweepFinding(0, CanaryForm.VALUE, E.UTF8, str(path), 60),)
    assert sweep_file(needles, path, chunk_size=64).findings == expected
    monkeypatch.setattr(byte_sweep, "_carry_length", lambda _length: 0)
    assert sweep_file(needles, path, chunk_size=64).findings == ()


def test_a_clean_store_has_no_finding_and_no_error(tmp_path: Path) -> None:
    needles = CanaryNeedles(VALUES)
    store = tmp_path / "store"
    (store / "bundle" / "layer1").mkdir(parents=True)
    with closing(_database(store / "core.db")) as connection:
        connection.execute("BEGIN")
        for number in range(50):
            connection.execute(
                "INSERT INTO notes (note, body) VALUES (?, ?)",
                (f"order {number} FILLED at 101.25", bytes([number]) * 24),
            )
        connection.execute("COMMIT")
    (store / "journal.jsonl").write_text(
        "".join(json.dumps({"seq": n, "kind": "HEARTBEAT"}) + "\n" for n in range(100)),
        encoding="utf-8",
    )
    (store / "bundle" / "layer1" / "state.bin").write_bytes(
        bytes((n * 7 + 3) % 251 for n in range(4096))
    )
    sizes = [path.stat().st_size for path in store.rglob("*") if path.is_file()]
    result = sweep_tree(needles, store, chunk_size=4096)
    assert result == SweepResult((), (), 3, sum(sizes), truncated=False)
    assert result.clean
    # The same tree with one planted canary is not clean: the clean verdict is not vacuous.
    (store / "bundle" / "layer1" / "state.bin").write_bytes(VALUES[0].encode("utf-16-be"))
    dirty = sweep_tree(needles, store, chunk_size=4096)
    assert not dirty.clean
    assert (0, CanaryForm.VALUE, E.UTF16_BE) in {
        (f.canary, f.form, f.encoding) for f in dirty.findings
    }


def test_an_empty_tree_is_clean_but_reports_zero_files(tmp_path: Path) -> None:
    result = sweep_tree(CanaryNeedles(VALUES), tmp_path)
    assert result == SweepResult((), (), 0, 0, truncated=False)


def test_a_missing_or_wrong_kind_of_path_is_an_error_never_clean(tmp_path: Path) -> None:
    needles = CanaryNeedles(VALUES)
    missing = tmp_path / "absent.db"
    a_file = tmp_path / "file.bin"
    a_file.write_bytes(b"data")
    cases = (
        (sweep_file(needles, missing), missing, SweepErrorReason.MISSING),
        (sweep_tree(needles, missing), missing, SweepErrorReason.MISSING),
        (sweep_file(needles, tmp_path), tmp_path, SweepErrorReason.NOT_REGULAR_FILE),
        (sweep_tree(needles, a_file), a_file, SweepErrorReason.NOT_A_DIRECTORY),
        (sweep_file(needles, "bad\x00name"), "bad\x00name", SweepErrorReason.UNREADABLE),
    )
    for result, path, reason in cases:
        assert result == SweepResult((), (SweepError(str(path), reason),), 0, 0, truncated=False)
        assert not result.clean


class _FailingHandle:
    """A binary file that serves its first read and then fails like a broken disk."""

    def __init__(self, first: bytes) -> None:
        self._reads = [first]

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_exc: object) -> None:
        return None

    def read(self, _size: int) -> bytes:
        if self._reads:
            return self._reads.pop()
        raise OSError(5, "Input/output error: " + VALUES[0])


def test_an_unreadable_file_is_an_error_and_keeps_what_was_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    needles = CanaryNeedles(VALUES)
    locked = tmp_path / "tree" / "locked.db"
    locked.parent.mkdir()
    locked.write_bytes(b"x" * 32)
    opened: list[tuple[str, str]] = []

    def refuse(path: Path, mode: str) -> object:
        opened.append((str(path), mode))
        raise PermissionError(13, "Permission denied: " + VALUES[0])

    monkeypatch.setattr(Path, "open", refuse)
    expected = SweepResult(
        (), (SweepError(str(locked), SweepErrorReason.UNREADABLE),), 0, 0, truncated=False
    )
    assert sweep_file(needles, locked) == expected
    assert sweep_tree(needles, locked.parent) == expected
    assert opened == [(str(locked), "rb")] * 2
    assert VALUES[0] not in repr(expected)

    first = b"ab" + VALUES[0].encode("utf-8")
    monkeypatch.setattr(Path, "open", lambda _path, _mode: _FailingHandle(first))
    partial = sweep_file(needles, locked)
    assert partial.errors == (SweepError(str(locked), SweepErrorReason.UNREADABLE),)
    assert (0, CanaryForm.VALUE, E.UTF8, str(locked), 2) in _rows(partial)
    assert (partial.files_swept, partial.bytes_swept) == (0, len(first))
    assert not partial.clean
    assert VALUES[0] not in repr(partial)


def test_findings_are_capped_and_a_cut_sweep_is_not_clean(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    needles = CanaryNeedles(["canary value #1!"])
    data = b"canary value #1!|" * 10
    assert len(sweep_bytes(needles, data).findings) == 10
    monkeypatch.setattr(byte_sweep, "MAX_FINDINGS", 4)
    cut = sweep_bytes(needles, data)
    assert (len(cut.findings), cut.truncated, cut.clean) == (4, True, False)
    for name in ("a.bin", "b.bin", "c.bin"):
        (tmp_path / name).write_bytes(b"canary value #1!|" * 3)
    tree = sweep_tree(needles, tmp_path)
    assert (len(tree.findings), tree.truncated, tree.files_swept) == (4, True, 2)
    assert [Path(f.path).name for f in tree.findings] == ["a.bin"] * 3 + ["b.bin"]


def test_no_record_or_error_text_holds_canary_bytes(tmp_path: Path) -> None:
    needles = CanaryNeedles(VALUES)
    blob = tmp_path / "state.bin"
    plants = [plant for value in VALUES for plant in _plants(value)]
    blob.write_bytes(b"\n".join(plant.data for plant in plants))
    result = sweep_tree(needles, tmp_path)
    assert not result.truncated
    assert len(result.findings) >= len(plants)
    shown = "\n".join(
        [repr(result), str(result), repr(needles), str(needles), *map(repr, result.findings)]
    )
    assert re.fullmatch(r"CanaryNeedles\(canaries=19, needles=\d+\)", repr(needles))
    for plant in plants:
        if plant.text is not None:
            assert plant.text not in shown
    for value in VALUES:
        assert value not in shown
    assert [field.name for field in dataclasses.fields(SweepFinding)] == [
        "canary",
        "form",
        "encoding",
        "path",
        "offset",
    ]
    assert not hasattr(needles, "__dict__")


@pytest.mark.parametrize(
    ("canaries", "error", "message"),
    [
        (["short"], ValueError, "a canary must be at least MIN_CANARY_BYTES bytes long"),
        ([b"1234567"], ValueError, "a canary must be at least MIN_CANARY_BYTES bytes long"),
        ([bytearray(b"0123456789abcdef")], TypeError, "a canary must be a native str or bytes"),
        ([12345678], TypeError, "a canary must be a native str or bytes"),
        (
            "one-value-not-a-list",
            TypeError,
            "canaries must be an iterable of values, not one value",
        ),
        ([], ValueError, "at least one canary is required"),
        (["lone surrogate \ud800 x"], ValueError, "a text canary must be encodable as UTF-8"),
    ],
)
def test_a_bad_canary_is_refused_without_echo(
    canaries: object, error: type[Exception], message: str
) -> None:
    with pytest.raises(error) as caught:
        CanaryNeedles(cast("Any", canaries))
    assert str(caught.value) == message


def test_bad_arguments_are_refused(tmp_path: Path) -> None:
    needles = CanaryNeedles(VALUES)
    with pytest.raises(TypeError, match="needles must be a CanaryNeedles"):
        sweep_bytes(cast("Any", VALUES), b"data")
    with pytest.raises(TypeError, match="data must be native bytes"):
        sweep_bytes(needles, cast("Any", "text"))
    with pytest.raises(TypeError, match="path must be a str"):
        sweep_file(needles, cast("Any", b"bytes-path"))
    for bad in (0, -1, True, 1.5, byte_sweep.MAX_CHUNK_BYTES + 1):
        with pytest.raises(ValueError, match="chunk_size must be"):
            sweep_file(needles, tmp_path / "x", chunk_size=cast("Any", bad))
        with pytest.raises(ValueError, match="chunk_size must be"):
            sweep_tree(needles, tmp_path, chunk_size=cast("Any", bad))
    with pytest.raises(ValueError, match="registered index"):
        needles.labels(len(VALUES))
    with pytest.raises(ValueError, match="non-negative"):
        SweepFinding(0, CanaryForm.VALUE, E.UTF8, "p", -1)
    with pytest.raises(ValueError, match="closed labels"):
        SweepFinding(0, cast("Any", "VALUE"), E.UTF8, "p", 0)


def test_module_is_stdlib_only_and_opens_files_read_only() -> None:
    path = PROJECT_ROOT / "src" / "trader" / "obs" / "byte_sweep.py"
    tree = ast.parse(path.read_bytes(), filename=str(path))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            assert node.module is not None
            imported.add(node.module.split(".", 1)[0])
    assert imported == {
        "base64",
        "binascii",
        "json",
        "os",
        "re",
        "stat",
        "collections",
        "dataclasses",
        "enum",
        "typing",
        "pathlib",
    }
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
    names = {node.func.id for node in calls if isinstance(node.func, ast.Name)}
    attributes = {node.func.attr for node in calls if isinstance(node.func, ast.Attribute)}
    assert not names & {"print", "eval", "exec", "__import__", "compile", "input"}
    written = {"write", "write_text", "write_bytes", "remove", "unlink", "rename", "writelines"}
    assert not attributes & (
        written | {"mkdir", "makedirs", "rmdir", "chmod", "truncate", "system"}
    )
    assert "open" not in names
    opens = [
        node for node in calls if isinstance(node.func, ast.Attribute) and node.func.attr == "open"
    ]
    assert len(opens) == 1
    assert [ast.literal_eval(argument) for argument in opens[0].args] == ["rb"]
    assert opens[0].keywords == []
