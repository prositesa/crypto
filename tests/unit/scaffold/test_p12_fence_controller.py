"""Candidate workflow classifier controls; no product or live workflow is replaced."""

import hashlib
import runpy
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryFile
from typing import Any

import pytest

ASSETS = Path(__file__).resolve().parents[2] / "fixtures" / "p12_workflow_guards"


@pytest.fixture(scope="module")
def classifier() -> Any:
    path = ASSETS / "fence_guard.py.txt"
    compile(path.read_text(encoding="utf-8"), str(path), "exec")
    # The actual CLI configures its output encoding; give it its own real stream.
    with TemporaryFile(mode="w+", encoding="utf-8") as output, redirect_stdout(output):
        return runpy.run_path(str(path), run_name="p12_fence_controller")["count_tokens"]


def test_actual_worker_cli_is_data_projection(classifier: Any) -> None:
    source = (ASSETS / "worker_cli.py.txt").read_text(encoding="utf-8")
    result = classifier("src/trader_lab/__main__.py", source)
    assert result.parse_error is None
    assert result.plain["vars()"] == 0
    assert result.real["vars()"] == 1


CLI = """import argparse
from package.request import WorkerRequest
def request(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument('--count', type=int, required=True)
    args = parser.parse_args(argv)
    values = vars(args)
    return WorkerRequest.model_validate(values)
"""


def test_aliases_of_actual_argparse_factory_remain_data(classifier: Any) -> None:
    source = CLI.replace("import argparse", "from argparse import ArgumentParser as Parser")
    source = source.replace("argparse.ArgumentParser()", "Parser()")
    result = classifier("src/cli.py", source)
    assert result.plain["vars()"] == 0
    assert result.real["vars()"] == 1


@pytest.mark.parametrize(
    "source",
    [
        "def image(thing):\n    return vars(thing)\n",
        CLI.replace("values = vars(args)", "values = vars(WorkerRequest)"),
        CLI.replace("values = vars(args)", "values = vars(request)"),
        CLI.replace("return WorkerRequest.model_validate(values)", "return values"),
        CLI.replace("def request(argv):", "def request(argv, argparse):"),
        CLI.replace("def request(argv):", "def request(argv, WorkerRequest):"),
        CLI.replace("def request(argv):", "def request(argv, vars):"),
        CLI.replace("import argparse", "import pretend as argparse"),
        CLI.replace("parse_args(argv)", "parse_args(argv, namespace=WorkerRequest)"),
        CLI.replace("parse_args(argv)", "parse_args(argv, WorkerRequest)"),
        CLI.replace("parse_args(argv)", "parse_args(**options)"),
        CLI.replace(
            "    args = parser.parse_args(argv)",
            "    args = parser.parse_args(argv)\n    args = WorkerRequest",
        ),
        CLI.replace("    values = vars(args)", "    values = vars(args)\n    assert values == {}"),
        CLI.replace("def request(argv):", "vars = other\ndef request(argv):"),
        CLI.replace("def request(argv):", "WorkerRequest = other\ndef request(argv):"),
        CLI.replace("def request(argv):", "argparse = other\ndef request(argv):"),
        "def outer(argparse):\n" + "\n".join("    " + line for line in CLI.splitlines()[2:]),
    ],
)
def test_unproved_projection_and_namespace_images_remain_red(classifier: Any, source: str) -> None:
    result = classifier("src/cli.py", source)
    assert result.parse_error is None
    assert result.plain["vars()"] == 1
    assert result.real["vars()"] == 0


@pytest.mark.parametrize(
    ("expression", "token"),
    [
        ("function.__code__", "__code__"),
        ("function.__globals__", "__globals__"),
        ("type(value).__dict__", "__dict__"),
        ("type(value).__mro__", "__mro__"),
        ("function.__closure__", "__closure__"),
    ],
)
def test_real_cancelled_fence_tokens_are_still_counted(
    classifier: Any, expression: str, token: str
) -> None:
    result = classifier("src/cli.py", CLI + "\nimage = " + expression + "\n")
    assert result.plain[token] == 1
    assert result.real["vars()"] == 1


def test_actual_cli_asset_has_frozen_source_identity() -> None:
    # Source a17bf2110ee4343be407260fae2f18ab9a751ca2, src/trader_lab/__main__.py.
    source = (ASSETS / "worker_cli.py.txt").read_bytes()
    assert (
        hashlib.sha256(source).hexdigest()
        == "23f3a5592b0335e6a5b76e646dd828e58f00d0535f8f44fc0b3e200488f778d9"
    )
