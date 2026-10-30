"""P5 E13 Recon over SimExchange: the loops, the stable reads and the hand-offs."""

from tests.unit.recon.e13_support import not_match, recon_rig


def test_quiet_protected_account_is_consistent_after_two_stable_full_reads() -> None:
    rig = recon_rig()
    first = rig.full(boot=True)
    print(not_match(first))
    print(first.verdicts.ntc, first.verdicts.actions)
    rig.advance_s(1)
    second = rig.full()
    print(not_match(second))
    assert second.consistent
    assert rig.recon.stable()
    assert rig.recon.entries_allowed()
