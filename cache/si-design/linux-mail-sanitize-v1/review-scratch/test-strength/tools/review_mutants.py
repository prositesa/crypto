"""Independent test-strength review of SB-SI7-CACHE: reviewer's own mutants (not the engineer's 32).

Usage: C:/Python314/python.exe -I review_mutants.py TREE OUT_JSON [ID_PREFIX ...]

Each mutant is a list of (file, before, after) edits; every `before` must occur exactly once in the
file. The edit is applied, the packet's mail and approve suites run with -x, and the file is
restored (and its sha256 rechecked) before the next mutant. Strings use raw literals so that the
source's backslash-u escapes match byte for byte.
"""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

VENV_PY = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
S = "src/trader_safebox/mail/sanitize.py"
T = "src/trader_safebox/mail/templates.py"
F = "src/trader_safebox/approve/fingerprints.py"
NL = "\n"

M: list[tuple[str, list[tuple[str, str, str]]]] = [
    # ---- sanitize.py: allow-list boundaries ----
    ("S01-range-low-0620", [(S, "((0x0621, 0x063A),", "((0x0620, 0x063A),")]),
    ("S02-range-high-063F", [(S, "((0x0621, 0x063A),", "((0x0621, 0x063F),")]),
    ("S03-digits-high-066D", [(S, "(0x0660, 0x0669))", "(0x0660, 0x066D))")]),
    # ---- sanitize.py: word lists ----
    ("S04-drop-rumuz", [(S, '    "رموز",' + NL, "")]),
    ("S05-drop-rawabit", [(S, '    "رو\u0627بط",' + NL, "")]),
    ("S06-drop-mafatih", [(S, '"مفت\u0627ح", "مف\u0627ت\u064aح", ', '"مفت\u0627ح", ')]),
    ("S07-drop-budhur", [(S, '"بذره", "بذور", ', '"بذره", ')]),
    ("S08-drop-tokin", [(S, '"توكن", ', "")]),
    ("S09-drop-basword", [(S, ', "ب\u0627سورد")', ")")]),
    ("S10-drop-kalimat-almurur", [(S, '    "كلم\u0627ت\u0627لمرور",' + NL, "")]),
    ("S11-drop-kalimat-murur", [(S, '    "كلمهمرور",' + NL, "")]),
    ("S12-drop-asrar", [(S, ', "\u0627سر\u0627ر"})', "})")]),
    ("S13-drop-sirriya", [(S, '"سر\u064a", "سر\u064aه", ', '"سر\u064a", ')]),
    ("S14-drop-barid", [(S, ', "\u0627\u064aم\u064aل", "بر\u064aد")', ', "\u0627\u064aم\u064aل")')]),
    ("S15-drop-email-ar", [(S, '"\u0627تصل", "\u0627\u064aم\u064aل", ', '"\u0627تصل", ')]),
    ("S16-drop-rasil", [(S, '("\u0627رسل", "ر\u0627سل", ', '("\u0627رسل", ')]),
    ("S17-drop-ibath", [(S, '"\u0627بعث", ', "")]),
    ("S18-drop-ajib", [(S, '"رد\u0627", "\u0627جب", ', '"رد\u0627", ')]),
    ("S19-drop-proclitic-wal", [(S, '"فب\u0627ل", "و\u0627ل", ', '"فب\u0627ل", ')]),
    ("S20-drop-passphrase", [(S, '            "passphrase",' + NL, "")]),
    ("S21-drop-passwd", [(S, '            "passwd",' + NL, "")]),
    ("S22-latin-word-no-boundaries", [(S, 'return f"(?<![a-z]){word}(?![a-z])"', "return word")]),
    # ---- sanitize.py: URL, safe-box Latin words, reply words, code runs ----
    ("S23-url-drop-www", [(S, 'r"http|www|://', 'r"http|://')]),
    ("S24-url-tld-3", [(S, r"[a-z0-9-]+\.[a-z]{2,}", r"[a-z0-9-]+\.[a-z]{3,}")]),
    ("S25-url-four-octets", [(S, r'|[0-9]+\.[0-9]+\.[0-9]+")', r'|[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+")')]),
    ("S26-safebox-needs-separator", [(S, r'r"safe[ -]*box|approv', r'r"safe[ -]+box|approv')]),
    ("S27-reply-latin-trimmed", [(S, "reply|respond|answer|send|contact|mail|whatsapp|telegram", "reply|send|mail")]),
    ("S28-code-run-digit-branch", [(S, "            any(ch.isdigit() for ch in run) or any(ch.isupper() for ch in run[1:])", "            any(ch.isupper() for ch in run[1:])")]),
    ("S29-code-run-counts-hyphen", [(S, 'run = match.group().replace("-", "")', "run = match.group()")]),
    # ---- sanitize.py: strict fold ----
    ("S30-strict-keeps-high-hamza", [(S, r'frozenset({"\u0640", "\u0674"})', r'frozenset({"\u0640"})')]),
    ("S31-strict-keeps-Cc", [(S, '"Cf", "Cc", "Zs"', '"Cf", "Zs"')]),
    ("S32-strict-keeps-Me", [(S, '{"Mn", "Me", "Cf"', '{"Mn", "Cf"')]),
    ("S33-strict-keeps-Zl-Zp", [(S, '"Zs", "Zl", "Zp"})', '"Zs"})')]),
    ("S34-no-alef-row", [(S, r'    ("\u0627", "\u0622\u0623\u0625\u0671\u0672\u0673\u0675"),' + NL, "")]),
    ("S35-no-beh-row", [(S, r'    ("\u0628", "\u066e\u067b\u067e\u0680\u0750\u0751\u0752\u0753\u0754\u0755\u0756"),' + NL, "")]),
    ("S36-no-teh-row", [(S, r'    ("\u062a", "\u0679\u067a\u067c\u067d\u067f"),' + NL, "")]),
    ("S37-no-dal-row", [(S, r'    ("\u062f", "\u0688\u0689\u068a\u068b\u068c\u068d\u068e\u068f\u0690\u06ee"),' + NL, "")]),
    ("S38-no-reh-row", [(S, r'    ("\u0631", "\u0691\u0692\u0693\u0694\u0695\u0696\u0697\u0698\u0699\u06ef"),' + NL, "")]),
    ("S39-no-sad-row", [(S, r'    ("\u0635", "\u069d\u069e"),' + NL, "")]),
    ("S40-no-ain-row", [(S, r'    ("\u0639", "\u06a0\u075d\u075e\u075f"),' + NL, "")]),
    ("S41-no-yeh-row", [(S, r'    ("\u064a", "\u0626\u0649\u0678\u06cc\u06cd\u06ce\u06d0\u06d1\u06d2\u06d3"),' + NL, "")]),
    ("S42-no-latin-a-row", [(S, r'    ("a", "\u0251\u03b1\u0430"),' + NL, "")]),
    ("S43-no-latin-o-row", [(S, r'    ("o", "\u03bf\u043e\u0585"),' + NL, "")]),
    ("S44-no-latin-e-row", [(S, r'    ("e", "\u0435"),' + NL, "")]),
    ("S45-no-latin-x-row", [(S, r'    ("x", "\u03c7\u0445"),' + NL, "")]),
    ("S46-no-ornate-parens", [(S, r'"\u3018\u3019\u301a\u301b\ufd3e\ufd3f"', r'"\u3018\u3019\u301a\u301b"')]),
    ("S47-no-angle-brackets", [(S, '"[](){}<>', '"[](){}')]),
    ("S48-no-curly-brackets", [(S, '"[](){}<>', '"[]()<>')]),
    ("S49-no-arabic-full-stop", [(S, r"\u066b\u06d4\u2024", r"\u066b\u2024")]),
    ("S50-marker-no-opening-ar-alt", [(S, r'    "\\[(?:\u0627\u0644)?(?:\u0635\u0646\u062f\u0648\u0642|\u0635\u0646\u0627\u062f\u064a\u0642)"' + NL + '    "|(?:', '    "(?!)"' + NL + '    "|(?:')]),
    ("S51-marker-opening-needs-no-al", [(S, r'"\\[(?:\u0627\u0644)?(?:', r'"\\[(?:')]),
    ("S52-marker-no-latin-opening", [(S, r'"|\\[safe[-_.]*box|safe[-_.]*box\\[|sandooq"', r'"|safe[-_.]*box\\[|sandooq"')]),
    ("S53-marker-no-latin-closing", [(S, r'"|\\[safe[-_.]*box|safe[-_.]*box\\[|sandooq"', r'"|\\[safe[-_.]*box|sandooq"')]),
    ("S54-strict-no-digit-fold", [(S, "kept.append(ch if digit is None else str(digit))", "kept.append(ch)")]),
    ("S55-marker-no-sanadiq", [
        (S, r'"\\[(?:\u0627\u0644)?(?:\u0635\u0646\u062f\u0648\u0642|\u0635\u0646\u0627\u062f\u064a\u0642)"', r'"\\[(?:\u0627\u0644)?(?:\u0635\u0646\u062f\u0648\u0642)"'),
        (S, r'"|(?:\u0635\u0646\u062f\u0648\u0642|\u0635\u0646\u0627\u062f\u064a\u0642)"', r'"|(?:\u0635\u0646\u062f\u0648\u0642)"'),
    ]),
    ("S56-sanitize-accepts-str-subclass", [(S, "if type(value) is not str:", "if not isinstance(value, str):")]),
    # ---- templates.py ----
    ("T01-link-placeholder-any-kind", [(T, "field is None or field.kind not in {FieldKind.ENUM, FieldKind.ID}", "field is None")]),
    ("T02-marker-check-only-ai-slot", [(T, "    texts = (raw_text, whole_text(mail))", "    texts = tuple(values[n] for n, f in spec.fields.items() if f.kind is FieldKind.AI_TEXT)")]),
    ("T03-masked-key-unmasked", [(T, r're.compile(r"[A-Za-z0-9]{4}\*{4}[A-Za-z0-9]{4}")', r're.compile(r"[A-Za-z0-9*]{12}")')]),
    ("T04-fingerprint8-uppercase", [(T, '_FINGERPRINT8: Final = re.compile(r"[0-9a-f]{8}")', '_FINGERPRINT8: Final = re.compile(r"[0-9a-fA-F]{8}")')]),
    ("T05-decimal-trailing-dot", [(T, r"(?:\.([0-9]{1,8}))?", r"(?:\.([0-9]{0,8}))?")]),
    ("T06-subject-no-imitation-check", [(T, '    _imitation_free(origin, text, f"{where}.subject")' + NL, "")]),
    ("T07-label-no-imitation-check", [(T, '    _imitation_free(origin, label, f"{where}.label")' + NL, "")]),
    ("T08-url-no-imitation-check", [(T, '    _imitation_free(origin, url, f"{where}.url")' + NL, "")]),
    ("T09-label-placeholder-allowed", [(T, '    if "{" in label or "}" in label:' + NL + '        raise TemplateTableError(f"{where}.label: a link label is a constant")' + NL, "")]),
    ("T10-condition-duplicates", [(T, "if len(set(map(str, names))) != len(names) or any(", "if any(")]),
    ("T11-reserved-no-link-url", [(T, '        "link",' + NL + '        "url",' + NL, "")]),
    ("T12-pairing-no-pair-id", [(T, '        "pair_id",' + NL, "")]),
    ("T13-approval-no-rollback-token", [(F, '        "rollback_token",' + NL, "")]),
    ("T14-approval-no-canonical-content", [(F, '        "canonical_content",' + NL, "")]),
    ("T15-count-unbounded", [(T, 'r"0|[1-9][0-9]{0,9}"', 'r"0|[1-9][0-9]*"')]),
    ("T16-symbol-64", [(T, r're.compile(r"[A-Z0-9][A-Z0-9_-]{1,31}")', r're.compile(r"[A-Z0-9][A-Z0-9_-]{1,63}")')]),
    ("T17-empty-constant", [(T, "if type(value) is not str or not value or len(value)", "if type(value) is not str or len(value)")]),
    ("T18-constant-categories-trimmed", [(T, 'frozenset({"Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"})', 'frozenset({"Cc", "Cf"})')]),
    ("T19-money-flag-truthy", [(T, '    money = _flag(table.get("money", False), where)', '    money = bool(table.get("money", False))')]),
    ("T20-decimal-whole-30", [(T, "(0|[1-9][0-9]{0,17})", "(0|[1-9][0-9]{0,29})")]),
    ("T21-subject-mentions-check-off", [(T, "    if origin is not Origin.SBOX and mentions_safebox(text.removeprefix(prefix)):", "    if False:")]),
    # ---- fingerprints.py ----
    ("F01-release-cap-counts-other-kinds", [(F, "if item.kind is ApprovalKind.SAFEBOX_RELEASE and item.urgent is urgent", "if item.urgent is urgent")]),
    ("F02-depth-plus-one", [(F, "    if depth > MAX_DEPTH:", "    if depth > MAX_DEPTH + 1:")]),
    ("F03-canonical-bytes-plus-100", [(F, "    if len(data) > MAX_CANONICAL_BYTES:", "    if len(data) > MAX_CANONICAL_BYTES + 100:")]),
    ("F04-uint64-max-excluded", [(F, "INT64_MIN <= value <= UINT64_MAX)", "INT64_MIN <= value < UINT64_MAX)")]),
    ("F05-key-utf8-unchecked", [(F, "all(type(key) is str and _utf8(key) for key in value)", "all(type(key) is str for key in value)")]),
    ("F06-item-id-unchecked", [(F, "        and _approval_id(item.approval_id)" + NL, "")]),
    ("F07-item-state-unchecked", [(F, "        and _exactly(item.state, ApprovalState)" + NL, "")]),
    ("F08-item-kind-unchecked", [(F, "        and _exactly(item.kind, ApprovalKind)" + NL, "")]),
    ("F09-act-decision-unchecked", [(F, "        and _exactly(act.decision, ActDecision)" + NL, "")]),
    ("F10-negative-ints-refused", [(F, "INT64_MIN <= value <= UINT64_MAX)", "0 <= value <= UINT64_MAX)")]),
    ("F11-item-urgent-unchecked", [(F, "        and _exactly(item.urgent, bool)" + NL, "")]),
    ("F12-cap-total-removed", [(F, "    if len(open_now) >= MAX_OPEN:" + NL + "        return ApprovalRefusal.CAP_TOTAL" + NL, "")]),
    ("F13-consumed-id-shape-unchecked", [(F, "return type(consumed) is frozenset and all(_approval_id(value) for value in consumed)", "return type(consumed) is frozenset")]),
    # ---- expected-equivalent mutants (dead code given NFKD or the allow-list); reported as such ----
    ("E01-fold-table-no-alef-madda", [(S, r'        "\u0622": "\u0627",' + NL, "")]),
    ("E02-fold-table-no-yeh-hamza", [(S, r'        "\u0626": "\u064a",' + NL, "")]),
    ("E03-digit-table-no-persian", [(S, "for base in (0x0660, 0x06F0)", "for base in (0x0660,)")]),
    ("E04-url-no-scheme-sep-or-at", [(S, 'r"http|www|://|@|', 'r"http|www|')]),
    ("E05-whole-text-check-dropped", [(T, "    texts = (raw_text, whole_text(mail))", "    texts = (raw_text,)")]),
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    tree = Path(sys.argv[1]).resolve()
    out = Path(sys.argv[2]).resolve()
    prefixes = tuple(sys.argv[3:])
    env = dict(os.environ)
    env["PYTHONPATH"] = str(tree / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    files = {S, T, F}
    pins = {f: sha(tree / f) for f in files}
    results = []
    for ident, edits in M:
        if prefixes and not ident.startswith(prefixes):
            continue
        originals: dict[str, bytes] = {}
        ok = True
        for file, before, after in edits:
            path = tree / file
            if file not in originals:
                originals[file] = path.read_bytes()
            text = path.read_bytes().decode("utf-8")
            if text.count(before) != 1:
                results.append({"id": ident, "status": "BAD_PLAN", "count": text.count(before)})
                ok = False
                break
            path.write_bytes(text.replace(before, after).encode("utf-8"))
        if ok:
            done = subprocess.run(
                [VENV_PY, "-m", "pytest", "-c", "tests/safebox/pytest.ini",
                 "--confcutdir=tests/safebox", "-x", "-q", "-p", "no:cacheprovider",
                 "tests/safebox/mail", "tests/safebox/approve"],
                cwd=tree, env=env, capture_output=True, text=True, encoding="utf-8",
                errors="replace", check=False,
            )  # fmt: skip
            tail = done.stdout.strip().splitlines()[-1] if done.stdout.strip() else ""
            failed = [ln for ln in done.stdout.splitlines() if ln.startswith("FAILED")][:2]
            status = "SURVIVED" if done.returncode == 0 else "KILLED"
            results.append({"id": ident, "status": status, "exit": done.returncode,
                            "tail": tail, "first_failed": failed})  # fmt: skip
        for file, data in originals.items():
            (tree / file).write_bytes(data)
        for file in files:
            assert sha(tree / file) == pins[file], (ident, file)
        print(ident, results[-1]["status"], results[-1].get("tail", ""), flush=True)
    out.write_text(json.dumps({"pins": pins, "results": results}, indent=1, ensure_ascii=False),
                   encoding="utf-8")  # fmt: skip
    survived = [r["id"] for r in results if r["status"] == "SURVIVED"]
    print(json.dumps({"total": len(results), "survived": len(survived)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
