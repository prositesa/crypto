"""Every engineering cap of the stream seam: the cap is accepted, one more is refused (Phase 3).

The reviews of 2026-10-10 found the boundary mutants of this module alive (``MAX_ORIGIN_CHARS`` off
by one, ``MAX_REQUEST_ID`` 2**63-1 instead of 2**53-1, the deadline and close-code ranges): the
tests used the NAMED constants on both sides, so a changed constant moved the test with it. The
numbers below are literals, on purpose; the constants are asserted equal to them first.
"""

import pytest

from trader_domain import stream_seam as seam
from trader_domain.stream_seam import (
    CloseInfo,
    CloseInitiator,
    ControlMethod,
    StreamControl,
    StreamDeadlines,
    StreamFault,
    StreamFaultClass,
    StreamFaultPhase,
    StreamFaultReason,
    normalize_stream_origin,
)

LABEL = 63


def origin_of_length(total: int) -> str:
    """A valid ``wss`` origin of exactly ``total`` characters (labels of at most 63 letters)."""
    host_length = total - len("wss://")
    labels: list[str] = []
    remaining = host_length
    while remaining > 0:
        take = min(LABEL, remaining)
        labels.append("a" * take)
        remaining -= take + 1  # the dot after this label
    host = ".".join(labels)
    assert len(host) == host_length
    return f"wss://{host}"


def test_the_named_caps_are_the_documented_numbers() -> None:
    assert seam.MAX_PARAMS_PER_FRAME == 50
    assert seam.MAX_PARAM_CHARS == 128
    assert seam.CONTROL_FRAMES_PER_SECOND == 4
    assert seam.MAX_CONTROL_FRAMES_PER_SECOND == 10
    assert (seam.MIN_REQUEST_ID, seam.MAX_REQUEST_ID) == (1, 2**53 - 1)
    assert seam.MAX_DETAIL_CHARS == 120
    assert seam.MAX_ORIGIN_CHARS == 255
    assert (seam.MIN_DEADLINE_MS, seam.MAX_DEADLINE_MS) == (100, 120_000)
    assert (seam.DEFAULT_CONNECT_MS, seam.DEFAULT_CLOSE_MS) == (10_000, 2_000)
    assert (seam.MIN_HTTP_STATUS, seam.MAX_HTTP_STATUS) == (100, 599)
    assert (seam.MIN_REDIRECT_STATUS, seam.MAX_REDIRECT_STATUS) == (300, 399)
    assert (seam.MIN_CLOSE_CODE, seam.MAX_CLOSE_CODE) == (1000, 4999)


def test_an_origin_of_255_characters_is_accepted_and_one_more_is_refused() -> None:
    assert len(normalize_stream_origin(origin_of_length(255))) == 255
    with pytest.raises(ValueError, match="too long"):
        normalize_stream_origin(origin_of_length(256))


@pytest.mark.parametrize("request_id", [1, 2**53 - 1])
def test_a_request_id_at_the_bounds_is_accepted(request_id: int) -> None:
    assert StreamControl(ControlMethod.LIST_SUBSCRIPTIONS, (), request_id).request_id == request_id


@pytest.mark.parametrize("request_id", [0, 2**53, 2**63 - 1, 2**63])
def test_a_request_id_beyond_the_bounds_is_refused(request_id: int) -> None:
    with pytest.raises(ValueError, match="out of range"):
        StreamControl(ControlMethod.LIST_SUBSCRIPTIONS, (), request_id)


def test_a_frame_of_50_names_of_128_characters_is_accepted_and_one_more_of_either_is_refused() -> (
    None
):
    longest = "a" * 128
    assert len(StreamControl(ControlMethod.SUBSCRIBE, (longest,) * 50, 1).params) == 50
    with pytest.raises(ValueError, match="1 to 50"):
        StreamControl(ControlMethod.SUBSCRIBE, (longest,) * 51, 1)
    with pytest.raises(ValueError, match="empty or longer than 128"):
        StreamControl(ControlMethod.SUBSCRIBE, ("a" * 129,), 1)
    with pytest.raises(ValueError, match="empty or longer than 128"):
        StreamControl(ControlMethod.SUBSCRIBE, ("",), 1)


@pytest.mark.parametrize("milliseconds", [100, 120_000])
def test_a_deadline_at_the_bounds_is_accepted(milliseconds: int) -> None:
    deadlines = StreamDeadlines(connect_ms=milliseconds, close_ms=milliseconds)
    assert (deadlines.connect_ms, deadlines.close_ms) == (milliseconds, milliseconds)


@pytest.mark.parametrize("milliseconds", [0, 99, 120_001])
@pytest.mark.parametrize("which", ["connect_ms", "close_ms"])
def test_a_deadline_beyond_the_bounds_is_refused(which: str, milliseconds: int) -> None:
    values = {"connect_ms": 1_000, "close_ms": 1_000, which: milliseconds}
    with pytest.raises(ValueError, match=f"{which} is out of range"):
        StreamDeadlines(**values)


@pytest.mark.parametrize("code", [1000, 4999])
def test_a_close_code_at_the_bounds_is_accepted(code: int) -> None:
    assert CloseInfo(code, CloseInitiator.PEER, clean=True).code == code


@pytest.mark.parametrize("code", [0, 999, 5000])
def test_a_close_code_beyond_the_bounds_is_refused(code: int) -> None:
    with pytest.raises(ValueError, match="code is out of range"):
        CloseInfo(code, CloseInitiator.PEER, clean=False)


@pytest.mark.parametrize("code", [1000, 4999])
def test_a_fault_with_a_close_code_at_the_bounds_is_accepted(code: int) -> None:
    fault = StreamFault(
        StreamFaultPhase.LIVE,
        StreamFaultClass.SERVER_CLOSE,
        StreamFaultReason.SERVER_CLOSE_CODE,
        close_code=code,
    )
    assert fault.close_code == code


@pytest.mark.parametrize("code", [999, 5000])
def test_a_fault_with_a_close_code_beyond_the_bounds_is_refused(code: int) -> None:
    with pytest.raises(ValueError, match="close_code is out of range"):
        StreamFault(
            StreamFaultPhase.LIVE,
            StreamFaultClass.SERVER_CLOSE,
            StreamFaultReason.SERVER_CLOSE_CODE,
            close_code=code,
        )


@pytest.mark.parametrize("status", [400, 599])
def test_a_refusal_with_an_http_status_at_the_bounds_is_accepted(status: int) -> None:
    fault = StreamFault(
        StreamFaultPhase.HANDSHAKE,
        StreamFaultClass.REFUSED,
        StreamFaultReason.HTTP_STATUS,
        http_status=status,
    )
    assert fault.http_status == status


@pytest.mark.parametrize("status", [99, 600])
def test_a_refusal_with_an_http_status_beyond_the_bounds_is_refused(status: int) -> None:
    with pytest.raises(ValueError, match="http_status is out of range"):
        StreamFault(
            StreamFaultPhase.HANDSHAKE,
            StreamFaultClass.REFUSED,
            StreamFaultReason.HTTP_STATUS,
            http_status=status,
        )


@pytest.mark.parametrize(
    ("status", "redirect"), [(299, False), (300, True), (399, True), (400, False)]
)
def test_a_redirect_is_exactly_the_300_range(status: int, redirect: bool) -> None:
    def make() -> StreamFault:
        return StreamFault(
            StreamFaultPhase.HANDSHAKE,
            StreamFaultClass.REFUSED,
            StreamFaultReason.REDIRECT_REFUSED,
            http_status=status,
        )

    if redirect:
        assert make().http_status == status
    else:
        with pytest.raises(ValueError, match="REDIRECT_REFUSED carries a 3xx status"):
            make()


def test_a_fault_detail_is_cut_at_120_characters() -> None:
    fault = StreamFault(
        StreamFaultPhase.LIVE,
        StreamFaultClass.PROTOCOL,
        StreamFaultReason.BAD_FRAME,
        "x" * 121,
    )
    assert fault.detail == "x" * 120
