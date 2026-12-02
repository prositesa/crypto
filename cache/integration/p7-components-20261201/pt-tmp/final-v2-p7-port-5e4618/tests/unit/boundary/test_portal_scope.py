"""Browser method scope admits only the real enum usage in the selected portal owner."""

import pytest

from tests.architecture.rules.scope import scan_scope_law
from tests.architecture.rules.scope_portal import without_portal_browser_methods
from tests.architecture.rules.sources import Violation, parse_source

_APP = "src/trader_dash/app.py"


@pytest.mark.parametrize(
    ("owner", "expression", "ungranted"),
    [
        ("_ClaudeRoute", "WriteMethod.POST", []),
        ("_ClaudeRoute", "WriteMethod.DELETE", []),
        ("_ClaudeRoute", "(WriteMethod.POST, venue.POST)", ["identifier POST"]),
        ("_ClaudeRoute", "(WriteMethod.DELETE, DELETE)", ["identifier DELETE"]),
        ("_ClaudeRoute", "venue.DELETE", ["identifier DELETE"]),
        ("Unrelated", "WriteMethod.POST", ["identifier POST"]),
    ],
)
def test_browser_enum_scope_only_consumes_its_own_attribute(
    owner: str, expression: str, ungranted: list[str]
) -> None:
    tree = parse_source(
        "from trader_domain.portal_http_prelude import WriteMethod\n"
        f"class {owner}:\n"
        "    def method(self):\n"
        f"        return {expression}\n",
        _APP,
    )
    findings = scan_scope_law(tree, _APP)
    assert findings
    assert without_portal_browser_methods(findings, {_APP: tree}) == [
        Violation(_APP, 4, "SCOPE-STREAM", detail) for detail in ungranted
    ]
