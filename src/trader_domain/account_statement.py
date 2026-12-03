"""Exact native statement content and bounded, inert CSV/XLSX exports.

A statement records the original source cut, observation times and missing
facts. Its digest covers canonical content, excluding the digest itself; it
proves unchanged content, never complete venue history or reconciliation.
Amounts retain native decimal text and assets. No FX conversion, interpolation,
financial total, authority or PDF renderer is introduced here.
"""

import csv
import hashlib
import io
from collections.abc import Buffer, Callable, Iterator
from dataclasses import dataclass
from enum import StrEnum
from html import escape
from typing import Annotated, Final, Literal, Self
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.clock import NS_PER_MS, utc_datetime_from_ns
from trader_domain.contract_family import ContractVenue
from trader_domain.portal_account_wire import AccountAuditCut
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId, venue_of

STATEMENT_MAX_ROWS: Final = 5_000
STATEMENT_CONTENT_BYTES: Final = 8 * 1024 * 1024
STATEMENT_EXPORT_BYTES: Final = 32 * 1024 * 1024
STATEMENT_CELL_CHARS: Final = 8_192
_XML_CELL_CHARS: Final = 32_767
_XML_CONTROL_END: Final = 32
_WINDOW_CLOCKS: Final = (
    "income/fill: exchange event time; order: exchange time when known, "
    "otherwise observed UTC; balance: observed UTC"
)
_COLUMNS: Final = (
    "section",
    "book",
    "venue",
    "segment",
    "source_table",
    "source_key",
    "audit_seq",
    "observed_utc_ns",
    "event_time_ms",
    "field",
    "value",
)
_Nat = Annotated[int, Field(strict=True, ge=0, le=2**63 - 1)]
_Text = Annotated[str, StringConstraints(strict=True, max_length=STATEMENT_CELL_CHARS)]
_Name = Annotated[str, StringConstraints(strict=True, pattern=r"^[A-Za-z][A-Za-z0-9_]{0,63}$")]
_Scalar = _Text | Annotated[int, Field(strict=True)] | bool | None


class StatementLimitError(ValueError):
    """The complete requested source/content does not fit this bounded export."""


class StatementFormat(StrEnum):
    CSV = "csv"
    XLSX = "xlsx"


class StatementGap(StrEnum):
    HISTORY_COVERAGE_UNAVAILABLE = "HISTORY_COVERAGE_UNAVAILABLE"
    RECONCILIATION_COVERAGE_UNAVAILABLE = "RECONCILIATION_COVERAGE_UNAVAILABLE"
    START_BALANCE_NOT_EXACT = "START_BALANCE_NOT_EXACT"
    END_BALANCE_NOT_EXACT = "END_BALANCE_NOT_EXACT"
    PAPER_NATIVE_HISTORY_UNAVAILABLE = "PAPER_NATIVE_HISTORY_UNAVAILABLE"
    MISSING_MAKER = "MISSING_MAKER"
    MISSING_REALIZED_PNL_ASSET = "MISSING_REALIZED_PNL_ASSET"
    ORDER_MACHINE_HISTORY_NOT_PROJECTED = "ORDER_MACHINE_HISTORY_NOT_PROJECTED"
    ORDER_REQUEST_HISTORY_UNAVAILABLE = "ORDER_REQUEST_HISTORY_UNAVAILABLE"
    ORDER_EVENT_TIME_UNAVAILABLE = "ORDER_EVENT_TIME_UNAVAILABLE"


class _Closed(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", allow_inf_nan=False)


class StatementQuery(_Closed):
    book: Literal[RiskBook.LIVE, RiskBook.PAPER]
    venue_id: VenueId | None
    from_ms: Annotated[int, Field(strict=True, ge=0, le=(2**63 - 1) // NS_PER_MS)]
    to_ms: Annotated[int, Field(strict=True, ge=0, le=(2**63 - 1) // NS_PER_MS)]

    @model_validator(mode="after")
    def ordered_utc_window(self) -> Self:
        if self.from_ms >= self.to_ms:
            raise ValueError("the statement uses an ordered half-open UTC window")
        try:
            for value in (self.from_ms, self.to_ms):
                utc_datetime_from_ns(value * NS_PER_MS)
        except (OverflowError, ValueError):
            raise ValueError("the statement dates must be representable UTC dates") from None
        return self


class StatementRow(_Closed):
    section: Literal["income", "fill", "order", "balance", "start_observation", "end_observation"]
    source_table: Literal["income", "fill", "order", "order_machine", "account_snapshot"]
    source_key: Annotated[tuple[_Text, ...], Field(min_length=1, max_length=4)]
    audit_seq: Annotated[int, Field(strict=True, ge=1, le=2**63 - 1)]
    book: Literal[RiskBook.LIVE, RiskBook.PAPER]
    venue_id: VenueId
    venue: ContractVenue
    observed_utc_ns: _Nat
    event_time_ms: _Nat | None
    values: Annotated[tuple[tuple[_Name, _Scalar], ...], Field(min_length=1, max_length=64)]
    maker: bool | None = None
    realized_pnl_asset: _Text | None = None
    fill_evidence_ids: Annotated[tuple[_Text, ...], Field(max_length=STATEMENT_MAX_ROWS)] = ()

    @model_validator(mode="after")
    def native_scope_and_fields(self) -> Self:
        if venue_of(self.venue) is not self.venue_id:
            raise ValueError("the statement preserves the native venue/segment")
        names = tuple(name for name, _ in self.values)
        if len(set(names)) != len(names):
            raise ValueError("a statement source field appears once")
        expected = (
            "account_snapshot"
            if self.section in {"balance", "start_observation", "end_observation"}
            else self.section
        )
        if expected != self.source_table and not (
            self.section == "order" and self.source_table == "order_machine"
        ):
            raise ValueError("the statement section and original table differ")
        if self.source_table == "order_machine" and self.book is not RiskBook.LIVE:
            raise ValueError("the original PRIMARY machine has no PAPER history producer")
        return self


class StatementDocument(_Closed):
    format: Literal["trader.account-statement.v1"] = "trader.account-statement.v1"
    query: StatementQuery
    created_utc_ns: _Nat
    source_cut: AccountAuditCut
    rows: Annotated[tuple[StatementRow, ...], Field(max_length=STATEMENT_MAX_ROWS)]
    missing: Annotated[tuple[StatementGap, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def one_original_cut(self) -> Self:
        identities: set[tuple[str, str, tuple[str, ...], int]] = set()
        for row in self.rows:
            identity = row.section, row.source_table, row.source_key, row.audit_seq
            if (
                row.book is not self.query.book
                or (self.query.venue_id is not None and row.venue_id is not self.query.venue_id)
                or row.audit_seq > self.source_cut.sequence
                or identity in identities
            ):
                raise ValueError("statement source scope/cut/identity differs")
            identities.add(identity)
        if len(set(self.missing)) != len(self.missing):
            raise ValueError("missing facts are recorded once")
        self.canonical_content()
        return self

    def canonical_content(self) -> bytes:
        content = canonical_bytes(self.model_dump(mode="json"))
        if len(content) > STATEMENT_CONTENT_BYTES:
            raise StatementLimitError("STATEMENT_CONTENT_LIMIT")
        return content

    @property
    def content_sha256(self) -> str:
        return canonical_sha256(self.model_dump(mode="json"))


@dataclass(frozen=True, slots=True)
class StatementExport:
    document: StatementDocument
    export_format: StatementFormat
    content_sha256: str
    body: bytes
    audit_receipt: AccountAuditCut | None = None

    @property
    def body_sha256(self) -> str:
        return hashlib.sha256(self.body).hexdigest()


def _cells(document: StatementDocument, digest: str) -> Iterator[tuple[str, ...]]:
    yield _COLUMNS
    for key, value in (
        ("format", document.format),
        ("book", document.query.book.value),
        ("venue", "ALL" if document.query.venue_id is None else document.query.venue_id.value),
        ("from_utc", utc_datetime_from_ns(document.query.from_ms * NS_PER_MS).isoformat()),
        ("to_utc_exclusive", utc_datetime_from_ns(document.query.to_ms * NS_PER_MS).isoformat()),
        ("source_cut_sequence", str(document.source_cut.sequence)),
        ("source_cut_hash", document.source_cut.row_hash),
        ("window_clocks", _WINDOW_CLOCKS),
        ("missing_facts", ",".join(item.value for item in document.missing)),
    ):
        yield ("metadata", "", "", "", "", "", "", "", "", key, value)
    for row in document.rows:
        common = (
            row.section,
            row.book.value,
            row.venue_id.value,
            row.venue.value,
            row.source_table,
            canonical_bytes(row.source_key).decode("ascii"),
            str(row.audit_seq),
            str(row.observed_utc_ns),
            "" if row.event_time_ms is None else str(row.event_time_ms),
        )
        for key, field_value in (
            *row.values,
            ("maker", row.maker),
            ("realized_pnl_asset", row.realized_pnl_asset),
            ("fill_evidence_ids", ",".join(row.fill_evidence_ids)),
        ):
            text = (
                "UNKNOWN"
                if field_value is None
                else str(field_value).lower()
                if type(field_value) is bool
                else str(field_value)
            )
            yield (*common, key, text)
    # The digest is deliberately the last content row, including for a PAPER document.
    yield ("digest", "", "", "", "", "", "", "", "", "content_sha256", digest)


class _BoundedBytes(io.BytesIO):
    def write(self, data: Buffer, /) -> int:
        if self.tell() + memoryview(data).nbytes > STATEMENT_EXPORT_BYTES:
            raise StatementLimitError("STATEMENT_EXPORT_LIMIT")
        return super().write(data)


def _csv_cell(value: str) -> str:
    # CSV quoting alone does not stop spreadsheet formula execution. The content
    # digest still covers the original value; this is only its inert CSV display.
    dangerous = value.lstrip(" \t\r\n\ufeff").startswith(("=", "+", "-", "@"))
    return "'" + value if dangerous or value.startswith(("\t", "\r", "\n")) else value


def _xml_cell(value: str) -> str:
    if len(value) > _XML_CELL_CHARS or any(
        (ord(char) < _XML_CONTROL_END and char not in "\t\r\n")
        or "\ud800" <= char <= "\udfff"
        or char in {"\ufffe", "\uffff"}
        for char in value
    ):
        raise StatementLimitError("STATEMENT_XLSX_CELL_REFUSED")
    return (
        '<c t="inlineStr"><is><t xml:space="preserve">'
        + escape(value, quote=False)
        + "</t></is></c>"
    )


def _xlsx(
    rows: Iterator[tuple[str, ...]], output: _BoundedBytes, check: Callable[[], None]
) -> None:
    static = {
        "[Content_Types].xml": (
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" '
            'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.'
            'openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.'
            'openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>'
        ),
        "_rels/.rels": (
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/'
            '2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>'
        ),
        "xl/workbook.xml": (
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="Statement" sheetId="1" r:id="rId1"/></sheets></workbook>'
        ),
        "xl/_rels/workbook.xml.rels": (
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/'
            '2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>'
        ),
    }
    with ZipFile(output, "w", compression=ZIP_STORED) as archive:
        for name, content in static.items():
            check()
            archive.writestr(ZipInfo(name), content.encode("utf-8"))
        with archive.open(ZipInfo("xl/worksheets/sheet1.xml"), "w") as sheet:
            sheet.write(
                b'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
            )
            for row in rows:
                check()
                sheet.write(
                    ("<row>" + "".join(_xml_cell(cell) for cell in row) + "</row>").encode("utf-8")
                )
            sheet.write(b"</sheetData></worksheet>")


def export_statement(
    document: StatementDocument, export_format: StatementFormat, *, check: Callable[[], None]
) -> StatementExport:
    """Run in the original read worker; check preserves its deadline/cancellation."""
    if type(document) is not StatementDocument or type(export_format) is not StatementFormat:
        raise TypeError("a validated statement and native export format are required")
    check()
    document.canonical_content()
    digest = document.content_sha256
    output = _BoundedBytes()
    rows = _cells(document, digest)
    if export_format is StatementFormat.CSV:
        output.write(b"\xef\xbb\xbf")
        for row in rows:
            check()
            text = io.StringIO(newline="")
            csv.writer(text, lineterminator="\r\n").writerow(tuple(_csv_cell(cell) for cell in row))
            output.write(text.getvalue().encode("utf-8"))
    else:
        _xlsx(rows, output, check)
    check()
    return StatementExport(document, export_format, digest, output.getvalue())
