"""Write PACKET_DIR/packet.json for SB-SI7-CACHE from the run receipts (numbers are copied).

Usage: python -I build_packet.py PACKET_DIR
"""

import hashlib
import json
import sys
from pathlib import Path

FINAL = {
    "windows": "runs/win-run0002/receipt.json",
    "linux": "runs/linux-run0002/receipt.json",
    "linux_statics": "runs/linux-statics-run0002/receipt.json",
    "mutations": "runs/mutation-run0002/receipt.json",
}
OWNED = (
    "src/trader_safebox/mail/sanitize.py",
    "src/trader_safebox/mail/templates.py",
    "src/trader_safebox/mail/data/__init__.py",
    "src/trader_safebox/mail/data/templates.toml",
    "src/trader_safebox/approve/__init__.py",
    "src/trader_safebox/approve/fingerprints.py",
    "tests/safebox/mail/test_sanitize.py",
    "tests/safebox/mail/test_templates.py",
    "tests/safebox/approve/__init__.py",
    "tests/safebox/approve/test_fingerprints.py",
)
REUSED = (
    "src/trader_safebox/mail/__init__.py",
    "src/trader_safebox/mail/core_budget.py",
    "tests/safebox/mail/__init__.py",
    "tests/safebox/mail/test_core_budget.py",
)
SPEC = {
    "sanitizer goldens: URLs": "test_sanitize REFUSED (URL rows: www, a bare domain, HTTP, an IP "
    "in ASCII and Arabic-Indic digits; scheme and @ refused as code points)",
    "sanitizer goldens: code-like runs": "test_sanitize REFUSED (CODE_RUN rows) and "
    "test_the_code_run_boundary_is_six",
    "sanitizer goldens: secret words in English and Arabic": "test_sanitize REFUSED "
    "(CREDENTIAL_WORD rows)",
    "sanitizer goldens: folded homoglyphs": "test_sanitize REFUSED rows caught only after the "
    "4.17 fold (hamza alef, alef maksura, teh marbuta) and test_the_fold_of_4_17",
    "tatweel and homoglyph variants of the safe-box marker refused": "test_sanitize "
    "test_marker_variants_are_found; test_templates "
    "test_the_safe_box_marker_in_any_spelling_refuses_mail_send",
    "a link to 844 refused": "test_sanitize test_links_to_the_safe_box_page_are_found; "
    "test_templates test_a_link_to_the_safe_box_page_refuses_mail_send and the loader cases "
    "'a 844 link in a core template/line'",
    "free text refused in non-AI fields": "test_templates "
    "test_free_text_or_a_malformed_value_in_a_non_ai_field_is_refused",
    "free text refused in subjects": "loader: subject placeholders ENUM only (cases 'free text "
    "(AI_TEXT) in a subject', 'an id in a subject', 'a decimal in a subject'); mail.send: a "
    "'subject' field is EXTRA_FIELD",
    "closed templates: no field from the pairing or approval tables": "test_templates "
    "test_no_template_carries_a_field_of_the_pairing_or_approval_tables, the loader refusal "
    "test_a_field_named_after_an_address_a_constant_or_a_handle_is_refused and "
    "test_the_approval_mail_carries_the_display_fingerprint_only",
    "approvals bound to content by fingerprint": "test_fingerprints "
    "test_a_content_swapped_approval_is_refused, test_a_fingerprint_mismatch_is_refused, "
    "test_a_presented_display_prefix_is_not_enough",
    "approvals: expiry": "test_an_item_is_approvable_until_its_expiry (boundary -1/0/+1), "
    "test_expire_items_marks_only_open_items_whose_expiry_came",
    "approvals: single use": "test_a_replayed_approval_is_refused, test_an_id_is_never_reused",
    "approvals: at most 5 open, at most 1 normal and 1 URGENT release": "test_at_most_five_items_"
    "are_open_across_all_kinds, test_an_expired_item_no_longer_counts, "
    "test_one_normal_and_one_urgent_release_at_most, test_only_a_release_may_be_urgent",
    "forged, replayed or content-swapped approvals refused": "test_a_forged_approval_is_refused, "
    "test_a_replayed_approval_is_refused, test_a_content_swapped_approval_is_refused",
    "reuses the closed core_budget": "core_budget.py and test_core_budget.py byte-identical to "
    "linux-mail-core-budget-20261022 (aa598476, a54ae0aa); render_mail_send returns the "
    "CoreMailAttempt; test_the_attempt_goes_through_the_closed_core_budget",
    "no SMTP, queue, network, clock or router": "no import of smtplib, socket, ssl, time, "
    "asyncio or subprocess in the three modules; the only file read is the packaged "
    "templates.toml (load_template_table); every time is a parameter",
}
DECISIONS = [
    "The marker is sbox's bracketed subject tag, not the bare words: the plan's own CORE "
    "promotion mail must say that the safe box did not change, and core mails tell him to open "
    "the safe-box page. So the whole-mail check refuses a bracket (any script, either side, "
    "because right-to-left text mirrors brackets) next to the safe-box word, the word for 'your "
    "phrase', the bracketed Latin tag and the Q25 name; and a core or sictl SUBJECT may not "
    "name the safe box at all. The composer adds his phrase line and the footer after the check.",
    "The marker and link checks run on the whole mail twice, with the raw AI text and with what "
    "the slot shows; a marker or a 844 link anywhere refuses the WHOLE mail (MAIL.SCHEMA, "
    "SECURITY_EVENT). Any other sanitizer failure only replaces the slot with the fallback, as "
    "4.17 says.",
    "The 'pairing or approval table' fields an e-mail may never carry are the handles and secrets "
    "(approval_id, the full content sha256, presented sha256, tokens, signatures, the pairing "
    "display id, pre-pair token, device cookie and its hash, CSRF token, the phrase). The "
    "approval mail carries only the 8-hex display fingerprint; the pairing receipt carries the "
    "source and the device class as closed enums, because 4.8 requires them. Open for review.",
    "Code-like run: at least 6 ASCII letters or digits (Arabic-Indic digits count; runs join "
    "across single hyphens) holding a digit or a capital after the first character, or digit "
    "groups joined by single spaces holding at least 6 digits. Deliberately conservative: a "
    "symbol such as BTCUSDT or a date reads the fallback.",
    "The sanitizer also refuses a bare domain (x.yz) and a dotted IP as URLs (mail clients "
    "auto-link them), beyond the four patterns 4.17 names.",
    "Approval kinds: SAFEBOX_RELEASE, CHARTER_RULE, LAPTOP_BUNDLE (Q17); only a release may be "
    "URGENT; 30-day expiry for every kind (4.17 states it for the release mail); approvable while "
    "now < expiry; ids are 32 lowercase hex and never reused; REJECT is never blocked by a "
    "content swap (rejecting is safe) but still needs the presented fingerprint.",
    "The approval fingerprint covers a domain tag, the kind and the canonical JSON of the content "
    "(sorted keys, no spaces, ASCII escapes; no floats); decisions compare the FULL sha256, the "
    "8 hex are display only.",
    "templates.toml v1 holds 17 templates (4 sictl, 7 core FN12 events, 6 sbox) as a closed, "
    "extendable set; FN12 and KR15 (6.D Kraken) add rows. Arabic wording is a proposal.",
]
LIMITS = [
    "Cache only: nothing is adopted into src/trader_safebox; no MANIFEST row, no tracked file, "
    "no grant. Adoption needs his approval (si-design 4.9) and the SI7 slot after SI6 and FV1.",
    "Not built: SMTP and STARTTLS, the queue, batching, reminders, the sbox 150 reserve, mail "
    "identity, the composer (phrase line and footer), REBASED re-opening, INSTALL and ROLLBACK "
    "tokens, devices, pairing, the phrase, cards, sbweb (SI8).",
    "The frozen-test requirement ('no e-mail template contains a field from the pairing or "
    "approval tables') is a test in tests/safebox/mail/test_templates.py; at adoption it moves "
    "to tests/safebox/frozen/ with '# FROZEN: pin src/trader_safebox/mail/data/templates.toml' "
    "and a PIN MANIFEST row (a LOCKED-kind decision for the lead).",
    "manifest-proposed.toml is only a proposal (FILE rows for the 14 packet files); the frozen "
    "test_boundary.py passed in both Linux legs against it in the scratch tree only.",
    "No ARM run (SI7 is gate a; the ARM rule of the lane is untouched).",
]
DEVIATIONS = [
    "The scratch trees (whole worktree plus the packet sources at their tracked paths) live in "
    "the session scratchpad (si7cache/lin1, lin2), not in the cache folder: about 1,100 files "
    "there would be mirrored to sync-state and could not be removed later without crossing the "
    "sync's 100-deletion guard. All evidence, logs and receipts are in this folder.",
    "The project venv cannot write in the scratchpad, so Windows pytest and mypy ran with TMP, "
    "TEMP and the mypy cache in this folder's tmp/ and with PYTHONPATH at the tree's src (the "
    "venv's editable install points at the original checkout); receipts record the import "
    "paths. One early probe of tempfile.gettempdir() without TMP made and removed its probe file "
    "in the worktree root; nothing else touched the worktree.",
    "linux-run0001 counted unique passed ids with ^PASSED (\\S+), which collapses ids holding a "
    "space; recount_linux.py recomputed them from the same raw logs (sha-checked) into "
    "receipt.json 'recount'. run_linux.py is fixed; run0002 is right first time.",
    "mutation-run0001: 31/32; M31 (link prefix check removed) survived because the only test "
    "link was also refused by the path-character rule. A relative-link loader case was added; "
    "all final runs (win-run0002, linux-run0002, linux-statics-run0002, mutation-run0002) are "
    "on the final sources.",
    "The editing tool decoded some backslash-u escapes into literal characters; the test files "
    "now build every invisible or look-alike character with chr() (u()), and sanitize.py's "
    "tables were dumped as code points and checked.",
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    packet = Path(sys.argv[1]).resolve()
    receipts = {k: json.loads((packet / v).read_text(encoding="utf-8")) for k, v in FINAL.items()}
    win, lin = receipts["windows"], receipts["linux"]
    statics, mutations = receipts["linux_statics"]["result"], receipts["mutations"]["result"]
    document = {
        "task": "SB-SI7-CACHE",
        "status": "ENGINEER_GREEN_CACHE_ONLY_PENDING_ROOT_AND_INDEPENDENT_REVIEW",
        "author": "Claude (subagent of session 85437152, win-naji), 2026-10-23",
        "scope": "SI7 pure mail and approval primitives: AI_TEXT sanitizer with marker and link "
        "folds; closed templates with loader and renderer (mail.send and sbox's own); approval "
        "fingerprints and the approval-item rules. Reuses the closed core_budget unchanged.",
        "plan_refs": ".cache/si-design/PLAN.md SI7 (2008-2051), 4.17 (1448-1503), 4.8 (847), "
        "4.13 steps 2-3, 4.16; P17 FN12; linux-mail-core-budget-20261022/packet.json",
        "owned_files": {p: sha(packet / "source" / p) for p in OWNED},
        "reused_unchanged": {p: sha(packet / "source" / p) for p in REUSED},
        "tools": {p.name: sha(p) for p in sorted((packet / "tools").glob("*.py"))},
        "manifest_proposal": {
            "toml_sha256": sha(packet / "manifest-proposed.toml"),
            "json_sha256": sha(packet / "manifest-proposed.json"),
            "applied_to_tracked_tree": False,
        },
        "worktree_head_of_final_tree": json.loads(
            (packet / "scratch-lin2.pins.json").read_text(encoding="utf-8")
        )["worktree_head"],
        "final_evidence": {
            "windows": {
                "receipt_sha256": sha(packet / FINAL["windows"]),
                "steps": {s["name"]: s["exit"] for s in win["steps"]},
                "pytest_project": win["pytest_project"],
                "pytest_safebox_ini": win["pytest_safebox_ini"],
                "python": win["python"],
            },
            "linux_legs": {
                "receipt_sha256": sha(packet / FINAL["linux"]),
                "tool": lin["tool"],
                "pytest_args": lin["pytest_args"],
                "legs": {
                    leg: {k: row[k] for k in ("verdict", "machine", "python", "step_exit",
                                               "outcomes", "unique_passed", "passed_by_file",
                                               "skips", "deselected", "seconds")}  # fmt: skip
                    for leg, row in lin["legs"].items()
                },
                "same_passed_ids_both_legs": lin["same_passed_ids_both_legs"],
                "sources_unchanged": lin["unchanged"],
            },
            "linux_statics": {
                "receipt_sha256": sha(packet / FINAL["linux_statics"]),
                "image_id": receipts["linux_statics"]["image_id"],
                "tools": [{"command": " ".join(t["command"][:3]), "exit": t["exit"],
                           "tail": (t["stdout"] + t["stderr"]).strip().splitlines()[-1]}
                          for t in statics["tools"]],  # fmt: skip
            },
            "mutations": {
                "receipt_sha256": sha(packet / FINAL["mutations"]),
                "image_id": receipts["mutations"]["image_id"],
                "baseline": mutations["baseline"]["summary"],
                "killed": mutations["killed"],
                "total": mutations["total"],
                "rows": [{"id": r["id"], "killed": r["killed"], "restored": r["restored"],
                          "summary": r["summary"]} for r in mutations["rows"]],  # fmt: skip
                "si7_named": ["M01-sanitizer-lets-a-url-through",
                              "M02-marker-allowed-through-mail-send",
                              "M03-approval-not-bound-to-content"],  # fmt: skip
            },
        },
        "history": {
            "win-run0001": "604 passed x2, statics 0/0/0 (before the relative-link case)",
            "linux-run0001": "B and A GREEN 898 passed each (recount 898 unique, same ids)",
            "linux-statics-run0001": "ruff check 0, ruff format 0, mypy --strict 0",
            "mutation-run0001": "31/32 killed (M31 survived; fixed by a new loader case)",
        },
        "spec_to_tests": SPEC,
        "decisions_open_for_review": DECISIONS,
        "limits": LIMITS,
        "deviations": DEVIATIONS,
        "next": "Root review and an independent review of this packet; then the owner's approval "
        "and the SI7 slot (after SI6 and FV1) for adoption with the MANIFEST rows and the frozen "
        "PIN test.",
    }
    (packet / "packet.json").write_text(
        json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps({"packet": str(packet / "packet.json"), "sha256": sha(packet / "packet.json")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
