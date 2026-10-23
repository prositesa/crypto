import pytest


def boom() -> int:
    raise ValueError("x")


def ok() -> int:
    return 1


def refused(action):
    with pytest.raises(KeyError) as caught:
        action()
    return caught.value


def test_first_char_highlight() -> None:
    boom() + ok()


def test_later_highlight() -> None:
    value = ok() + boom()
    assert value


def test_with_header() -> None:
    refused(lambda: None)


def test_trailing_spaces() -> None:
    boom() + ok()   
