import sys

sys.path[:0] = ["src", "."]
from tests.unit.control import support as s
from trader.sys.control.authority import AuthorityRefusedError, VoidReason
from trader.sys.control.golive_package import (
    GoLivePackage,
    _hash_body,
    _PackageBody,
    build_golive_package,
)
from trader_domain.canonical_json import canonical_sha256

# 1 replay of the same consent after STOP LIVE
a = s.authority()
p = s.package()
c = s.consent(p)
r1 = a.go_live(consent=c, package=p, actor="HUMAN")
a.void(VoidReason.STOP_LIVE, actor="HUMAN")
try:
    r2 = a.go_live(consent=c, package=p, actor="HUMAN")
    print("1 REPLAY of voided consent re-authorized:", a.live_authorized, r1.lva_id != r2.lva_id)
except AuthorityRefusedError as e:
    print("1 refused", e.reason)

# 2 transient None guard hash voids
a = s.authority()
a.go_live(consent=c, package=p, actor="HUMAN")
a.check_ceilings(
    ceiling_view_sha256=s.CEILING_SHA,
    guard_ceiling_set_sha256=None,
    consent_ceiling_set_sha256=s.CEILING_SHA,
)
print("2 after guard-hash None: live_authorized =", a.live_authorized)
a = s.authority()
a.go_live(consent=c, package=p, actor="HUMAN")
a.check_ceilings(
    ceiling_view_sha256=s.OTHER_SHA,
    guard_ceiling_set_sha256=s.OTHER_SHA,
    consent_ceiling_set_sha256=s.CEILING_SHA,
)
print("2b consent read lags his Save: live_authorized =", a.live_authorized)

# 3 restore a voided record in a new process
a = s.authority()
rec = a.go_live(consent=c, package=p, actor="HUMAN")
a.void(VoidReason.STOP_LIVE, actor="HUMAN")
b = s.authority()
print("3 restore after STOP LIVE in new process:", b.restore(rec, recovery_passed=True), b.live_authorized)

# 4 hand-built package while lock closed
locked = build_golive_package(s.inputs(phases=s.EARLY_PHASES))
print("4 build with early phases:", type(locked).__name__)
fields = dict(
    items=p.items,
    venues=p.venues,
    recon=p.recon,
    policy_profile=p.policy_profile,
    withdrawal_permissions=p.withdrawal_permissions,
    account_fingerprints=p.account_fingerprints,
    ceiling_set_sha256=p.ceiling_set_sha256,
)
forged = GoLivePackage(**fields, sha256=canonical_sha256(_hash_body(_PackageBody(**fields))))
a = s.authority()
a.go_live(consent=s.consent(forged), package=forged, actor="HUMAN")
print("4 go_live accepted a package carrying no lock evidence:", a.live_authorized)
