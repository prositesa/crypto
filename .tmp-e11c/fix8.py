from pathlib import Path


def edit(path: str, pairs: list[tuple[str, str]]) -> None:
    p = Path(path)
    s = p.read_text()
    for a, b in pairs:
        assert s.count(a) == 1, (path, a[:70])
        s = s.replace(a, b, 1)
    p.write_text(s)


edit(
    "tests/unit/execution/test_rc_ft.py",
    [
        (
            '''def test_rc_ft20_double_dispatch_of_one_intent_is_one_post(tmp_path: Path) -> None:
    """RC-FT20: concurrent and repeated submits of one ti_ id answer RISK.DUPLICATE_INTENT,
    before and after a restart; one POST. The leak repair (O11) is reconciliation's."""
    with store_rig(tmp_path) as rig:
        intent = sim_entry(0)[0]
        engine = rig.engine()
''',
            '''def test_rc_ft20_a_repeat_of_one_ti_id_never_reaches_the_admission(tmp_path: Path) -> None:
    """RC-FT20: a repeated submit of one ti_ id answers RISK.DUPLICATE_INTENT from the durable
    row, before and after a restart, without reaching risk or the venue; one POST."""
    with store_rig(tmp_path) as rig:
        intent = sim_entry(0)[0]
        engine = rig.engine()
        assert submit(engine, intent, rig.deadline()).status is ExecStatus.UNKNOWN_OUTCOME
        for restart in (False, True):
            current = rig.engine() if restart else engine
            assert rig.admission is not None
            # A re-admission would answer this refusal: the durable row answers first.
            rig.admission.refusal = RiskCode.LIMIT_LEVERAGE
            repeat = submit(current, intent, rig.deadline())
            assert (repeat.status, repeat.code) == (
                ExecStatus.DUPLICATE,
                RiskCode.DUPLICATE_INTENT,
            )
            assert rig.admission.admits == ([] if restart else [intent.intent_id])
        assert posts(rig) == [stored(rig).client_id]


def test_rc_ft20_double_dispatch_of_one_intent_is_one_post(tmp_path: Path) -> None:
    """RC-FT20: twenty concurrent submits of one ti_ id give one admission and one POST. The
    leak repair (O11) is reconciliation's."""
    with store_rig(tmp_path) as rig:
        intent = sim_entry(0)[0]
        engine = rig.engine()
''',
        ),
        (
            '''        assert rig.admission.admits == [intent.intent_id]
        for restart in (False, True):
            current = rig.engine() if restart else engine
            assert rig.admission is not None
            # A re-admission would answer this refusal: the durable row answers first.
            rig.admission.refusal = RiskCode.LIMIT_LEVERAGE
            repeat = submit(current, intent, rig.deadline())
            assert (repeat.status, repeat.code) == (
                ExecStatus.DUPLICATE,
                RiskCode.DUPLICATE_INTENT,
            )
            assert rig.admission.admits == ([] if restart else [intent.intent_id])
        assert posts(rig) == [stored(rig).client_id]
''',
            '''        assert rig.admission.admits == [intent.intent_id]
        assert posts(rig) == [stored(rig).client_id]
''',
        ),
    ],
)

p = Path("tests/unit/execution/test_engine_preconditions.py")
s = p.read_text()
marker = "    # A refusing admission makes any precondition bypass visible as another code.\n"
for old in (
    "    engine = current.engine()\n    report = submit(engine, ai, current.deadline())\n",
    "        engine = current.engine()\n        report = submit(engine, intent, current.deadline())\n",
):
    assert s.count(old) == 1, old
    indent = old[: len(old) - len(old.lstrip())]
    new = old.replace(
        "engine = current.engine()\n",
        "engine = current.engine()\n"
        + indent
        + marker.strip()
        + "\n"
        + indent
        + "assert current.admission is not None\n"
        + indent
        + "current.admission.refusal = RiskCode.LIMIT_LEVERAGE\n",
        1,
    )
    s = s.replace(old, new, 1)
old = "    current.occupancy = Unavailable()\n    intent = sim_entry(0)[0]\n    report = submit(current.engine(), intent, current.deadline())\n"
assert s.count(old) == 1
s = s.replace(
    old,
    "    current.occupancy = Unavailable()\n    intent = sim_entry(0)[0]\n    engine = current.engine()\n"
    "    assert current.admission is not None\n"
    "    current.admission.refusal = RiskCode.LIMIT_LEVERAGE  # a bypass shows another code\n"
    "    report = submit(engine, intent, current.deadline())\n",
    1,
)
p.write_text(s)
print("ok")
