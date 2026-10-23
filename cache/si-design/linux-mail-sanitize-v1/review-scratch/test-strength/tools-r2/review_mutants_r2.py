"""Round 2 of the reviewer's own mutants for SB-SI7-CACHE (areas round 1 did not reach).

Usage: C:/Python314/python.exe -I review_mutants_r2.py TREE OUT_JSON [ID_PREFIX ...]

Reuses the runner of review-scratch/test-strength/tools/review_mutants.py (apply, run -x, restore,
sha recheck) with a new mutant list. The tree holds the packet sources plus the round-1 proposed
tests, so a survivor here survives the packet tests AND the round-1 proposed tests.
"""

import sys

sys.path.insert(
    0, "C:/Users/NSDAA/CRYPTO/.cache/si-design/linux-mail-sanitize-v1/review-scratch/test-strength/tools"
)

import review_mutants as rm  # noqa: E402

S, T, F, NL = rm.S, rm.T, rm.F, rm.NL

rm.M = [
    # ---- sanitize.py: list entries round 1 did not delete ----
    ("W01-phrase-kalimat-murur", [(S, '    "كلماتمرور",' + NL, "")]),
    ("W02-phrase-kalimat-alsirr", [(S, '    "كلماتالسر",' + NL, "")]),
    ("W03-phrase-ibarat-alistirdad", [(S, '    "عباراتالاسترداد",' + NL, "")]),
    ("W04-phrase-kalimat-alistirdad", [(S, '    "كلماتالاسترداد",' + NL, "")]),
    ("W05-reply-raddakum", [(S, '"ردكم", ', "")]),
    ("W06-reply-ruddu", [(S, '"ردوا", ', "")]),
    ("W07-reply-radda", [(S, '"ردا", ', "")]),
    ("W08-reply-ajibni", [(S, '"اجبني", ', "")]),
    ("W09-reply-ajibu", [(S, '"اجيبوا", ', "")]),
    ("W10-reply-ajibuna", [(S, ', "اجيبونا"', "")]),
    ("W11-proclitic-wabal", [(S, '("وبال", "فبال", ', '("فبال", ')]),
    ("W12-proclitic-fabal", [(S, '"وبال", "فبال", ', '"وبال", ')]),
    ("W13-proclitic-fal", [(S, '"وال", "فال", ', '"وال", ')]),
    ("W14-proclitic-bal", [(S, '"فال", "بال", ', '"فال", ')]),
    ("W15-proclitic-kal", [(S, '"بال", "كال", ', '"بال", ')]),
    ("W16-proclitic-lil", [(S, '"كال", "لل", ', '"كال", ')]),
    ("W17-proclitic-short-fa", [(S, '("و", "ف", "ب"', '("و", "ب"')]),
    ("W18-proclitic-short-ba", [(S, '"ف", "ب", "ل"', '"ف", "ل"')]),
    ("W19-proclitic-short-la", [(S, '"ب", "ل", "ك"', '"ب", "ك"')]),
    ("W20-proclitic-short-ka", [(S, '"ل", "ك")', '"ل")')]),
    ("W21-latin-keys-plural", [(S, '_latin_word("keys?")', '_latin_word("key")')]),
    # ---- sanitize.py: strict-fold rows and entries round 1 did not delete ----
    ("L01-no-lam-row", [(S, r'    ("\u0644", "\u06b5\u06b6\u06b7\u06b8"),' + NL, "")]),
    ("L02-no-latin-b-row", [(S, r'    ("b", "\u0184\u0185\u044c"),' + NL, "")]),
    ("L03-no-latin-d-row", [(S, r'    ("d", "\u0501"),' + NL, "")]),
    ("L04-no-latin-f-row", [(S, r'    ("f", "\u0192"),' + NL, "")]),
    ("L05-no-latin-q-row", [(S, r'    ("q", "\u051b"),' + NL, "")]),
    ("L06-qaf-row-no-066f", [(S, r'("\u0642", "\u066f\u06a7\u06a8")', r'("\u0642", "\u06a8")')]),
    ("L07-noon-row-only-06ba", [(S, r'("\u0646", "\u06b9\u06ba\u06bb\u06bc\u06bd")', r'("\u0646", "\u06ba")')]),
    ("L08-kaf-row-only-06a9", [(S, r'("\u0643", "\u06a9\u06aa\u06ab\u06ac\u06ad\u06ae")', r'("\u0643", "\u06a9")')]),
    ("L09-waw-row-only-06cb", [(S, r'    ("\u0648", "\u0624\u0676\u0677\u06c4\u06c5\u06c6\u06c7\u06c8\u06c9\u06ca\u06cb\u06cf"),', r'    ("\u0648", "\u06cb"),')]),
    ("L10-no-heh-row-expect-equivalent", [(S, r'    ("\u0647", "\u0629\u06be\u06c0\u06c1\u06c2\u06c3\u06d5"),' + NL, "")]),
    ("L11-no-latin-p-row-expect-equivalent", [(S, r'    ("p", "\u03c1\u0440"),' + NL, "")]),
    ("B01-no-tortoise-brackets-2770", [(S, r"\u2770\u2771", "")]),
    ("B02-no-white-square-brackets-27e6", [(S, r"\u27e6\u27e7", "")]),
    ("B03-no-white-curly-2983", [(S, r"\u2983\u2984", "")]),
    ("B04-no-corner-brackets-300c", [(S, r"\u300c\u300d", "")]),
    ("D01-no-ideographic-full-stop", [(S, r"\u22c5\u3002", r"\u22c5")]),
    ("D02-no-middle-dot", [(S, r'"\u00b7\u0701', r'"\u0701')]),
    ("D03-no-hebrew-sof-pasuq-colon", [(S, r'"\u02d0\u02f8\u05c3', r'"\u02d0\u02f8')]),
    ("D04-no-modifier-colon-a789", [(S, r'\u2236\ua789"', r'\u2236"')]),
    # ---- templates.py ----
    ("R01-enum-display-imitation-unchecked", [(T, '        _imitation_free(origin, values[key], f"{where}.{key}")' + NL, "")]),
    ("R02-list-unbounded", [(T, "    if type(value) is not list or len(value) > MAX_LIST_ITEMS:", "    if type(value) is not list:")]),
    ("R03-fields-unbounded", [(T, "    if type(value) is not dict or len(value) > MAX_LIST_ITEMS:", "    if type(value) is not dict:")]),
    ("R04-enum-values-unbounded", [(T, "not 0 < len(value) <= MAX_LIST_ITEMS", "not 0 < len(value)")]),
    ("R05-utc-minute-60", [(T, r'r"T(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]Z"', r'r"T(?:[01][0-9]|2[0-3]):[0-9][0-9]:[0-5][0-9]Z"')]),
    ("R06-links-rendered-with-display", [(T, "    links = tuple((link.label, _join(link.url, values)) for link in spec.links)", "    links = tuple((link.label, _join(link.url, shown)) for link in spec.links)")]),
    ("R07-release-id-11-hex", [(T, r'IdKind.RELEASE: re.compile(r"[0-9a-f]{12}")', r'IdKind.RELEASE: re.compile(r"[0-9a-f]{11,12}")')]),
    ("R08-constant-400-refused", [(T, "or len(value) > MAX_CONSTANT_CHARS:", "or len(value) >= MAX_CONSTANT_CHARS:")]),
    ("R09-negative-max-scale", [(T, "not 0 <= scale <= MAX_SCALE", "not scale <= MAX_SCALE")]),
    # ---- fingerprints.py ----
    ("H01-item-opened-ms-unbounded", [(F, "        and _uint64(item.opened_utc_ms)" + NL, "")]),
    ("H02-item-expires-ms-unbounded", [(F, "        and _uint64(item.expires_utc_ms)" + NL, "")]),
    ("H03-not-open-before-replayed", [(F,
        "        (act.approval_id in consumed, ApprovalRefusal.REPLAYED)," + NL
        + "        (item.state is not ApprovalState.OPEN, ApprovalRefusal.NOT_OPEN)," + NL,
        "        (item.state is not ApprovalState.OPEN, ApprovalRefusal.NOT_OPEN)," + NL
        + "        (act.approval_id in consumed, ApprovalRefusal.REPLAYED)," + NL)]),
    ("H04-fingerprint-before-expired", [(F,
        "        (now_utc_ms >= item.expires_utc_ms, ApprovalRefusal.EXPIRED)," + NL
        + "        (act.presented_sha256 != item.content_sha256, ApprovalRefusal.FINGERPRINT_MISMATCH)," + NL,
        "        (act.presented_sha256 != item.content_sha256, ApprovalRefusal.FINGERPRINT_MISMATCH)," + NL
        + "        (now_utc_ms >= item.expires_utc_ms, ApprovalRefusal.EXPIRED)," + NL)]),
    ("H05-canonical-limit-exclusive", [(F, "    if len(data) > MAX_CANONICAL_BYTES:", "    if len(data) >= MAX_CANONICAL_BYTES:")]),
    ("H06-replayed-before-forged", [(F,
        "        (item.approval_id != act.approval_id, ApprovalRefusal.FORGED)," + NL
        + "        (act.approval_id in consumed, ApprovalRefusal.REPLAYED)," + NL,
        "        (act.approval_id in consumed, ApprovalRefusal.REPLAYED)," + NL
        + "        (item.approval_id != act.approval_id, ApprovalRefusal.FORGED)," + NL)]),
]  # fmt: skip

if __name__ == "__main__":
    raise SystemExit(rm.main())
