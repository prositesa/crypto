"""Create concrete bounded draft PRs without claiming final phase acceptance."""
from pathlib import Path
import json
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
E = R / ".cache/p6-full-closure/current-component-drafts-20261113"
assert not E.exists()
E.mkdir()
gh = "C:/Program Files/GitHub CLI/gh.exe"
specs = [
    (
        "codex/p6-portal-request-admission",
        "Check current device custody and original CSRF before portal writes",
        """Portal write admission now delegates the retained metadata policy and checks the actual current device plus its persisted CSRF hash before and after a protected effect. Rotation requires the old valid CSRF; a lost raw token is recovered through the original one-use operator pairing flow. Refusals emit bounded redacted events.

The source also pins the actual authority-bearing helper definitions and code. Seven exact browser-method DATA grant identities are confined to nine declaration/policy occurrences with class/import/occurrence guards; the original scanner and restricted grants are unchanged.

Validation on source6f4f5370: independent integrated source review is closed for the four policy files and the two architecture files; current pre-gate is GREEN for eight affected paths. Ninety-one distinct new controls passed on Linux x86_64/Python3.14.8 across healthy4 and remaining87 CLEAN receipts. The original formal complete affected8 leg is running as PRE-P6-HTTP-ADMISSION-A; no terminal result yet.

Draft: actual HTTP factory, Core client/ABI, local HTTPS, session/SSE revocation, native UID qualification, final integration, verified merge and required release/deployment remain open. Phase6 remains open.
""",
    ),
    (
        "codex/p6-current-status-data",
        "Add paired current-account STATUS metadata and stable operation IDs",
        """Add a separate no-sign-in-session STATUS metadata family: Core/runner frames use strict native integer operation_version2, and the independent attestd codecs use exact string version2. A closed ten-field DATA value produces a stable tagged operation hash that excludes time windows and refreshed observation bytes.

Existing v1 functions/bytes and all execution consumers remain retained; the generic attestation execution router still refuses the new family. The owning package manifest changes only the protocol FILE hash and one new test FILE row.

Validation on source4a85291e: independent six-file source review is closed with zero findings, all six static checks pass, the exact manifest metadata proof passes, and current pre-gate is GREEN for seventeen affected paths. All132 distinct new controls passed on Linux x86_64/Python3.14.8 across healthy4 and remaining128 CLEAN receipts. Original formal affected17 is running as PRE-P6-CURRENT-STATUS-DATA-A with no terminal result yet.

Draft DATA prerequisite only. The executable Core/runner/SafeBox/Root chain, actual current receipt, startup/version event coalescing, native qualification, final train and required release/deployment remain open. Phase6 remains open.
""",
    ),
    (
        "codex/p6-canary-timers",
        "Schedule budgeted provider probes after backoff quota reset and idle",
        """Extend the original automatic canary owner with one Event/deadline wait, deterministic accounted source IDs and a strict native-history projection for backoff, known quota expiry and24h idle. Actual native accepted verdicts alone reset failure progression; the original Runtime, reserve, current STATUS, model/account fences and debt retirement remain authoritative.

The budget addition is advisory only and preserves every original budget function. No new scheduler service, readiness record, account rotation or refund is introduced.

Draft work in progress. Source620120a6 has eight-file static validation; its canonical pre-gate retained a zero-delay test-fixture refusal and the integrated review found that an actual first HUMAN rejection must seed backoff. Tests-first source64ade38a adjusts the settling fixture and adds one real native HUMAN-rejection control while production bytes remain unchanged. The new80 controls have not run yet; the product correction and repaired-source qualification are pending.

Same-pin restoration notification, genuine startup/version STATUS integration, deployed-reader compatibility, complete affected/native/final gates, verified merge and required release/deployment remain open. This PR does not complete Phase6.
""",
    ),
]
records = []
for branch, title, body in specs:
    prior = json.loads(subprocess.check_output([gh, "pr", "list", "--repo", "prositesa/crypto", "--state", "open",
        "--head", branch, "--json", "number,url,headRefName,isDraft"], cwd=R, encoding="utf-8"))
    body_path = E / (branch.rsplit("/", 1)[1] + ".md")
    body_path.write_text(body, encoding="utf-8", newline="\n")
    if prior:
        assert len(prior) == 1 and prior[0]["headRefName"] == branch
        url = prior[0]["url"]
    else:
        made = subprocess.run([gh, "pr", "create", "--repo", "prositesa/crypto", "--head", branch, "--base", "main",
            "--draft", "--title", title, "--body-file", str(body_path)], cwd=R, check=True, capture_output=True, encoding="utf-8")
        url = made.stdout.strip()
        assert url.startswith("https://github.com/prositesa/crypto/pull/")
    actual = json.loads(subprocess.check_output([gh, "pr", "view", url, "--repo", "prositesa/crypto", "--json",
        "number,url,headRefName,headRefOid,baseRefName,isDraft"], cwd=R, encoding="utf-8"))
    assert actual["headRefName"] == branch and actual["baseRefName"] == "main" and actual["isDraft"]
    records.append(actual)
    (E / "VERIFIED_DRAFTS.json").write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("VERIFIED_DRAFT", actual["number"], actual["url"], flush=True)
print("THREE_BOUNDED_DRAFTS_PRESERVED_NO_MERGE_OR_PHASE_ACCEPTANCE")
