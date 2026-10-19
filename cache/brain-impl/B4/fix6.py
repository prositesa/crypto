from pathlib import Path
p = Path(r"C:/Users/NSDAA/CRYPTO-brain/tests/unit/brain/test_ensemble_properties.py")
t = p.read_text(encoding="utf-8")
start = t.index("# --- the pool ---")
end = t.index("# --- the discussion ---")
pool_part = '''# --- the pool -----------------------------------------------------------------------------------

LOCAL_CAP: Final = Fraction(15, 100)


def oracle(entries: list[PoolForecast], weights: dict[Any, Decimal], w_clim: Decimal) -> Probs:
    """The plan's formula, written out again (identity calibration, the local cap at 0.15)."""
    groups: dict[Any, list[Probs]] = {}
    for entry in entries:
        if counted(entry) and entry.probs is not None:
            groups.setdefault(entry.voter.provider, []).append(entry.probs)
    means = {
        provider: tuple(sum(value[i] for value in values) / len(values) for i in range(3))
        for provider, values in groups.items()
    }
    raw = {provider: Fraction(weights.get(provider, Decimal(0))) for provider in means}
    total = sum(raw.values(), Fraction(0))
    shares = {provider: raw[provider] / total if total else Fraction(0) for provider in means}
    local = shares.get(P.OLLAMA, Fraction(0))
    if local > LOCAL_CAP:
        shares[P.OLLAMA] = LOCAL_CAP
        others = sum((value for key, value in shares.items() if key is not P.OLLAMA), Fraction(0))
        for key in shares:
            if key is not P.OLLAMA and others:
                shares[key] += (local - LOCAL_CAP) * shares[key] / others
    rest = 1 - sum(shares.values(), Fraction(0))
    share = Fraction(w_clim)
    result = [
        share * CLIM[i]
        + (1 - share) * (sum(shares[p] * means[p][i] for p in means) + rest * CLIM[i])
        for i in range(3)
    ]
    return (result[0], result[1], result[2])


@given(st.lists(pool_entries(), max_size=6), weight_maps, st.sampled_from(W_CLIMS))
@example([forecast(P.CLAUDE_CLI, None)], {P.CLAUDE_CLI: Decimal(1)}, Decimal("0.25"))
@example([forecast(P.OLLAMA, probs(8, 1, 1))], {P.OLLAMA: Decimal(1)}, Decimal(0))
def test_c_d_the_pool_is_the_oracle_and_abstains_or_stale_answers_are_absent(
    entries: list[PoolForecast], weights: dict[Any, Decimal], w_clim: Decimal
) -> None:
    result = pool(entries, weights, CLIM, w_clim, subject=SUBJECT)
    assert result.probs == oracle(entries, weights, w_clim)
    assert sum(result.probs) == 1
    kept = [entry for entry in entries if counted(entry)]
    assert pooled_bytes(entries, weights, w_clim) == pooled_bytes(kept, weights, w_clim)
    voters = {entry.voter.provider for entry in kept}
    assert {member.provider for member in result.members} == voters
    assert result.ok_voters == len(voters)


@given(
    st.lists(pool_entries(), max_size=6).flatmap(st.permutations),
    weight_maps,
    st.sampled_from((Decimal(1), Decimal("0.5"), Decimal("0.25"), Decimal("0.1"))),
)
def test_neither_the_order_of_the_answers_nor_a_common_weight_factor_changes_a_byte(
    entries: list[PoolForecast], weights: dict[Any, Decimal], factor: Decimal
) -> None:
    scaled = {provider: weight * factor for provider, weight in weights.items()}
    assert pooled_bytes(entries, scaled, Decimal("0.25")) == pooled_bytes(
        sorted(entries, key=repr), weights, Decimal("0.25")
    )


@given(
    st.dictionaries(st.sampled_from(POOL_PROVIDERS), parts, max_size=5),
    weight_maps,
    st.sampled_from(W_CLIMS),
)
def test_two_accounts_of_one_provider_vote_once(
    answers: dict[Any, Probs], weights: dict[Any, Decimal], w_clim: Decimal
) -> None:
    single = [forecast(provider, value) for provider, value in answers.items()]
    doubled = single + [
        forecast(provider, value, account=ACCOUNT_2) for provider, value in answers.items()
    ]
    once = pool(single, weights, CLIM, w_clim, subject=SUBJECT)
    twice = pool(doubled, weights, CLIM, w_clim, subject=SUBJECT)
    assert twice.probs == once.probs
    assert [(m.provider, m.weight) for m in twice.members] == [
        (m.provider, m.weight) for m in once.members
    ]


'''
t = t[:start] + pool_part + t[end:]
# discussion: merge a, b, d, f into one; c with permutation
dstart = t.index("@given(discussions)\ndef test_a_no_ok_final")
dend = t.index("@given(discussions)\ndef test_e_when")
merged = '''@given(discussions)
def test_a_b_d_directions_trace_to_an_ok_final_and_abstains_are_never_stances(
    answers: list[RoleAnswer],
) -> None:
    result = discussion_outcome(answers, pack_ref=PACK_REF, symbol=SYMBOL)
    finals = [answer for answer in answers if answer.role is Role.FINAL and counts(answer)]
    # (a) no OK FINAL answer, no direction (and no decision at all).
    if not finals:
        assert result.direction is None
        assert result.kind is OutcomeKind.NO_DECISION
    # (b) a direction is the action of the one OK FINAL answer, and its source is FINAL.
    if result.direction is not None:
        assert len(finals) == 1
        assert result.final is not None
        assert result.final.request_id == finals[0].request_id
        assert getattr(finals[0].answer, "action", None) is result.direction
        assert result.source is DecisionSource.FINAL
    # (d) the votes are the counted advisors' own stances; an ABSTAIN is none of them.
    assert all(vote.stance is not Stance.ABSTAIN for vote in result.votes)
    if result.kind is OutcomeKind.DECIDED:
        expected = Counter(
            (answer.role, answer.provider, getattr(answer.answer, "stance", None))
            for answer in answers
            if answer.role is not Role.FINAL and counts(answer)
        )
        assert Counter((v.role, v.provider, v.stance) for v in result.votes) == expected


@given(discussions.flatmap(st.permutations))
def test_c_removing_abstains_or_reordering_changes_no_byte_of_the_decision(
    answers: list[RoleAnswer],
) -> None:
    kept = [answer for answer in answers if not is_abstain(answer)]
    assert outcome_bytes(answers) == outcome_bytes(sorted(kept, key=repr))


'''
t = t[:dstart] + merged + t[dend:]
# remove the separate f and permutation tests, then put f's check into the merged test
fstart = t.index("@given(discussions)\ndef test_f_a_standing")
fend = t.index("@given(discussions, st.text(max_size=60))")
t = t[:fstart] + t[fend:]
ostart = t.index("@given(discussions.flatmap(st.permutations))\ndef test_the_order_of_the_answers_changes_no_byte_of_the_decision")
t = t[:ostart].rstrip() + "\n"
t = t.replace('''        assert Counter((v.role, v.provider, v.stance) for v in result.votes) == expected


@given(discussions.flatmap''', '''        assert Counter((v.role, v.provider, v.stance) for v in result.votes) == expected
        # (f) a standing RISK veto is the SYSTEM's NO_TRADE, whatever the majority says.
        assert (result.source is DecisionSource.SYSTEM) == vetoed(answers)
        if vetoed(answers):
            assert result.direction is None


@given(discussions.flatmap''')
# move vetoed() above the merged test
vstart = t.index("def vetoed(answers")
vend = t.index("@given(discussions, st.text(max_size=60))")
vblock = t[vstart:vend]
t = t[:vstart] + t[vend:]
anchor = "@given(discussions)\ndef test_a_b_d"
t = t.replace(anchor, vblock + anchor)
p.write_text(t, encoding="utf-8", newline="\n")
print("ok")
