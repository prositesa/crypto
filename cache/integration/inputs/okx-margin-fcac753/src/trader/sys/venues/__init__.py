"""Venues: the per-venue composition of core (VenueRegistry) and its start sequence.

Owner document: the multi-venue plan of 2026-10-16, .cache/mv-design/PLAN.md (section 4.2
    "trader/sys/venues/: VenueRegistry, VenueSupervisor", section 4.3, rule MV-0 of 4.4, tasks
    MV21 and MV22), with the start sequence of .cache/p5-design/PLAN.md 7.6 and its AMENDMENT 4
    (E4 locks per venue and symbol, E11 RateGovernor and K3 per VenueId, E13 S5-S8 per venue in
    parallel, E17 the registry's composition).
Filled in: the multi-venue build, task MV21 (library part): ``registry`` (VenueRegistry,
    VenueBundle, build_registry and the per-venue parts) and ``start`` (the per-venue start
    sequence over the existing E13 Recon and RepairExecutor). The service composition that
    builds the registry at boot is E17's; MV22 adds the VenueSupervisor here.
Step 1b adds nothing here unless the phase above names Phase 1.

Bounds that hold for every line of code here: tests/architecture/rules/scope_mv.py lists this
package (``MV_PACKAGES``) and grants it one exact row (the reserved class name VenueRegistry); the
import contract AR-P-05-TRADEFACE keeps every private trade face and user stream out of it (only
``trader.sys.service`` composes them), so the registry holds ports the service hands in and
never builds an adapter, a signer or a request.
"""
