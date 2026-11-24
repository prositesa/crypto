"""Refresh the actual four manifest rows and measured same-commit coordination."""
import hashlib
import re
import tomllib
from pathlib import Path

W = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-default-portal-ca-01a20b61")
PRODUCT = ("src/trader_safebox/gate/portal.py", "src/trader_safebox/vault/tls_ca.py",
    "src/trader_safebox/sbx.py", "src/trader_safebox/mail/data/templates.toml")
manifest = W / "src/trader_safebox/data/MANIFEST.toml"
raw = manifest.read_bytes()
for name in PRODUCT:
    pattern = rb'(path = "' + re.escape(name.encode()) + rb'"\nkind = "FILE"\nsha256 = ")([0-9a-f]{64})(")'
    if len(list(re.finditer(pattern, raw))) != 1:
        raise RuntimeError("manifest exact row missing: " + name)
    raw = re.sub(pattern, lambda m: m[1] + hashlib.sha256((W / name).read_bytes()).hexdigest().encode() + m[3], raw)
rows = tomllib.loads(raw.decode())["file"]
for row in rows:
    name = row["path"]
    if Path(name).name.startswith("bootstrap") and name.endswith(".toml"):
        raise RuntimeError("protected config must not be read")
    if hashlib.sha256((W / name).read_bytes()).hexdigest() != row["sha256"]:
        raise RuntimeError("actual manifest mismatch: " + name)
manifest.write_bytes(raw)
hf = W / "docs/HANDOFF.md"
text = hf.read_text(encoding="utf-8")
anchor = "# HANDOFF: current work\n\n"
row = (
    "- **P6-DEFAULT-PORTAL-ISSUER-OUTBOX-FD-SOURCE-MILESTONE-20261124:** Source16 first8 paths "
    "now compose existing bound1010 TlsCa into original root-only PortalLeaf, closed publicCA "
    "readonly variant on SAMEverb, originalP256/profile/rate24h, sameCSR publicreply recovery, "
    "atomic ledger+actualOutbox receipt/due21d and defaultPortal inheritedFD7→anonymous1002SSL. "
    "No privateCA export/recreate/truststore/newpeer/verb/authority. OriginalRootAF_UNIX/PA1/"
    "SO_PEERCRED1010 supplies channel authority independently of fetchedCA; Root client/watch "
    "tail isstillOPEN. Actualb9b causalRED2/PASS1 archive8e22 retained; FD682RED4/PASS1 "
    "archive63d9 isINFRA UID1000 mismatch only, notproductFD cause. Genuine4 Root→1002FD controls "
    "are now explicitly native-required helperAPI run_native_fd7_controls, never ordinary x86 "
    "pytest pass/skip; Graph8 owner will compose SAMEfixedcase afterreview/x86gates. Firstsource "
    "milestone static6/MF342 and focusedLinux after controls/review pendingproof; notSource16/"
    "default/native/phase/release/deploy acceptance. ProductionbudgetsNone untilmeasure.\n\n"
)
if text.count(anchor) != 1 or "P6-DEFAULT-PORTAL-ISSUER-OUTBOX-FD-SOURCE-MILESTONE-20261124" in text:
    raise RuntimeError("exact one-time source milestone anchor refused")
hf.write_text(text.replace(anchor, anchor + row, 1), encoding="utf-8", newline="\n")
ledger = W / "docs/spec/mistakes-ledger.md"
text = ledger.read_text(encoding="utf-8")
anchor = "# Mistakes ledger: what went wrong, what it cost, what now prevents it\n\n"
lesson = (
    "## 2026-11-24 — Default Portal CA composition and native credential test boundaries\n\n"
    "Measured exact product-heldb9b Linux RED2/PASS1 (8e22d476): bound default never supplied "
    "its existing vault CA issuer; a lost issued public reply became RATE on the same CSR. "
    "Compose the original PortalLeaf from the native bound vault owner, retain the original "
    "fixed profile/rate and persist public CSR/leaf recovery in the same ledger transaction "
    "as its real Outbox receipt. Read existing public CA through the same root-only verb "
    "without issuance/write; native1010 Unix peer authentication is independent of fetched "
    "certificate data, and no Root CA/truststore is created. Native FD baseline682 measured "
    "four UID1000-vsRoot0 harness failures (63d9d9a9), not a product defect or native result. "
    "Do not invent privileged Docker flags or mock UIDs for credential credit. The first-slice "
    "proof enforces that the four genuine Root→1002 cases are a fixed official-native helper "
    "API, not ordinary pytest entries; the existing native graph owns their later dispatch. "
    "Root persistent leafkey stays0600, privateCA stays1010; inherited Root0400 read capability "
    "does not permit a /procfd reopen after UIDdrop, so default Portal reads its actualFD7 "
    "into short-lived anonymous1002 SSL staging and retires both FDs. Raw archives/first "
    "failures and existing Source43 review are retained. WholeRootwatch/default/native/time/"
    "trust/phase acceptance remains open.\n\n"
)
if text.count(anchor) != 1:
    raise RuntimeError("ledger anchor moved")
ledger.write_text(text.replace(anchor, anchor + lesson, 1), encoding="utf-8", newline="\n")
print("actual manifest342 and same-commit measured coordination prepared")
