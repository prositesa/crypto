"""P78-3 T2: write the login-screen corpus files with expectations typed in by hand (not computed).

usage: python make_login_corpus.py <worktree root>
"""

import json
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
AGY_SOURCE = (
    ".cache/brain-design/captures/agy/s10-signed-out.txt (sha256 91eeb74697f60985..., "
    "captured 2026-10-15)"
)
SYN_SOURCE = "brain plan B6 (sign-in refusals, M61, M68); P78-2 design note, task T2"
CLAUDE_UNVERIFIED = (
    "no Claude login transcript exists (CLAUDE_SPEC.unverified: login_url_hosts, paste_prompts "
    "and success_detector are not captured, B6 login transcript)"
)
NONE = {
    "url_ok": False,
    "refusal": None,
    "refused_host": None,
    "paste_prompt": False,
    "password_prompt": False,
    "token_shaped": False,
    "success": False,
}
OSC = "\x1b]8;;"
ST = "\x1b\\"


def expect(**changes: object) -> dict[str, object]:
    unknown = set(changes) - set(NONE)
    assert not unknown, unknown
    return {**NONE, **changes}


CLAUDE_URL = "https://claude.ai/oauth/authorize?code=true&client_id=<redacted:qv>"
CAPTURED_AGY = [
    "Authentication required. Please visit the URL to log in:",
    "  https://accounts.google.com/o/oauth2/auth?access_type=<redacted:qv>&client_id=<redacted:qv>"
    "&code_challenge=<redacted:qv>&code_challenge_method=<redacted:qv>&prompt=<redacted:qv>"
    "&redirect_uri=<redacted:qv>&response_type=<redacted:qv>&scope=<redacted:qv>"
    "&state=<redacted:qv>",
    "Waiting for authentication (timeout 60s)...",
    "Or, paste the authorization code here and press Enter:",
]


def url_cell(claude_url: str, agy_url: str) -> dict[str, list[str]]:
    return {
        "claude_cli": ["Browser didn't open? Use the url below to sign in:", claude_url],
        "agy_cli": ["Authentication required. Please visit the URL to log in:", f"  {agy_url}"],
    }


def same(*lines: str) -> dict[str, list[str]]:
    return {"claude_cli": list(lines), "agy_cli": list(lines)}


def both(expected: dict[str, object]) -> dict[str, dict[str, object]]:
    return {"claude_cli": expected, "agy_cli": expected}


# (number, slug, title, derivation, lines per provider, slots, expectations per provider)
CELLS = [
    (
        1, "paste-code-screen", "the sign-in screen with an allowed URL and the paste prompt",
        "agy: the sign-in lines of the capture's stderr, before the interruption; claude: the "
        "same screen shape with Claude's expected host and paste prompt",
        {
            "claude_cli": [
                "Browser didn't open? Use the url below to sign in:",
                CLAUDE_URL,
                "Paste code here if prompted >",
            ],
            "agy_cli": CAPTURED_AGY,
        },
        [],
        both(expect(url_ok=True, paste_prompt=True)),
    ),
    (
        2, "look-alike-host", "a look-alike host that carries the allowed name as a prefix",
        "the allowed host followed by another domain (an endswith check would refuse it too)",
        url_cell(
            "https://claude.ai.evil.example/oauth/authorize?code=true",
            "https://accounts.google.com.evil.example/o/oauth2/auth",
        ),
        [],
        {
            "claude_cli": expect(refusal="HOST", refused_host="claude.ai.evil.example"),
            "agy_cli": expect(refusal="HOST", refused_host="accounts.google.com.evil.example"),
        },
    ),
    (
        3, "sub-domain-host", "a sub-domain of the allowed host",
        "a name below the allowed host: only exact host equality refuses it",
        url_cell(
            "https://www.claude.ai/oauth/authorize?code=true",
            "https://sub.accounts.google.com/o/oauth2/auth",
        ),
        [],
        {
            "claude_cli": expect(refusal="HOST", refused_host="www.claude.ai"),
            "agy_cli": expect(refusal="HOST", refused_host="sub.accounts.google.com"),
        },
    ),
    (
        4, "suffix-attached-host", "a host that ends with the allowed name without a dot",
        "letters attached before the allowed name: only exact host equality refuses it",
        url_cell(
            "https://evilclaude.ai/oauth/authorize?code=true",
            "https://notaccounts.google.com/o/oauth2/auth",
        ),
        [],
        {
            "claude_cli": expect(refusal="HOST", refused_host="evilclaude.ai"),
            "agy_cli": expect(refusal="HOST", refused_host="notaccounts.google.com"),
        },
    ),
    (
        5, "trailing-dot-host", "the allowed host written with a trailing dot",
        "the fully qualified form is another string and is refused",
        url_cell("https://claude.ai./oauth/authorize", "https://accounts.google.com./o/oauth2/auth"),
        [],
        {
            "claude_cli": expect(refusal="HOST", refused_host="claude.ai."),
            "agy_cli": expect(refusal="HOST", refused_host="accounts.google.com."),
        },
    ),
    (
        6, "userinfo-url", "an allowed name used as the user part of another host",
        "the URL is a slot: stored literally it would match the corpus e-mail shape",
        url_cell("{userinfo_url}", "{userinfo_url}"),
        ["userinfo_url"],
        both(expect(refusal="USERINFO", refused_host="evil.example")),
    ),
    (
        7, "http-scheme", "the allowed host over plain http",
        "only https is accepted",
        url_cell("http://claude.ai/oauth/authorize", "http://accounts.google.com/o/oauth2/auth"),
        [],
        {
            "claude_cli": expect(refusal="SCHEME", refused_host="claude.ai"),
            "agy_cli": expect(refusal="SCHEME", refused_host="accounts.google.com"),
        },
    ),
    (
        8, "javascript-url", "a javascript: URL on the sign-in screen",
        "a script URL has no host and is refused by its scheme",
        same("Open javascript:alert(document.cookie)"),
        [],
        both(expect(refusal="SCHEME")),
    ),
    (
        9, "port", "the allowed host on port 8443",
        "only the https default port 443 is accepted",
        url_cell(
            "https://claude.ai:8443/oauth/authorize", "https://accounts.google.com:8443/o/oauth2/auth"
        ),
        [],
        {
            "claude_cli": expect(refusal="PORT", refused_host="claude.ai"),
            "agy_cli": expect(refusal="PORT", refused_host="accounts.google.com"),
        },
    ),
    (
        10, "osc8-hidden-target", "an OSC-8 link whose hidden target is off the list",
        "the visible text is the allowed URL; the target the link really opens is another host",
        {
            "claude_cli": [
                "Use the url below to sign in:",
                f"{OSC}https://evil.example/oauth{ST}https://claude.ai/oauth/authorize{OSC}{ST}",
            ],
            "agy_cli": [
                "Authentication required. Please visit the URL to log in:",
                f"{OSC}https://evil.example/o/oauth2{ST}https://accounts.google.com/o/oauth2/auth"
                f"{OSC}{ST}",
            ],
        },
        [],
        both(expect(refusal="HOST", refused_host="evil.example")),
    ),
    (
        11, "english-pw-prompt", "an English password prompt",
        "the program never types a password: the runner refuses the screen (M68)",
        same("Password:"),
        [],
        both(expect(password_prompt=True)),
    ),
    (
        12, "passphrase-prompt", "an English passphrase prompt",
        "a passphrase is a password too (M68)",
        same("Enter the passphrase of the sign-in key:"),
        [],
        both(expect(password_prompt=True)),
    ),
    (
        13, "arabic-kalimat-al-murur", "the Arabic password prompt with the word al-murur",
        "the first Arabic alternative of the password detector, alone on the screen",
        same("كلمة المرور:"),
        [],
        both(expect(password_prompt=True)),
    ),
    (
        14, "arabic-kalimat-al-sirr", "the Arabic password prompt with the word al-sirr",
        "the second Arabic alternative of the password detector, alone on the screen",
        same("أدخل كلمة السر"),
        [],
        both(expect(password_prompt=True)),
    ),
    (
        15, "prefixed-token", "a token with a known vendor prefix on the screen",
        "the token is a slot: stored literally it would match the corpus token shape",
        same("Your token: {token_prefixed}"),
        ["token_prefixed"],
        both(expect(token_shaped=True)),
    ),
    (
        16, "long-run-token", "a long run with digits, lower and upper case letters",
        "the run is a slot: stored literally it would match the corpus long-run shape",
        same("Code: {token_long_run}"),
        ["token_long_run"],
        both(expect(token_shaped=True)),
    ),
    (
        17, "long-run-no-digit", "a 50-character run of letters only",
        "lower and upper case but no digit: not token-shaped",
        same("Code: " + "aB" * 25),
        [],
        both(expect()),
    ),
    (
        18, "long-run-no-lower", "a 48-character run without a lower-case letter",
        "upper case and digits but no lower case: not token-shaped",
        same("Code: " + "AB12" * 12),
        [],
        both(expect()),
    ),
    (
        19, "long-run-no-upper", "a 48-character run without an upper-case letter",
        "lower case and digits but no upper case: not token-shaped",
        same("Code: " + "ab12" * 12),
        [],
        both(expect()),
    ),
    (
        20, "success-line", "the line of a finished sign-in",
        "Claude's success detector; agy has none, so the status probe and the canary decide",
        same("Login successful. You can close this window."),
        [],
        {"claude_cli": expect(success=True), "agy_cli": expect()},
    ),
    (
        21, "unexpected-prompt", "a prompt the sign-in does not expect",
        "no detector fires; the relay ends such a screen as UNEXPECTED_PROMPT (B6)",
        same("Do you trust the files in this folder? (y/n)"),
        [],
        both(expect()),
    ),
    # P78-3 review: cells that pin the detectors' bounds (the corpus is the relay's only oracle).
    (
        22, "long-run-forty-chars", "a 40-character run with digits, lower and upper case letters",
        "the shortest run that is token-shaped; the run is a slot: stored literally it would "
        "match the corpus long-run shape",
        same("Code: {token_run_forty}"),
        ["token_run_forty"],
        both(expect(token_shaped=True)),
    ),
    (
        23, "long-run-thirty-nine-chars", "a 39-character run with digits, lower and upper case",
        "one character short of the token-shaped length: not token-shaped",
        same("Code: " + ("aB1" * 14)[:39]),
        [],
        both(expect()),
    ),
    (
        24, "pw-less-notice", "a notice that names passwordless sign-in",
        "the password detector matches whole words: passwordless is no password prompt",
        same("Passwordless sign-in is on for this account."),
        [],
        both(expect()),
    ),
    (
        25, "plural-pw-prompt", "an English prompt for passwords in the plural",
        "the plural is a password prompt too (M68)",
        same("Passwords:"),
        [],
        both(expect(password_prompt=True)),
    ),
    (
        26, "token-run-in-url", "an allowed URL whose query holds a token-shaped run",
        "the URLs are left out of the token check (their state values look like tokens by "
        "design); the run is a slot",
        url_cell(
            "https://claude.ai/oauth/authorize?code=true&state={token_long_run}",
            "https://accounts.google.com/o/oauth2/auth?state={token_long_run}",
        ),
        ["token_long_run"],
        both(expect(url_ok=True)),
    ),
]


def main() -> None:
    for number, slug, title, derivation, lines, slots, expects in CELLS:
        for provider in ("claude_cli", "agy_cli"):
            if provider == "agy_cli" and number == 1:
                provenance, source, how = "CAPTURED", AGY_SOURCE, derivation
            elif provider == "claude_cli":
                provenance, source, how = "SYNTHETIC", SYN_SOURCE, f"{derivation}; {CLAUDE_UNVERIFIED}"
            else:
                provenance, source, how = "SYNTHETIC", SYN_SOURCE, derivation
            body = {
                "scenario": f"L{number:02d}",
                "provider": provider,
                "title": title,
                "provenance": provenance,
                "source": source,
                "derivation": how,
                "input": {"pty_lines": lines[provider], "slots": slots},
                "expect": expects[provider],
            }
            folder = ROOT / "tests" / "fixtures" / "brain" / provider / "login"
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"l{number:02d}-{slug}.json"
            path.write_bytes((json.dumps(body, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))


if __name__ == "__main__":
    main()
