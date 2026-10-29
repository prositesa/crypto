

def sent_reply(status: int, headers: dict[str, str], body: str = '{"code":-1003}') -> GateOutcome:
    sent = SentAnswer(status=status, rate_headers=headers, body=body, sign_ts=1)
    return replace(refusal(), outcome=GateOutcomeKind.SENT, refusal=None, sent=sent)


@pytest.mark.parametrize("status", [418, 429])
def test_gate_returned_retry_after_reaches_the_classified_wait(status: int) -> None:
    reply = sent_reply(status, {"Retry-After": "37", "x-mbx-used-weight-1m": "2400"})
    result = classify_gate_reply(ContractVenue.USD_M, reply, request_id="SYNTHETIC_E8")
    assert result.http_status == status
    assert result.retry_after_s == 37


@pytest.mark.parametrize(
    ("status", "headers"),
    [
        (429, {}),
        (429, {"retry-after": "soon"}),
        (429, {"retry-after": "1" * 10}),
        (200, {"retry-after": "37"}),
        (400, {"retry-after": "37"}),
    ],
)
def test_wait_is_never_guessed_or_taken_from_other_answers(
    status: int, headers: dict[str, str]
) -> None:
    reply = sent_reply(status, headers)
    result = classify_gate_reply(ContractVenue.USD_M, reply, request_id="SYNTHETIC_E8")
    assert result.retry_after_s is None
