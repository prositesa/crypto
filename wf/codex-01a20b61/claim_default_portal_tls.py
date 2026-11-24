"""Claim the exact released Source16 slice on its disjoint branch before source writes."""
import hashlib
import json
import os
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61"
BASE = "a4ab09c10644d54434e234ac699ab24e96ff8d07"
OLD = "3a1850653ae8427754d727727fb45229eefcfbbb"
LEASE = "a09e2d448e5b09a6f7572310525deba44c1333ed"
BRANCH = "codex/p6-default-portal-ca-01a20b61"
PATHS = (
    "src/trader_safebox/gate/portal.py", "src/trader_safebox/vault/tls_ca.py",
    "src/trader_safebox/sbx.py", "src/trader_safebox/data/MANIFEST.toml",
    "tests/unit/safebox/test_default_portal_ca.py", "src/trader_safebox/mail/data/templates.toml",
    "src/trader_dash/server.py", "tests/unit/dash/test_server_inherited_tls.py",
    "deploy/router/supervisor.py", "deploy/router/supervisor_image.py", "deploy/router/portal_tls.py",
    "deploy/router/Dockerfile", "scripts/deploy/build_image_context.py",
    "tests/unit/deploy/test_portal_tls.py", "tests/unit/deploy/test_image_context.py",
    "tests/unit/deploy/test_brain_clock_daemon_relay.py",
)


def git(*args):
    return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True,
                          env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}).stdout


def main():
    if git("rev-parse", "HEAD").decode().strip() != BASE or git("branch", "--show-current").decode().strip() != BRANCH:
        raise RuntimeError("exact disjoint branch/base required")
    if git("status", "--porcelain=v1", "--untracked-files=all", "--", ".", ":!bootstrap*.toml", ":!**/bootstrap*.toml"):
        raise RuntimeError("claim starts clean")
    lease = git("show", LEASE + ":docs/HANDOFF.md")
    if b"P6-DEFAULT-PORTAL-TLS-SOURCE16-LEASE-20261124" not in lease or len(PATHS) != 16:
        raise RuntimeError("durable exact lease absent")
    for path in PATHS[:3]:
        if git("show", OLD + ":" + path) != (W / path).read_bytes():
            raise RuntimeError("issuer original changed: " + path)
    files = {path: hashlib.sha256((W / path).read_bytes()).hexdigest() for path in PATHS if (W / path).exists()}
    files["scripts/linux_gate.py"] = hashlib.sha256((W / "scripts/linux_gate.py").read_bytes()).hexdigest()
    if b'mode = 0o555 if name == "brain_account_homes.py" else 0o644' not in (W / "deploy/router/supervisor_image.py").read_bytes():
        raise RuntimeError("IMAGE prior Mode0555 absent")
    builder = (W / "scripts/deploy/build_image_context.py").read_bytes()
    if b"release_distribution" not in builder:
        raise RuntimeError("coherent four-name builder ABI absent")
    row = (
        "- **P6-DEFAULT-PORTAL-TLS-BRANCH-SOURCE16-CLAIM-20261124:** Codex p6_activation_pipeline, "
        "session01a20b61-2815-7c51-a5d5-1665b95fbec3 / win-naji claims exactly Root maina09e2d "
        "SOURCE16 on new codex/p6-default-portal-ca-01a20b61 from actuala4ab09. Original3a issuer3 "
        "bytes match; current Source43/currentbuilder4/Source8/Gate and Mode0555 held. Claimcommit "
        "then normalSync before source. First actual default gap is selfsigned3650/portal_caNone; "
        "CACHE issuer+Outbox/FD7 static6 ready only, runtimeUNRUN. Implement original bound CA issuer, "
        "Root0600 CSR, same Root Supervisor owner/watch, leaf-onlyFD7/anonymous1002 SSL, renew30d/due21d; "
        "no CA recreation/privateCA export/new supervisor/trust/Approval/STATE/financial/Gate/helper edits. "
        "Production budgets stayNone pendingmeasure; whole/default/native/phase/release/deploy OPEN.\n\n"
    )
    hf = W / "docs/HANDOFF.md"
    text = hf.read_text(encoding="utf-8")
    anchor = "# HANDOFF: current work\n\n"
    if text.count(anchor) != 1:
        raise RuntimeError("HANDOFF anchor moved")
    hf.write_text(text.replace(anchor, anchor + row, 1), encoding="utf-8", newline="\n")
    subprocess.run(["C:/Python314/python.exe", "-I", str(C / "_wf/codex-01a20b61/checked_commit.py"),
                    "--repo", str(W), "--expected-head", BASE, "--message", "docs: claim original default Portal TLS Source16",
                    "--push", BRANCH, "docs/HANDOFF.md"], cwd=C, check=True)
    head = git("rev-parse", "HEAD").decode().strip()
    (O / "tracked-claim.json").write_text(json.dumps({"base": BASE, "claim_head": head, "branch": BRANCH,
        "worktree": str(W), "lease": LEASE, "paths": PATHS, "original_sha256": files,
        "issuer3_same_as_3a": True, "source_writes": 0}, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"claim_head": head, "paths": len(PATHS), "source_writes": 0}))


if __name__ == "__main__":
    main()
