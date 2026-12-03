"""Native key-result UI: all fixed problems, public fields and original sealed form."""

import html

import pytest

from tests.safebox.approve.support import INTAKE_ID, INTAKE_PUBLIC
from trader_safebox.approve import web


def test_key_card_shows_every_problem_and_arabic_fix_without_raw_response() -> None:
    page = web.render_venues(
        {
            "BINANCE": {
                "available": True,
                "job": "CHECK_FAILED",
                "problems": ["BN_ONE_WAY_REQUIRED", "FIXED_IP_REQUIRED", "EQUITY_READ_FAILED"],
                "raw_response": "SYNTHETIC-PRIVATE-RESPONSE",
                "secret": "SYNTHETIC-SECRET",
            }
        }
    )
    assert "One-way" in page
    assert "قائمة IP" in page
    assert "تعذرت قراءة الرصيد" in page
    assert page.count("<li>") == 3
    assert "SYNTHETIC-PRIVATE-RESPONSE" not in page
    assert "SYNTHETIC-SECRET" not in page
    assert 'data-poll="venue"' in page


def test_unknown_findings_and_job_never_render_provider_text() -> None:
    hostile = '<img src="https://example.invalid/x" onerror="alert(1)">'
    page = web.render_venues(
        {"BYBIT": {"available": True, "job": hostile, "problems": [hostile, {"raw": hostile}]}}
    )
    assert hostile not in page
    assert "example.invalid" not in page
    assert "تعذر تفسير نتيجة الفحص" in page
    assert "المفتاح مفعّل" not in page


def test_explicit_public_identity_and_reported_expiry_remain_escaped_text() -> None:
    page = web.render_venues(
        {
            "OKX": {
                "available": True,
                "job": "CHECKED",
                "identity": '<public-id>&"',
                "reported_expiry": '<reported-date>&"',
                "problems": [],
            }
        }
    )
    assert html.escape('<public-id>&"', quote=True) in page
    assert html.escape('<reported-date>&"', quote=True) in page
    assert "<public-id>" not in page
    assert "المفتاح مفعّل" not in page


def test_unknown_activation_state_never_claims_success() -> None:
    page = web.render_venues(
        {"KRAKEN": {"available": True, "job": "ACTIVATION_UNKNOWN", "problems": []}}
    )
    assert "نتيجة التفعيل غير مؤكدة" in page
    assert "المفتاح مفعّل" not in page


def test_kraken_offer_uses_original_sealed_form_and_never_requests_asymmetric_key() -> None:
    page = web._key_wizard(
        "KRAKEN",
        {
            "available": True,
            "intake": {
                "intake_id": INTAKE_ID,
                "venue": "kraken",
                "purpose": "CONNECT",
                "public_key": INTAKE_PUBLIC,
                "ttl_s": 60,
            },
        },
    )
    assert 'data-intake-venue="kraken"' in page
    assert 'name="secret"' in page
    assert 'data-verb="key.generate"' not in page
    assert 'name="key_id"' not in page
    assert 'data-verb="key.begin"' in page
    assert 'data-verb="key.submit"' in page


def test_binance_keeps_generated_key_path_without_unsupported_sealed_intake() -> None:
    page = web._key_wizard("BINANCE", {"available": True})
    assert 'data-verb="key.generate"' in page
    assert 'name="key_id"' in page
    assert 'data-verb="key.begin"' not in page


def test_numbers_project_actual_effective_key_policy_without_changing_document() -> None:
    policy = {"ttl_s": 601, "max_per_10min": 6, "max_failures": 4, "lockout_s": 902}
    original: dict[str, object] = {"guard": {"gap_budget": True}}
    page = web.render_numbers(
        {
            "available": True,
            "version": 3,
            "numbers": original,
            "effective": {"venue_key_intake": policy},
        }
    )
    for key, value in policy.items():
        assert f'data-num="venue_key_intake.{key}" data-type="int" value="{value}"' in page
    assert "مدة صلاحية إدخال المفتاح بالثواني" in page
    assert "venue_key_intake" not in original


def test_numbers_keep_stored_key_policy_ahead_of_effective_fallback() -> None:
    stored = {"ttl_s": 333, "max_per_10min": 4, "max_failures": 2, "lockout_s": 555}
    page = web.render_numbers(
        {
            "available": True,
            "version": 3,
            "numbers": {"venue_key_intake": stored},
            "effective": {"venue_key_intake": dict.fromkeys(stored, 987654)},
        }
    )
    assert 'data-num="venue_key_intake.ttl_s" data-type="int" value="333"' in page
    assert "987654" not in page


@pytest.mark.parametrize(
    "policy",
    [
        None,
        {"ttl_s": 600},
        {"ttl_s": True, "max_per_10min": 5, "max_failures": 5, "lockout_s": 900},
        {"ttl_s": 600, "max_per_10min": 5, "max_failures": 5, "lockout_s": "900"},
        {
            "ttl_s": 600,
            "max_per_10min": 5,
            "max_failures": 5,
            "lockout_s": 900,
            "provider_text": '<img src="https://example.invalid/policy">',
        },
    ],
)
def test_numbers_do_not_render_malformed_or_extended_effective_key_policy(policy: object) -> None:
    page = web.render_numbers(
        {
            "available": True,
            "version": 3,
            "numbers": {"guard": {"gap_budget": True}},
            "effective": {"venue_key_intake": policy},
        }
    )
    assert 'data-num="venue_key_intake.' not in page
    assert "example.invalid" not in page
