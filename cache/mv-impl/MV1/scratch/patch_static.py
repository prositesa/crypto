"""MV1 scratch: empty PENDING_MV1 of test_venue_static and add RSK-7 to test_risk_static."""

from pathlib import Path


def patch(path: str, reps: list[tuple[str, str]]) -> None:
    p = Path(path)
    s = p.read_bytes().decode("utf-8")
    for old, new in reps:
        assert s.count(old) == 1, (path, old[:80])
        s = s.replace(old, new)
    p.write_bytes(s.encode("utf-8"))


patch(
    "tests/architecture/test_venue_static.py",
    [
        (
            """    VEN-1  a binary branch over ``ContractVenue`` (a comparison ``is``, ``is not``, ``==``, ``!=``,
           ``in`` or ``not in`` with a member, or a ``case`` pattern of a member) outside
           ``GUARDED_BRANCHES``, or inside it without a ``require_binance_segment`` call on the
           compared value on an earlier line of the same function. ``PENDING_MV1`` names the two
           branches of the Phase 4 risk inputs that task MV1 replaces with a total table (MV0 may
           not edit a Phase 4 risk file); they need no guard until then.""",
            """    VEN-1  a binary branch over ``ContractVenue`` (a comparison ``is``, ``is not``, ``==``, ``!=``,
           ``in`` or ``not in`` with a member, or a ``case`` pattern of a member) outside
           ``GUARDED_BRANCHES``, or inside it without a ``require_binance_segment`` call on the
           compared value on an earlier line of the same function. (Task MV1 replaced the two
           branches of the Phase 4 risk inputs by the total per-segment table
           ``risk_inputs._SEGMENT_RULES``; no branch is pending any more.)""",
        ),
        (
            """# The two branches of the Phase 4 risk inputs that task MV1 replaces (plan K1, K2; MV0 "Must NOT"
# edit a Phase 4 risk file). MV1 empties this table.
PENDING_MV1: Final = frozenset(
    {
        (_RISK_INPUTS, "InstrumentRiskSpec._venue_problems"),
        (_RISK_INPUTS, "InstrumentRiskSpec.is_inverse"),
    }
)
""",
            "",
        ),
        (
            """        (_RESTMETER, "_HOSTS"),
        # Phase 4 R3: task MV1 turns it into the total per-segment table
        (_RISK_INPUTS, "_FAMILIES_OF_VENUE"),
    }
)""",
            """        (_RESTMETER, "_HOSTS"),
    }
)""",
        ),
        (
            """        site = (label, scope)
        if site in PENDING_MV1:
            continue
        if site not in GUARDED_BRANCHES:""",
            """        site = (label, scope)
        if site not in GUARDED_BRANCHES:""",
        ),
        (
            """    assert (GUARDED_BRANCHES | PENDING_MV1) - seen == set()
    assert len(GUARDED_BRANCHES) == 14  # plan check K1""",
            """    assert GUARDED_BRANCHES - seen == set()
    assert len(GUARDED_BRANCHES) == 14  # plan check K1


def test_the_risk_inputs_branch_on_no_segment() -> None:
    \"\"\"Task MV1: the Phase 4 risk inputs read the total per-segment table, never a member.\"\"\"
    tree = ast.parse(PROJECT_ROOT.joinpath(_RISK_INPUTS).read_bytes())
    assert list(_branches(tree)) == []
    assert set(risk_inputs._SEGMENT_RULES) == set(ContractVenue)""",
        ),
        (
            """from trader_domain import contract_family, venues
""",
            """from trader_domain import contract_family, risk_inputs, venues
""",
        ),
        (
            """    assert {segment for segment, _ in contract_family._RULES} == every
""",
            """    assert {segment for segment, _ in contract_family._RULES} == every
    assert set(risk_inputs._SEGMENT_RULES) == every
""",
        ),
        (
            """        contract_family._QUANTITY_UNITS,
        contract_family._SEGMENT_SIZES,
    ):""",
            """        contract_family._QUANTITY_UNITS,
        contract_family._SEGMENT_SIZES,
        risk_inputs._SEGMENT_RULES,
    ):""",
        ),
    ],
)
print("ok")
