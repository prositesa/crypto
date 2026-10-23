"""Write the SI7 mutation plan (mutations.json) for this packet's sources.

Usage: python -I mutants.py PACKET_DIR RUN_NAME

Each mutant names its file, the exact text it replaces (which must occur exactly once in the
packet's source; checked here and again in the container) and the tests that must kill it. The
three mutations SI7 names for these parts come first: the sanitizer letting a URL through
(M01), the marker allowed through mail.send (M02) and an approval not bound to content (M03).
A backslash is written as BS so the plan matches the source's escape sequences byte for byte.
"""

import json
import sys
from pathlib import Path

BS = chr(92)
SANITIZE = "src/trader_safebox/mail/sanitize.py"
TEMPLATES = "src/trader_safebox/mail/templates.py"
FINGERPRINTS = "src/trader_safebox/approve/fingerprints.py"

MUTANTS = [
    ("M01-sanitizer-lets-a-url-through", SANITIZE,
     "    return _URL.search(view.lowered) is not None", "    return False",
     ["test_refused_text_reads_the_fallback_with_its_reason"]),
    ("M02-marker-allowed-through-mail-send", TEMPLATES,
     "    if any(has_safebox_marker(text) for text in texts):", "    if False:",
     ["test_the_safe_box_marker_in_any_spelling_refuses_mail_send"]),
    ("M03-approval-not-bound-to-content", FINGERPRINTS,
     "    if act.decision is ActDecision.APPROVE and current != item.content_sha256:",
     "    if False:",
     ["test_a_content_swapped_approval_is_refused"]),
    ("M04-presented-fingerprint-not-compared", FINGERPRINTS,
     "        (act.presented_sha256 != item.content_sha256, ApprovalRefusal.FINGERPRINT_MISMATCH),",
     "        (False, ApprovalRefusal.FINGERPRINT_MISMATCH),",
     ["test_a_fingerprint_mismatch_is_refused", "test_a_presented_display_prefix_is_not_enough"]),
    ("M05-fingerprint-ignores-the-content", FINGERPRINTS,
     '    body = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=True)',
     '    body = "{}"',
     ["test_the_canonical_bytes_golden", "test_every_one_value_change_changes_the_fingerprint",
      "test_a_fingerprint_mismatch_is_refused"]),
    ("M06-safebox-link-allowed-through-mail-send", TEMPLATES,
     "    if any(has_safebox_link(text) for text in texts):", "    if False:",
     ["test_a_link_to_the_safe_box_page_refuses_mail_send"]),
    ("M07-raw-ai-text-not-checked", TEMPLATES,
     "    texts = (raw_text, whole_text(mail))", "    texts = (whole_text(mail),)",
     ["test_the_safe_box_marker_in_any_spelling_refuses_mail_send",
      "test_a_link_to_the_safe_box_page_refuses_mail_send"]),
    ("M08-tatweel-kept-by-the-strict-fold", SANITIZE,
     f'_STRICT_DROPPED: Final = frozenset({{"{BS}u0640", "{BS}u0674"}})',
     f'_STRICT_DROPPED: Final = frozenset({{"{BS}u0674"}})',
     ["test_marker_variants_are_found", "test_the_safe_box_marker_in_any_spelling"]),
    ("M09-no-compatibility-fold-for-homoglyphs", SANITIZE,
     '    decomposed = unicodedata.normalize("NFKD", text).casefold()',
     "    decomposed = text.casefold()",
     ["test_marker_variants_are_found", "test_links_to_the_safe_box_page_are_found"]),
    ("M10-brackets-dots-colons-latin-not-folded", SANITIZE,
     "    {source: target for target, sources in _LOOKALIKES for source in sources}",
     "    {source: target for target, sources in _LOOKALIKES[:14] for source in sources}",
     ["test_marker_variants_are_found", "test_links_to_the_safe_box_page_are_found"]),
    ("M11-teh-marbuta-not-folded", SANITIZE,
     f'        "{BS}u0629": "{BS}u0647",{chr(10)}', "",
     ["test_refused_text_reads_the_fallback_with_its_reason"]),
    ("M12-alef-maksura-not-folded", SANITIZE,
     f'        "{BS}u0649": "{BS}u064a",{chr(10)}', "",
     ["test_refused_text_reads_the_fallback_with_its_reason"]),
    ("M13-allow-list-admits-tatweel", SANITIZE,
     "_ARABIC_RANGES: Final = ((0x0621, 0x063A), (0x0641, 0x064A), (0x0660, 0x0669))",
     "_ARABIC_RANGES: Final = ((0x0621, 0x064A), (0x0660, 0x0669))",
     ["test_every_excluded_code_point_is_refused"]),
    ("M14-code-run-of-seven", SANITIZE,
     "CODE_RUN_MIN: Final = 6", "CODE_RUN_MIN: Final = 7",
     ["test_the_code_run_boundary_is_six", "test_refused_text_reads_the_fallback"]),
    ("M15-secret-words-allowed", SANITIZE,
     f"    (Refusal.CREDENTIAL_WORD, _secret_word),{chr(10)}", "",
     ["test_refused_text_reads_the_fallback_with_its_reason"]),
    ("M16-reply-requests-allowed", SANITIZE,
     f"    (Refusal.REPLY_REQUEST, _reply_request),{chr(10)}", "",
     ["test_refused_text_reads_the_fallback_with_its_reason"]),
    ("M17-safebox-words-allowed", SANITIZE,
     f"    (Refusal.SAFEBOX_WORD, _safebox_word),{chr(10)}", "",
     ["test_refused_text_reads_the_fallback_with_its_reason"]),
    ("M18-extra-field-allowed", TEMPLATES,
     "    if set(fields) - set(spec.fields):", "    if False:",
     ["test_an_extra_field_is_refused"]),
    ("M19-free-text-in-a-subject", TEMPLATES,
     "        if field is None or field.kind is not FieldKind.ENUM:", "        if field is None:",
     ["test_a_table_that_breaks_a_rule_is_refused"]),
    ("M20-another-origins-template-allowed", TEMPLATES,
     "    if spec.origin is not _ORIGIN_OF_ACTOR[actor]:", "    if False:",
     ["test_another_origins_template_is_refused"]),
    ("M21-urgency-not-from-the-template", TEMPLATES,
     "        urgent=spec.urgency is Urgency.URGENT,", "        urgent=False,",
     ["test_urgency_and_condition_come_from_the_template",
      "test_the_attempt_goes_through_the_closed_core_budget"]),
    ("M22-money-lines-kept-with-amounts-off", TEMPLATES,
     "        line for line in spec.lines if include_amounts or all(p.field not in money for p in line)",
     "        line for line in spec.lines",
     ["test_amounts_off_removes_every_money_line"]),
    ("M23-approval-not-single-use", FINGERPRINTS,
     "        (act.approval_id in consumed, ApprovalRefusal.REPLAYED),",
     "        (False, ApprovalRefusal.REPLAYED),",
     ["test_a_replayed_approval_is_refused"]),
    ("M24-approvable-at-its-expiry", FINGERPRINTS,
     "        (now_utc_ms >= item.expires_utc_ms, ApprovalRefusal.EXPIRED),",
     "        (now_utc_ms > item.expires_utc_ms, ApprovalRefusal.EXPIRED),",
     ["test_an_item_is_approvable_until_its_expiry"]),
    ("M25-forged-id-accepted", FINGERPRINTS,
     "        (item.approval_id != act.approval_id, ApprovalRefusal.FORGED),",
     "        (False, ApprovalRefusal.FORGED),",
     ["test_a_forged_approval_is_refused"]),
    ("M26-six-open-items", FINGERPRINTS,
     "MAX_OPEN: Final = 5", "MAX_OPEN: Final = 6",
     ["test_at_most_five_items_are_open_across_all_kinds", "test_an_expired_item_no_longer"]),
    ("M27-two-releases-per-class", FINGERPRINTS,
     "MAX_OPEN_RELEASES_PER_CLASS: Final = 1", "MAX_OPEN_RELEASES_PER_CLASS: Final = 2",
     ["test_one_normal_and_one_urgent_release_at_most"]),
    ("M28-urgent-charter-allowed", FINGERPRINTS,
     "    if urgent and kind is not ApprovalKind.SAFEBOX_RELEASE:", "    if False:",
     ["test_only_a_release_may_be_urgent"]),
    ("M29-ai-text-shown-unsanitized", TEMPLATES,
     "            shown[name] = sanitized.text", "            shown[name] = values[name]",
     ["test_a_refused_ai_text_without_marker_shows_the_fallback"]),
    ("M30-approval-field-names-allowed", TEMPLATES,
     "        or name in APPROVAL_TABLE_FIELDS", "        or False",
     ["test_a_field_named_after_an_address_a_constant_or_a_handle_is_refused"]),
    ("M31-link-off-the-origin-page-allowed", TEMPLATES,
     "    if not url.startswith(prefix):", "    if False:",
     ["test_a_table_that_breaks_a_rule_is_refused"]),
    ("M32-marker-in-core-constants-allowed", TEMPLATES,
     "    if origin is not Origin.SBOX and (has_safebox_marker(text) or has_safebox_link(text)):",
     "    if False:",
     ["test_a_table_that_breaks_a_rule_is_refused"]),
]


def main() -> int:
    packet = Path(sys.argv[1]).resolve()
    folder = packet / "runs" / sys.argv[2]
    folder.mkdir(parents=True, exist_ok=True)
    plan = []
    for identifier, file, before, after, killers in MUTANTS:
        text = (packet / "source" / file).read_text(encoding="utf-8")
        assert text.count(before) == 1, (identifier, text.count(before))
        plan.append({"id": identifier, "file": file, "before": before, "after": after,
                     "killers": killers})  # fmt: skip
    (folder / "mutations.json").write_text(
        json.dumps({"mutants": plan}, indent=2, ensure_ascii=True) + "\n", encoding="utf-8"
    )
    print(json.dumps({"mutants": len(plan), "folder": str(folder)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
