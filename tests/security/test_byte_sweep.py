"""FN15 byte-store sweep: synthetic canaries planted in real SQLite, journal and bundle bytes.

Every plant is produced here with the standard library, the way a real producer would write it,
and the detector is judged on the bytes of the real file. No real secret is used.
"""

import ast
import base64
import dataclasses
import json
import os
import re
import sqlite3
from collections.abc import Callable, Generator, Iterator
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

# Text canaries beyond ASCII, not in test_secret_sinks: json.dumps writes them with \uXXXX
# escapes (the key sign as a surrogate pair); the quoted one is escaped without them as well.
NON_ASCII = "canary-cl\u00e9-\u5bc6\u94a5-\U0001f511"
NON_ASCII_QUOTED = 'note "cl\u00e9" \u5bc6\u94a5 \U0001f511'
VALUES = (*(value for _, value in sinks.CANARIES), NON_ASCII, NON_ASCII_QUOTED)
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
JSON_ENCODINGS = frozenset({E.JSON_ASCII, E.JSON_UTF8})
TEXT_ENCODINGS = frozenset({E.UTF8, E.UTF16_LE, E.UTF16_BE, *JSON_ENCODINGS})
# The canaries whose JSON string body differs from their text, by spelling, written out by hand:
# line breaks, a backslash, quotes or (with ensure_ascii only) non-ASCII characters. Every other
# canary is left as it is by json.dumps and has no JSON label.
JSON_ESCAPED: dict[str, frozenset[SweepEncoding]] = {
    sinks._PEM: JSON_ENCODINGS,
    sinks._RSA_PEM: JSON_ENCODINGS,
    sinks._PKCS8_PEM: JSON_ENCODINGS,
    _ESCAPED_RSA_PEM: JSON_ENCODINGS,
    sinks._SSH: JSON_ENCODINGS,
    NON_ASCII: frozenset({E.JSON_ASCII}),
    NON_ASCII_QUOTED: JSON_ENCODINGS,
}
_NEIGHBOUR = bytes([255]) * 5


def _in_larger_base64(
    raw: bytes, shift: int, encode: Callable[[bytes], bytes]
) -> tuple[bytes, int]:
    """Encode all-ones bytes + raw + all-ones bytes; raw starts at byte 3 + shift."""
    before = _NEIGHBOUR[: 3 + shift]
    # The first character that holds only bits of raw: ceil(8 * len(before) / 6).
    return encode(before + raw + _NEIGHBOUR), -(-8 * len(before) // 6)


def _lower_percent(raw: bytes) -> bytes:
    return re.sub(r"%[0-9A-F]{2}", lambda found: found.group().lower(), quote(raw, safe="")).encode(
        "ascii"
    )


_NOTE_OPEN = '{"note": "'
_NOTE_CLOSE = '"}'


def _json_note_body(raw: bytes, *, ensure_ascii: bool) -> tuple[bytes, int]:
    """The text's string body as json.dumps writes it inside an object, cut out of the object."""
    document = json.dumps({"note": raw.decode("utf-8")}, ensure_ascii=ensure_ascii)
    assert document.startswith(_NOTE_OPEN)
    assert document.endswith(_NOTE_CLOSE)
    return document[len(_NOTE_OPEN) : -len(_NOTE_CLOSE)].encode("utf-8"), 0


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
    E.JSON_ASCII: lambda raw: _json_note_body(raw, ensure_ascii=True),
    E.JSON_UTF8: lambda raw: _json_note_body(raw, ensure_ascii=False),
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
            # A JSON string body is a plant of its own only where JSON escaped the text.
            if encoding in JSON_ENCODINGS and data == raw:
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


def _journal_text(plant: Plant) -> str | None:
    """The note a journal holds for a plant: the canary text itself, or the plant as text.

    A JSON plant is already a JSON string body: writing it as a note again would be the double
    encoding the detector states it does not find.
    """
    if plant.encoding in JSON_ENCODINGS:
        return None
    if plant.form is CanaryForm.VALUE and plant.encoding is E.UTF8:
        return plant.data.decode("utf-8")
    return plant.text


@dataclasses.dataclass(frozen=True)
class JournalLine:
    planted: Plant
    expected: Plant
    line: bytes


def _journal_lines(plants: list[Plant], *, ensure_ascii: bool) -> Iterator[JournalLine]:
    """JSON lines as json.dumps writes them, each with the plant its note is found as.

    A note json.dumps leaves as it is is found as its own plant; an escaped note is found as the
    JSON plant of its form in this journal's spelling.
    """
    spelling = E.JSON_ASCII if ensure_ascii else E.JSON_UTF8
    for number, plant in enumerate(plants):
        text = _journal_text(plant)
        if text is None:
            continue
        line = json.dumps({"seq": number, "kind": "NOTE", "note": text}, ensure_ascii=ensure_ascii)
        assert json.loads(line)["note"] == text
        expected = plant
        if json.dumps(text, ensure_ascii=ensure_ascii) != '"' + text + '"':
            # Only the canary's own text can need escaping: every other plant with a note is hex,
            # base64 or percent text, which JSON leaves as it is; a JSON plant or a plant that is
            # not printable ASCII has no note.
            assert plant.form is CanaryForm.VALUE, (plant.form, plant.encoding)
            assert plant.encoding is E.UTF8, (plant.form, plant.encoding)
            escaped = [p for p in plants if p.form is plant.form and p.encoding is spelling]
            assert len(escaped) == 1, (plant.form, plant.encoding, spelling)
            expected = escaped[0]
        yield JournalLine(plant, expected, line.encode("utf-8") + b"\n")


def _assert_journal_found(
    needles: CanaryNeedles, canary: int, plants: list[Plant], path: Path, *, ensure_ascii: bool
) -> list[JournalLine]:
    """Write the journal, sweep it and find every note under its expected label."""
    lines = list(_journal_lines(plants, ensure_ascii=ensure_ascii))
    assert lines
    path.write_bytes(b"".join(entry.line for entry in lines))
    stored = path.read_bytes()
    result = sweep_file(needles, path, chunk_size=512)
    assert result.errors == ()
    for entry in lines:
        _assert_found(result, canary, entry.expected, path, stored)
    return lines


def _assert_journals_found(
    needles: CanaryNeedles, canary: int, plants: list[Plant], directory: Path
) -> None:
    """Both journal spellings hold the canary's own text as a note, found under its own index.

    It is found as itself or, where JSON escaped it, through this canary's JSON label: for the
    PEMs not merely as the separately registered escaped PEM, which is another canary.
    """
    own_text = next(p for p in plants if p.form is CanaryForm.VALUE and p.encoding is E.UTF8)
    for ensure_ascii, spelling in ((True, E.JSON_ASCII), (False, E.JSON_UTF8)):
        journal = directory / f"journal-{spelling.value}.jsonl"
        lines = _assert_journal_found(needles, canary, plants, journal, ensure_ascii=ensure_ascii)
        [own] = [entry.expected for entry in lines if entry.planted == own_text]
        if spelling in JSON_ESCAPED.get(VALUES[canary], frozenset()):
            assert (own.form, own.encoding) == (CanaryForm.VALUE, spelling)
        else:
            assert own == own_text


def test_label_set_of_every_canary_is_the_documented_closed_set() -> None:
    needles = CanaryNeedles(VALUES)
    assert len(sinks.CANARIES) == 19
    assert needles.canary_count == len(VALUES) == 21
    assert set(DECODED) <= set(VALUES)
    assert set(JSON_ESCAPED) <= set(VALUES)
    for index, value in enumerate(VALUES):
        expected = {(plant.form, plant.encoding) for plant in _plants(value)}
        assert needles.labels(index) == expected, index
        forms = {form for form, _ in expected}
        assert forms == {CanaryForm.VALUE, *DECODED.get(value, {})}
        # JSON labels only on the text itself, and only where json.dumps changes it.
        escaped = {(form, encoding) for form, encoding in expected if encoding in JSON_ENCODINGS}
        assert escaped == {
            (CanaryForm.VALUE, encoding) for encoding in JSON_ESCAPED.get(value, frozenset())
        }, index
    assert len(SweepEncoding) == len(PRODUCERS) == 20
    assert set(SweepEncoding) == set(PRODUCERS)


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

    # JSON-lines journals, with and without the ASCII escapes of json.dumps.
    _assert_journals_found(needles, index, plants, tmp_path)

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


JSON_CASES = {
    "rsa_pem": sinks._RSA_PEM,
    "pkcs8_pem": sinks._PKCS8_PEM,
    "non_ascii": NON_ASCII,
    "non_ascii_quoted": NON_ASCII_QUOTED,
}


def _without_json_encoders() -> dict[SweepEncoding, Callable[[bytes], bytes]]:
    kept = {
        label: encoder
        for label, encoder in byte_sweep._ENCODERS.items()
        if label not in JSON_ENCODINGS
    }
    assert len(kept) == len(byte_sweep._ENCODERS) - len(JSON_ENCODINGS)
    return kept


@pytest.mark.parametrize("ensure_ascii", [True, False])
@pytest.mark.parametrize("value", list(JSON_CASES.values()), ids=list(JSON_CASES))
def test_a_json_escaped_canary_in_a_json_document_is_found(
    value: str, ensure_ascii: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The measured r1b miss: json.dumps({"note": value}) held no needle of the value."""
    document = json.dumps({"note": value}, ensure_ascii=ensure_ascii).encode("utf-8")
    spelling = E.JSON_ASCII if ensure_ascii else E.JSON_UTF8
    escaped = spelling in JSON_ESCAPED[value]
    result = sweep_bytes(CanaryNeedles([value]), document)
    labels = {(finding.form, finding.encoding) for finding in result.findings}
    assert {finding.offset for finding in result.findings} == {len(_NOTE_OPEN)}
    if escaped:
        assert (CanaryForm.VALUE, spelling) in labels
        assert labels <= {(CanaryForm.VALUE, encoding) for encoding in JSON_ENCODINGS}
    else:
        assert labels == {(CanaryForm.VALUE, E.UTF8)}

    # The mutant is the r1b detector: an escaped note is no finding at all.
    monkeypatch.setattr(byte_sweep, "_ENCODERS", _without_json_encoders())
    mutant = sweep_bytes(CanaryNeedles([value]), document)
    assert mutant.findings == (() if escaped else result.findings)


@pytest.mark.parametrize("value", list(JSON_CASES.values()), ids=list(JSON_CASES))
def test_mutant_without_the_json_encodings_turns_the_journal_check_red(
    value: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lesson 81: without the JSON encodings the escaped note is no finding of its canary."""
    index = VALUES.index(value)
    plants = _plants(value)
    journal = tmp_path / "journal.jsonl"
    lines = _assert_journal_found(CanaryNeedles(VALUES), index, plants, journal, ensure_ascii=True)
    [escaped] = [entry.expected for entry in lines if entry.expected.encoding is E.JSON_ASCII]
    assert escaped.form is CanaryForm.VALUE
    stored = journal.read_bytes()
    place = stored.index(escaped.data)
    start = stored.rfind(b"\n", 0, place) + 1
    end = stored.index(b"\n", place)
    assert (index, CanaryForm.VALUE, E.JSON_ASCII, str(journal), place) in _rows(
        sweep_file(CanaryNeedles(VALUES), journal)
    )

    monkeypatch.setattr(byte_sweep, "_ENCODERS", _without_json_encoders())
    with pytest.raises(AssertionError):
        _assert_journal_found(CanaryNeedles(VALUES), index, plants, journal, ensure_ascii=True)
    assert journal.read_bytes() == stored
    mutant = sweep_file(CanaryNeedles(VALUES), journal)
    # Nothing else of this canary stands in on the escaped note's line...
    assert not [f for f in mutant.findings if f.canary == index and start <= f.offset < end]
    # ...while every other note of the journal is still found under its own label.
    for entry in lines:
        if entry.expected is not escaped:
            _assert_found(mutant, index, entry.expected, journal, stored)
    if value == sinks._RSA_PEM:
        # The registered escaped PEM matches the same bytes, but as another canary.
        assert (
            VALUES.index(_ESCAPED_RSA_PEM),
            CanaryForm.VALUE,
            E.UTF8,
            str(journal),
            place,
        ) in _rows(mutant)


def test_mutant_without_the_escaped_only_rule_reports_a_plain_text_three_times(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Lesson 81: a text JSON leaves as it is keeps its one UTF8 label only through the rule."""
    data = b"xx" + b"canary value #1!" + b"yy"
    plain = SweepFinding(0, CanaryForm.VALUE, E.UTF8, BYTES_LABEL, 2)
    needles = CanaryNeedles(["canary value #1!"])
    assert {encoding for _, encoding in needles.labels(0)}.isdisjoint(JSON_ENCODINGS)
    assert sweep_bytes(needles, data).findings == (plain,)

    monkeypatch.setattr(byte_sweep, "_ONLY_WHEN_ESCAPED", frozenset())
    mutant = sweep_bytes(CanaryNeedles(["canary value #1!"]), data)
    assert set(mutant.findings) == {
        plain,
        SweepFinding(0, CanaryForm.VALUE, E.JSON_ASCII, BYTES_LABEL, 2),
        SweepFinding(0, CanaryForm.VALUE, E.JSON_UTF8, BYTES_LABEL, 2),
    }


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


@pytest.mark.parametrize("root", [".", "./", "./tree", "tree/./"])
def test_relative_tree_roots_do_not_report_visited_directories_as_unreadable(
    root: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    nested = tmp_path / "tree" / "nested"
    nested.mkdir(parents=True)
    (nested / "note.bin").write_bytes(b"ordinary completed order")
    monkeypatch.chdir(tmp_path)
    result = sweep_tree(CanaryNeedles(VALUES), root)
    assert result.clean
    assert result.errors == ()
    assert result.files_swept == 1
    assert result.bytes_swept == len(b"ordinary completed order")


@pytest.mark.parametrize("failure", ["missing", "permission"])
def test_root_failure_after_classification_is_a_reported_traversal_error(
    failure: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "root"
    root.mkdir()
    (root / "note.bin").write_bytes(b"ordinary completed order")
    needles = CanaryNeedles(VALUES)
    assert sweep_tree(needles, root).clean
    real_lstat, real_open = os.lstat, os.open
    classified = False

    def classify(path: str, *, dir_fd: int | None = None) -> os.stat_result:
        nonlocal classified
        observed = real_lstat(path, dir_fd=dir_fd)
        if path == str(root) and not classified:
            classified = True
            if failure == "missing":
                root.rename(tmp_path / "retained-root")
        return observed

    def open_after_classification(path: str, flags: int, *, dir_fd: int | None = None) -> int:
        if path == str(root) and failure == "permission":
            assert classified
            raise PermissionError(13, "synthetic directory permission refusal")
        return real_open(path, flags, dir_fd=dir_fd)

    monkeypatch.setattr(os, "lstat", classify)
    monkeypatch.setattr(os, "open", open_after_classification)
    result = sweep_tree(needles, root)
    assert classified
    assert result == SweepResult(
        (), (SweepError(str(root), SweepErrorReason.UNREADABLE),), 0, 0, truncated=False
    )
    assert not result.clean


def test_a_later_traversal_error_retains_already_completed_file_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "root"
    root.mkdir()
    planted = VALUES[0].encode("utf-8")
    (root / "note.bin").write_bytes(planted)
    needles = CanaryNeedles([VALUES[0]])
    real_fwalk = os.fwalk

    def interrupted_walk(
        path: str, *, follow_symlinks: bool
    ) -> Generator[tuple[str, list[str], list[str], int]]:
        # Match CPython's generator contract so the injected failure also closes its FDs.
        rows = cast(
            "Generator[tuple[str, list[str], list[str], int]]",
            real_fwalk(path, follow_symlinks=follow_symlinks),
        )
        with closing(rows) as walk:
            yield next(walk)
            raise OSError(5, "synthetic directory listing failure")

    monkeypatch.setattr(os, "fwalk", interrupted_walk)
    result = sweep_tree(needles, root)
    assert {finding.canary for finding in result.findings} == {0}
    assert result.files_swept == 1
    assert result.bytes_swept == len(planted)
    assert result.errors == (SweepError(str(root), SweepErrorReason.UNREADABLE),)
    assert not result.clean


@pytest.mark.parametrize("replacement", ["symlink", "fifo"])
def test_a_file_replaced_after_classification_is_never_followed_or_blocking(
    replacement: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "candidate.bin"
    target.write_bytes(b"ordinary file")
    outside = tmp_path / "outside.bin"
    outside.write_bytes(VALUES[0].encode("utf-8"))
    needles = CanaryNeedles(VALUES)
    assert sweep_file(needles, target).clean
    real_lstat, real_open, real_path_open = os.lstat, os.open, Path.open
    replaced = False
    attempted: list[int] = []

    def classify(path: str, *, dir_fd: int | None = None) -> os.stat_result:
        nonlocal replaced
        observed = real_lstat(path, dir_fd=dir_fd)
        if path == str(target) and not replaced:
            replaced = True
            target.unlink()
            if replacement == "symlink":
                target.symlink_to(outside)
            else:
                os.mkfifo(target)
        return observed

    def guarded_open(path: str, flags: int, *, dir_fd: int | None = None) -> int:
        if path == str(target):
            attempted.append(flags)
            # The observer refuses a dangerous regression before it can block on the FIFO.
            assert flags & os.O_NOFOLLOW
            assert flags & os.O_NONBLOCK
        return real_open(path, flags, dir_fd=dir_fd)

    def guarded_path_open(path: Path, mode: str) -> object:
        if path == target and replacement == "fifo":
            raise AssertionError("a pathname reader could block on the replacement FIFO")
        return real_path_open(path, mode)

    monkeypatch.setattr(os, "lstat", classify)
    monkeypatch.setattr(os, "open", guarded_open)
    monkeypatch.setattr(Path, "open", guarded_path_open)
    result = sweep_file(needles, target)
    assert replaced
    assert len(attempted) == 1
    assert not result.clean
    assert result.findings == ()
    assert result.bytes_swept == 0
    reason = (
        SweepErrorReason.UNREADABLE
        if replacement == "symlink"
        else SweepErrorReason.NOT_REGULAR_FILE
    )
    assert result.errors == (SweepError(str(target), reason),)


def test_tree_reads_remain_anchored_when_a_directory_name_is_replaced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "root"
    inner = root / "inner"
    inner.mkdir(parents=True)
    (inner / "note.bin").write_bytes(b"inside synthetic canary")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "note.bin").write_bytes(b"outside synthetic canary")
    needles = CanaryNeedles(["inside synthetic canary", "outside synthetic canary"])
    assert {finding.canary for finding in sweep_tree(needles, root).findings} == {0}
    identity = inner.stat()
    real_scandir = os.scandir
    replaced = False

    def replace_before_listing(path: str | int) -> Iterator[os.DirEntry[str]]:
        nonlocal replaced
        if isinstance(path, int):
            opened = os.fstat(path)
            selected = (opened.st_dev, opened.st_ino) == (identity.st_dev, identity.st_ino)
        else:
            selected = path == str(inner)
        if selected and not replaced:
            replaced = True
            inner.rename(tmp_path / "retained-inner")
            inner.symlink_to(outside, target_is_directory=True)
        return real_scandir(path)

    monkeypatch.setattr(os, "scandir", replace_before_listing)
    result = sweep_tree(needles, root)
    assert replaced
    assert {finding.canary for finding in result.findings} == {0}
    assert result.errors == ()
    assert result.files_swept == 1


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
    opened: list[int] = []
    real_open = os.open

    def refuse(path: str, flags: int, *, dir_fd: int | None = None) -> int:
        if path in (str(locked), locked.name):
            opened.append(flags)
            raise PermissionError(13, "Permission denied: " + VALUES[0])
        return real_open(path, flags, dir_fd=dir_fd)

    monkeypatch.setattr(os, "open", refuse)
    expected = SweepResult(
        (), (SweepError(str(locked), SweepErrorReason.UNREADABLE),), 0, 0, truncated=False
    )
    assert sweep_file(needles, locked) == expected
    assert sweep_tree(needles, locked.parent) == expected
    assert len(opened) == 2
    assert all(flags & os.O_NOFOLLOW and flags & os.O_NONBLOCK for flags in opened)
    assert VALUES[0] not in repr(expected)

    monkeypatch.setattr(os, "open", real_open)
    first = b"ab" + VALUES[0].encode("utf-8")
    monkeypatch.setattr(os, "fdopen", lambda _fd, _mode, **_kw: _FailingHandle(first))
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
    assert re.fullmatch(r"CanaryNeedles\(canaries=21, needles=\d+\)", repr(needles))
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
        "contextlib",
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
    assert opens
    for call in opens:
        assert isinstance(call.func, ast.Attribute)
        assert isinstance(call.func.value, ast.Name)
        assert call.func.value.id == "os"
        flags = {node.attr for node in ast.walk(call.args[1]) if isinstance(node, ast.Attribute)}
        assert flags == {"O_RDONLY", "O_NOFOLLOW", "O_NONBLOCK", "O_CLOEXEC"}
