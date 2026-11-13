"""Claim exact owned HTTP vocabulary rows and their mandatory context controls."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-portal-request-admission"
E = R / ".cache/p6-full-closure/early-portal-20261113/http-architecture-preflight-v1"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
findings = json.loads((E / "FINDINGS.json").read_bytes())
assert len(findings["findings"]) == 7
assert {row["rule"] for row in findings["findings"]} == {"SCOPE-STREAM"}
files = ["tests/architecture/rules/scope_portal.py", "tests/architecture/test_tripwires.py"]
identities = {name: sha((W / name).read_bytes()) for name in files}
lease_path = E / "ROOT_EXACT_ARCHITECTURE_LEASE.json"
assert not lease_path.exists()
lease_path.write_text(json.dumps({
    "utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "owner": "Root Codex01a1d35d-6f16 / win-naji, same HTTP branch goal, author owns other disjoint4",
    "files": identities,
    "effective_owner": "Linux L12 / brain B11 early portal; FN2 Host/Origin/CSRF, current strict original-token repair",
    "plan_hashes": {name: sha((R / name).read_bytes()) for name in [".cache/brain-design/PLAN.md", ".cache/linux-design/PLAN.md", ".cache/p17-design/PLAN.md"]},
    "finding_scope": findings["findings"],
    "allowed": [
        "Only seven exact identity-owned SCOPE-STREAM browser write-method vocabulary rows in the two named HTTP policy source files",
        "Expose these same rows through exact pinned identity selection; copied/foreign rows remain denied",
        "Wire exact seven rows into existing grant table and only the two raw stream identity enforcement tests with mandatory exact AST context/occurrence guard",
        "Append real-source positive and meaningful source/grant mutation controls; retain every old other function/assertion and all original scanner/restricted grant data",
    ],
    "prohibited": [
        "No scanner rule/match semantics, RESTRICTED_GRANT_RULES, legacy grants, general stream/network/HTTP-send grant, ignored finding or gate waiver",
        "No product edits to the author's four files or old ten; corrected frozen HTTP source must match actual seven findings/context before qualification",
    ],
    "next": "Root source delta/inverse/static plus integrated nonauthor review of corrected HTTP4+Root2 before actual original gates",
    "phase_acceptance": False
}, indent=2) + "\n", encoding="utf-8", newline="\n")
stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
for root, branch in [(W, "codex/p6-portal-request-admission"), (R, "main")]:
    assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=root).strip()
    assert not subprocess.check_output(["git", "status", "--porcelain", "--", "docs/HANDOFF.md"], cwd=root).strip()
    path = root / "docs/HANDOFF.md"
    original = path.read_bytes()
    text = original.decode("utf-8").replace("\r\n", "\n")
    marker = "## Now (current entries only)\n"
    arabic = "## ملخص للمستخدم (Arabic summary for the user)\n"
    paragraphs = text.split("\n\n")
    own = [p for p in paragraphs if p.startswith("ANSWER 2026-11-13") and "TO ROOT / CODEX-P5:" in p]
    assert len(own) == 1
    extra = (
        " Root exactHTTP architecture2 lease CLAIMED BEFORE SOURCE: rules/scope_portal.py +test_tripwires.py only, "
        "seven actual SCOPE-STREAM browsermethod vocabulary findings frozen0c8 source AST d5bfff. "
        "Identity-owned exactrow selector+mandatory literal/count/context checks and meaningfulcopied/foreign/extraHTTP-use mutations; "
        "onlytwo existingrawstreamidentitytests amended toinclude sameowned7, allotheroldfunctions/scanner/restrictedgrants held. "
        "Not an exchange/private-stream/network/send capability or gate waiver; correctedHTTPsource exactfindings/context musthold before qualification. "
        f"Lease ROOT_EXACT_ARCHITECTURE_LEASE.json, claimed{stamp}; integratedsource6/nonauthorreview+actualgatesNEXT."
    )
    text = text.replace(own[0], own[0] + extra, 1)
    lines = text.splitlines()
    found = 0
    for i, line in enumerate(lines):
        if line.startswith("| P6 current-device HTTP admission consumer |"):
            cells = line.split("|")
            cells[2] = " Codex01a1d35d-6f16 / sameHTTPauthor4 + Rootarchitecture2 / win-naji; codex/p6-portal-request-admission "
            cells[3] += " Root exactarchitecture2 CLAIMED: seven browsermethod DATA rows+identity/count/context+mutation controls, scanner/restrictedgrants unchanged. "
            lines[i] = "|".join(cells)
            found += 1
    assert found == 1
    text = ("\n".join(lines) + "\n").replace(arabic, arabic + "\n- حُجز ربط ضوابط المعمارية بألفاظ طرقHTTP السبعة المحددة، مع منع أي صلاحية إرسال أو وصول خاص. تصحيح حماية الطلبات مستمر في ملفاته المنفصلة، وفحصا النطاق الكامل جاريان؛ المرحلة٦ مفتوحة.\n", 1)
    tmp = path.with_name(".HANDOFF.http-architecture-claim.tmp")
    assert not tmp.exists()
    tmp.write_text(text, encoding="utf-8", newline="\n")
    assert path.read_bytes() == original
    os.replace(tmp, path)
    subprocess.run(["git", "add", "--", "docs/HANDOFF.md"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", "Claim exact browser HTTP policy vocabulary and architecture controls"], cwd=root, check=True)
    subprocess.run(["git", "push", "origin", branch], cwd=root, check=True)
print("ROOT_HTTP_ARCHITECTURE2_CLAIMED_SOURCE_UNCHANGED")
