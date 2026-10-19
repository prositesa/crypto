#!/usr/bin/env python3
"""O2 capture redactor (brain plan section 3.5, task B5). Stdlib only; run it ON THE ROUTER.

Usage:
    python3 -I redact.py RAW_FILE [RAW_FILE ...] > redacted.txt
    some-command 2>&1 | python3 -I redact.py > redacted.txt

Replaces, line by line:
    e-mail addresses                                  -> <redacted:email>
    JWTs (eyJ...), sk-, gh[opsu]_, github_pat_, ya29., AIza, xai- tokens, "Bearer x"
                                                      -> <redacted:jwt> / <redacted:token>
    Google refresh tokens (1//...)                    -> <redacted:token>
    values of account, organisation, billing, customer, tenant, workspace, user id, e-mail and
    display-name keys                                 -> <redacted:account>
    thinking "signature" values                       -> <redacted:signature>
    cost figures (total_cost_usd, costUSD, cost_usd)  -> "<redacted:cost>"
    uuids                                             -> <redacted:uuid>
    vendor object ids (msg_, req_, toolu_, srvtoolu_) -> <prefix>_<redacted:id>
    URL query VALUES (host and parameter names stay)  -> <redacted:qv>
    any other run of 40 or more base64 / base64url characters, except a 64-character hex
    digest (a sha256 is kept)                         -> <redacted:long-token>
CLI versions and sha256 digests stay. The output never holds a value that was redacted, and the
script reads no file other than the ones named. NEVER copy a credential file; copy only the
redacted output to .cache/brain-design/captures/<provider>/.
"""

import re
import sys

_KEY_WORDS = r"(?:org|organi[sz]ation|account|billing|customer|tenant|workspace)"
RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "<redacted:email>"),
    (re.compile(r"eyJ[A-Za-z0-9_-]{5,}(?:\.[A-Za-z0-9_-]*){0,2}"), "<redacted:jwt>"),
    (
        re.compile(r"\b(?:sk-|gh[opsu]_|github_pat_|ya29\.|AIza|xai-)[A-Za-z0-9._-]{8,}"),
        "<redacted:token>",
    ),
    (re.compile(r"(?i)\b(Bearer\s+)[A-Za-z0-9._~+/=-]{8,}"), r"\1<redacted:token>"),
    (re.compile(r"\b1//[A-Za-z0-9_-]{20,}"), "<redacted:token>"),
    (
        re.compile(rf'(?i)("[A-Za-z_]*{_KEY_WORDS}[A-Za-z_]*"\s*:\s*)"[^"]*"'),
        r'\1"<redacted:account>"',
    ),
    (
        re.compile(
            r'(?i)("(?:user_?(?:id|uuid|email|name)|email|display_?name|full_?name|username)"'
            r'\s*:\s*)"[^"]*"'
        ),
        r'\1"<redacted:account>"',
    ),
    (re.compile(r'("signature"\s*:\s*)"[^"]*"'), r'\1"<redacted:signature>"'),
    (
        re.compile(r'("(?:total_cost_usd|costUSD|cost_usd)"\s*:\s*)-?[0-9][0-9.eE+-]*'),
        r'\1"<redacted:cost>"',
    ),
    (
        re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"),
        "<redacted:uuid>",
    ),
    (re.compile(r"\b(msg|req|toolu|srvtoolu)_[A-Za-z0-9]{12,}"), r"\1_<redacted:id>"),
    (re.compile(r"([?&][A-Za-z0-9_.\-]+=)[^&\s\"'<>]+"), r"\1<redacted:qv>"),
)
_LONG_RUN = re.compile(r"(?<![A-Za-z0-9_+/=-])[A-Za-z0-9_+/=-]{40,}(?![A-Za-z0-9_+/=-])")
_HEX64 = re.compile(r"[0-9a-fA-F]{64}")


def _long(match: re.Match[str]) -> str:
    run = match[0]
    return run if _HEX64.fullmatch(run) else "<redacted:long-token>"


def redact(text: str) -> str:
    """``text`` with every rule of the module docstring applied, in order."""
    for pattern, replacement in RULES:
        text = pattern.sub(replacement, text)
    return _LONG_RUN.sub(_long, text)


def main(argv: list[str]) -> int:
    if len(argv) > 1:
        for name in argv[1:]:
            with open(name, encoding="utf-8", errors="replace") as handle:  # noqa: PTH123
                sys.stdout.write(redact(handle.read()))
    else:
        sys.stdout.write(redact(sys.stdin.read()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
