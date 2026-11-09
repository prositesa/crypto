
import pytest


def test_pass():
    pass


def test_fail():
    assert 1 == 2


@pytest.mark.skip(reason="planted reason")
def test_skip():
    pass


@pytest.fixture
def broken():
    raise RuntimeError("planted")


def test_error(broken):
    pass


@pytest.mark.xfail(strict=True)
def test_expected():
    assert 1 == 2
