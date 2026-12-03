"""Brain B6/PRV-02 provider boundaries through the public scope scanner."""

import pytest

from tests.architecture.rules.scope import Grant, apply_grants, scan_scope_law
from tests.architecture.rules.sources import scan_text

HARNESS = "src/trader_harness/providers/example.py"


@pytest.mark.parametrize(
    "source",
    [
        "import os; value = os.environ['HOME']",
        "import os as system; value = system.environb.get(b'HOME')",
        "from os import environ as env; value = env.copy()",
        "from os import environb as env; value = env[b'HOME']",
        "from os import getenv as read; value = read('HOME')",
        "from os import putenv as write; write('HOME', '/tmp')",
        "import os; os.environ.clear()",
    ],
)
def test_harness_environment_access_is_refused_including_aliases(source: str) -> None:
    findings = scan_text(scan_scope_law, source, HARNESS)
    assert any(finding.rule == "SCOPE-ENV" for finding in findings)


@pytest.mark.parametrize(
    "path",
    [
        ".credentials.json",
        "auth.json",
        ".grok/auth",
        ".copilot/token",
        ".kimi-code/credentials",
        ".dsh/token",
        "credentials.yaml",
        "oauth_creds",
    ],
)
@pytest.mark.parametrize("literal_prefix", ["", "b"])
def test_harness_provider_credential_literals_are_refused(path: str, literal_prefix: str) -> None:
    findings = scan_text(scan_scope_law, f"path = {literal_prefix}{path!r}", HARNESS)
    assert any(finding.rule == "SCOPE-PROVCRED" for finding in findings)


@pytest.mark.parametrize(
    "source",
    [
        "value = {'HOME': '/tmp'}",
        "def getenv(name): return None\nvalue = getenv('HOME')",
        "path = 'settings.json'",
        '"""Vendor auth.json documentation."""',
    ],
)
def test_injected_values_and_noncredential_paths_stay_clean(source: str) -> None:
    assert not scan_text(scan_scope_law, source, HARNESS)


def test_provider_boundaries_do_not_expand_to_unrelated_packages() -> None:
    findings = scan_text(
        scan_scope_law,
        "import os; value = os.getenv('HOME'); path = 'auth.json'",
        "src/trader/config/example.py",
    )
    assert not {f.rule for f in findings} & {"SCOPE-ENV", "SCOPE-PROVCRED"}


def test_environment_and_provider_credential_findings_cannot_be_granted() -> None:
    findings = scan_text(
        scan_scope_law, "import os; value = os.environ; path = 'auth.json'", HARNESS
    )
    grants = tuple(Grant(f.path, f.rule, f.detail, "test", "attempted exception") for f in findings)
    assert apply_grants(findings, grants) == findings


@pytest.mark.parametrize(
    "expression",
    [
        "Path.home() / '.grok' / 'settings'",
        "Path.home() / '.copilot' / 'settings'",
        "Path.home() / '.dsh' / 'settings'",
        "Path.home() / '.kimi-code' / 'credentials'",
        "Path.home() / ('.ki' + 'mi-code') / ('creden' + 'tials')",
        "'.gr' + 'ok/settings'",
        "'.co' + 'pilot/settings'",
        "b'.d' + b'sh/settings'",
        "'.kimi-code/' + 'credentials'",
        "'/tmp/.grok'",
    ],
)
def test_private_path_components_and_constant_concatenation_are_refused(expression: str) -> None:
    findings = scan_text(scan_scope_law, f"from pathlib import Path; path = {expression}", HARNESS)
    assert any(finding.rule == "SCOPE-PROVCRED" for finding in findings)


@pytest.mark.parametrize(
    "expression",
    [
        "Path.home() / '.grok-public' / 'settings'",
        "Path.home() / '.copilot-public' / 'settings'",
        "Path.home() / '.dsh-public' / 'settings'",
        "Path.home() / '.kimi-code' / 'settings'",
        "Path.home() / '.kimi-code' / dynamic_part / 'credentials'",
    ],
)
def test_private_path_matcher_does_not_invent_dynamic_or_unlisted_paths(expression: str) -> None:
    findings = scan_text(scan_scope_law, f"from pathlib import Path; path = {expression}", HARNESS)
    assert not any(finding.rule == "SCOPE-PROVCRED" for finding in findings)
