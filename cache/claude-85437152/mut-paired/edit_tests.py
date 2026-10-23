from pathlib import Path

p = Path("tests/unit/brain/test_paired_eval.py")
s = p.read_text(encoding="utf-8")


def sub(old: str, new: str, count: int = 1) -> None:
    global s
    assert s.count(old) == count, (old, s.count(old))
    s = s.replace(old, new)


sub('''def label_ref(index: int, role: Role = Role.FORECASTER, horizon_s: int = HOUR_S) -> str:
    """The label id of case ``index``: of its prediction (forecasters) or decision (FINAL)."""
    cycle = cycle_id_of(at(index))
    if role in FORECAST_ROLES:
        subject = prediction_id_of(cycle, SYMBOL, PROVIDER, MODEL, role)
    else:
        subject = decision_id_of(episode_id_of(cycle, SYMBOL))''',
'''def label_ref(
    index: int, role: Role = Role.FORECASTER, horizon_s: int = HOUR_S, symbol: str = SYMBOL
) -> str:
    """The label id of case ``index``: of its prediction (forecasters) or decision (FINAL)."""
    cycle = cycle_id_of(at(index))
    if role in FORECAST_ROLES:
        subject = prediction_id_of(cycle, symbol, PROVIDER, MODEL, role)
    else:
        subject = decision_id_of(episode_id_of(cycle, symbol))''')
sub('''    role: Role = Role.FORECASTER,
    horizon_s: int = HOUR_S,
    **changes: Any,
) -> PairedRecord:
    """The run of ``variant``'s card on case ``index``; ``changes`` replace fields."""
    as_of = at(index)
    cycle = cycle_id_of(as_of)
    episode = episode_id_of(cycle, SYMBOL)''',
'''    role: Role = Role.FORECASTER,
    horizon_s: int = HOUR_S,
    symbol: str = SYMBOL,
    **changes: Any,
) -> PairedRecord:
    """The run of ``variant``'s card on case ``index`` of ``symbol``; ``changes`` replace fields.
    A forecaster's request is its card's one call of the cycle, for every symbol of the pack."""
    as_of = at(index)
    cycle = cycle_id_of(as_of)
    episode = episode_id_of(cycle, symbol)''')
sub('''        "symbol": SYMBOL,
        "horizon_s": horizon_s,''', '''        "symbol": symbol,
        "horizon_s": horizon_s,''')
sub('''        "non_card_request_bytes_sha256": sha(f"request-without-card-{index}"),''',
    '''        "non_card_request_bytes_sha256": sha(f"request-without-card-{index}-{symbol}"),''')
sub('''        "later_label_ref": label_ref(index, role, horizon_s) if role in PROBABILITY_ROLES else None,''',
    '''        "later_label_ref": (
            label_ref(index, role, horizon_s, symbol) if role in PROBABILITY_ROLES else None
        ),''')
sub('''    role: Role = Role.FORECASTER,
    horizon_s: int = HOUR_S,
) -> list[PairedRecord]:
    """Both runs of case ``index``: an outcome, or the percents of an answer of the role."""
    runs: list[PairedRecord] = []
    for variant, side in ((BASELINE, baseline), (CANDIDATE, candidate)):
        answer = {Role.FINAL: ENTER, Role.BULL: ADVICE}.get(role, FORECAST)
        if isinstance(side, RunOutcome):
            runs.append(record(index, variant, side, role=role, horizon_s=horizon_s))
        else:
            runs.append(record(index, variant, answer, side, role=role, horizon_s=horizon_s))
    return runs''',
'''    role: Role = Role.FORECASTER,
    horizon_s: int = HOUR_S,
    symbol: str = SYMBOL,
) -> list[PairedRecord]:
    """Both runs of case ``index``: an outcome, or the percents of an answer of the role."""
    runs: list[PairedRecord] = []
    answer = {Role.FINAL: ENTER, Role.BULL: ADVICE}.get(role, FORECAST)
    for variant, side in ((BASELINE, baseline), (CANDIDATE, candidate)):
        outcome, percents = (side, LEANS_UP) if isinstance(side, RunOutcome) else (answer, side)
        runs.append(
            record(index, variant, outcome, percents, role=role, horizon_s=horizon_s, symbol=symbol)
        )
    return runs''')
sub('''    lag_ms: int = 0,
    climatology: ClassCounts = EVEN,
) -> HoldoutLabel:
    """The label of case ``index``, final ``lag_ms`` after its window ends."""
    return HoldoutLabel(
        label_id=label_ref(index, role, horizon_s),''',
'''    lag_ms: int = 0,
    climatology: ClassCounts = EVEN,
    symbol: str = SYMBOL,
) -> HoldoutLabel:
    """The label of case ``index``, final ``lag_ms`` after its window ends."""
    return HoldoutLabel(
        label_id=label_ref(index, role, horizon_s, symbol),''')
sub('''    """The attempt-journal entry of a run."""
    return RunAttempt(role_card_sha256=item.role_card_sha256, request_id=item.request_id)''',
'''    """The attempt-journal entry of a run."""
    return RunAttempt(
        role_card_sha256=item.role_card_sha256,
        episode_id=item.episode_id,
        request_id=item.request_id,
    )''')

sub('''    # The same request of one card on two cases.
    reused = list(records)
    reused[2] = record(1, BASELINE, FORECAST, THIRDS, request_id=records[0].request_id)
    assert refused(PairedRefusal.DUPLICATE, reused, holdout=holdout) == 2
''', '')
sub('''# --- every run counts ---------------------------------------------------------------------------
''', '''def test_one_forecast_call_of_a_cycle_covers_every_symbol_of_its_pack() -> None:
    """A FORECASTER call is one call per card and cycle: two symbols share its request."""
    records = pair(0, THIRDS, LEANS_UP) + pair(0, LEANS_UP, THIRDS, symbol="ETHUSDT")
    assert records[0].request_id == records[2].request_id
    assert records[0].episode_id != records[2].episode_id
    holdout = [label(0, UP), label(0, DOWN, symbol="ETHUSDT")]
    report = evaluate(records, holdout)
    assert (report.cases, scored(report).pairs) == (2, 2)
    # Each symbol's run is its own journal entry: leaving one out is a dropped run.
    journal = [attempt(item) for item in records]
    assert refused(PairedRefusal.UNATTEMPTED, records, holdout=holdout, attempts=journal[:2]) == 2
    assert refused(PairedRefusal.DROPPED, records[:2], holdout=holdout[:1], attempts=journal) == 2


# --- every run counts ---------------------------------------------------------------------------
''')
sub('''    # A record whose run is not in the journal.
    assert refused(PairedRefusal.UNATTEMPTED, records, holdout=holdout, attempts=journal[1:]) == 0
''', '''    # A record whose run is not in the journal.
    assert refused(PairedRefusal.UNATTEMPTED, records, holdout=holdout, attempts=journal[1:]) == 0
    # The failed run was repeated and only the repeat kept: the journal holds the first one.
    retried = list(records)
    retried[2] = record(
        1, BASELINE, FORECAST, THIRDS,
        request_id=request_id_of(cycle_id_of(at(1)), Role.FORECASTER, PROVIDER, 1),
    )  # fmt: skip
    rerun = [*journal, attempt(retried[2])]
    assert refused(PairedRefusal.DROPPED, retried, holdout=holdout, attempts=rerun) == 2
    assert refused(PairedRefusal.DROPPED, retried, holdout=holdout, attempts=journal) == 2
    # The same run journaled twice.
    assert (
        refused(PairedRefusal.DUPLICATE, records, holdout=holdout, attempts=[*journal, journal[2]])
        == 6
    )
''')
sub('''    stranger = RunAttempt(
        role_card_sha256=sha("an unregistered card"), request_id=journal[0].request_id
    )''', '''    stranger = journal[0].model_copy(update={"role_card_sha256": sha("an unregistered card")})''')
p.write_bytes(s.encode("utf-8"))
print("edited")
