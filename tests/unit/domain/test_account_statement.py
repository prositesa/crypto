"""Native Decimal/UTF-8 golden content and inert bounded spreadsheet artifacts."""

import csv
import hashlib
import io
from decimal import localcontext
from typing import Literal
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
from pydantic import ValidationError

from trader_domain.account_statement import (
    StatementDocument,
    StatementFormat,
    StatementGap,
    StatementQuery,
    StatementRow,
    export_statement,
)
from trader_domain.portal_account_wire import AccountAuditCut
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import ContractVenue, VenueId


def document(
    book: Literal[RiskBook.LIVE, RiskBook.PAPER] = RiskBook.LIVE,
) -> StatementDocument:
    return StatementDocument(
        query=StatementQuery(book=book, venue_id=None, from_ms=0, to_ms=2000),
        created_utc_ns=2_000_000_000,
        source_cut=AccountAuditCut(sequence=7, row_hash="a" * 64),
        rows=(
            StatementRow(
                section="income",
                source_table="income",
                source_key=("收入-1",),
                audit_seq=7,
                book=book,
                venue_id=VenueId.BINANCE,
                venue=ContractVenue.USD_M,
                observed_utc_ns=1_000_000_000,
                event_time_ms=1100,
                values=(
                    ("amount", "-0.000000000000000001"),
                    ("asset", "USDC"),
                    ("symbol", "币安人生USDT"),
                    ("income_type", "=SUM(1,2)"),
                ),
            ),
        ),
        missing=(
            StatementGap.HISTORY_COVERAGE_UNAVAILABLE,
            StatementGap.RECONCILIATION_COVERAGE_UNAVAILABLE,
        ),
    )


def checked() -> None:
    """The pure artifact fixture has no native clock or external source authority."""


def test_golden_digest_covers_original_content_without_itself_or_decimal_rounding() -> None:
    with localcontext() as context:
        context.prec = 3
        original = document()
        content = original.canonical_content()
        assert (
            original.content_sha256
            == "f9dd8414d7bebab1e0dbd01f6e2658dd63880e7da24a469ca598978af1a3d280"
        )
        assert original.content_sha256 == hashlib.sha256(content).hexdigest()
        assert b"content_sha256" not in content
        assert b"-0.000000000000000001" in content
        assert b'"book":"LIVE"' in content


def test_csv_preserves_utf8_and_digest_and_escapes_spreadsheet_formula_text() -> None:
    original = document()
    exported = export_statement(original, StatementFormat.CSV, check=checked)
    rows = list(csv.reader(io.StringIO(exported.body.decode("utf-8-sig"))))
    assert exported.body.startswith(b"\xef\xbb\xbf")
    assert any(row[-2:] == ["symbol", "币安人生USDT"] for row in rows)
    assert any(row[-2:] == ["income_type", "'=SUM(1,2)"] for row in rows)
    assert any(row[-2:] == ["amount", "'-0.000000000000000001"] for row in rows)
    assert rows[-1][-2:] == ["content_sha256", original.content_sha256]
    assert dict(original.rows[0].values)["income_type"] == "=SUM(1,2)"
    assert exported.content_sha256 == original.content_sha256


def test_xlsx_has_valid_internal_zip_xml_and_exact_inert_inline_strings() -> None:
    original = document()
    exported = export_statement(original, StatementFormat.XLSX, check=checked)
    with ZipFile(io.BytesIO(exported.body)) as archive:
        assert set(archive.namelist()) == {
            "[Content_Types].xml",
            "_rels/.rels",
            "xl/workbook.xml",
            "xl/_rels/workbook.xml.rels",
            "xl/worksheets/sheet1.xml",
        }
        for name in archive.namelist():
            ET.fromstring(archive.read(name))  # noqa: S314 -- Our bounded generated XML, no external input.
        sheet = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))  # noqa: S314 -- Our own artifact.
        ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        texts = [element.text for element in sheet.findall(".//s:t", ns)]
        assert "-0.000000000000000001" in texts
        assert "币安人生USDT" in texts
        assert "=SUM(1,2)" in texts
        assert texts[-1] == original.content_sha256
        assert not sheet.findall(".//s:f", ns)
        assert all(cell.attrib["t"] == "inlineStr" for cell in sheet.findall(".//s:c", ns))
    assert exported.body == export_statement(original, StatementFormat.XLSX, check=checked).body


@pytest.mark.parametrize("export_format", list(StatementFormat))
def test_paper_is_explicit_and_a_deadline_or_cancel_check_never_returns_partial_bytes(
    export_format: StatementFormat,
) -> None:
    original = document(RiskBook.PAPER)
    completed = export_statement(original, export_format, check=checked)
    assert completed.document.query.book is RiskBook.PAPER
    count = 0

    def expired() -> None:
        nonlocal count
        count += 1
        if count == 4:
            raise TimeoutError("original immutable deadline")

    with pytest.raises(TimeoutError, match="original immutable deadline"):
        export_statement(original, export_format, check=expired)


@pytest.mark.parametrize(("start", "end"), [(1, 1), (2, 1), (True, 2), (-1, 2), (0, 2**63)])
def test_query_rejects_invalid_native_half_open_dates(start: int, end: int) -> None:
    with pytest.raises(ValidationError):
        StatementQuery(book=RiskBook.LIVE, venue_id=None, from_ms=start, to_ms=end)


def test_document_refuses_a_foreign_book_or_a_row_beyond_the_verified_cut() -> None:
    original = document()
    with pytest.raises(ValidationError):
        StatementDocument(
            query=StatementQuery(book=RiskBook.PAPER, venue_id=None, from_ms=0, to_ms=2000),
            created_utc_ns=original.created_utc_ns,
            source_cut=original.source_cut,
            rows=original.rows,
            missing=original.missing,
        )
    with pytest.raises(ValidationError):
        StatementDocument(
            query=original.query,
            created_utc_ns=original.created_utc_ns,
            source_cut=AccountAuditCut(sequence=6, row_hash="b" * 64),
            rows=original.rows,
            missing=original.missing,
        )


def test_machine_source_is_distinct_order_data_and_cannot_label_income_or_fills() -> None:
    original = document().rows[0]
    values = original.model_dump(mode="python")
    values.update(section="order", source_table="order_machine", values=(("state", "CREATED"),))
    machine = StatementRow.model_validate(values, strict=True)
    assert machine.source_table == "order_machine"
    with pytest.raises(ValidationError):
        StatementRow.model_validate({**values, "book": RiskBook.PAPER}, strict=True)
    for section in ("income", "fill", "balance"):
        with pytest.raises(ValidationError):
            StatementRow.model_validate({**values, "section": section}, strict=True)
