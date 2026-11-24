"""The static-only _typeshed exemption never installs runtime or project permissions."""

import ast

import pytest

from tests.architecture.rules.imports import scan_process_boundary


@pytest.mark.parametrize(
    ("source", "rules"),
    [
        (
            (
                "from typing import TYPE_CHECKING\n"
                "if TYPE_CHECKING:\n    from _typeshed import SupportsGetItem\n"
            ),
            set(),
        ),
        ("import typing as t\nif t.TYPE_CHECKING:\n    import _typeshed\n", set()),
        ("from _typeshed import SupportsGetItem\n", {"IMP-3"}),
        ("if True:\n    import _typeshed\n", {"IMP-3"}),
        (
            (
                "from typing import TYPE_CHECKING\ntry:\n    raise RuntimeError('guard')\n"
                "except RuntimeError as TYPE_CHECKING:\n"
                "    if TYPE_CHECKING:\n        import _typeshed\n"
            ),
            {"IMP-3"},
        ),
        (
            (
                "from typing import TYPE_CHECKING\nmatch True:\n    case TYPE_CHECKING:\n"
                "        if TYPE_CHECKING:\n            import _typeshed\n"
            ),
            {"IMP-3"},
        ),
        (
            (
                "from typing import TYPE_CHECKING\nmatch [True]:\n    case [*TYPE_CHECKING]:\n"
                "        if TYPE_CHECKING:\n            import _typeshed\n"
            ),
            {"IMP-3"},
        ),
        (
            (
                "from typing import TYPE_CHECKING\nmatch {'x': True}:\n"
                "    case {**TYPE_CHECKING}:\n"
                "        if TYPE_CHECKING:\n            import _typeshed\n"
            ),
            {"IMP-3"},
        ),
        (
            (
                "from typing import TYPE_CHECKING\ndef f[TYPE_CHECKING]():\n"
                "    if TYPE_CHECKING:\n        import _typeshed\n"
            ),
            {"IMP-3"},
        ),
        (
            (
                "from typing import TYPE_CHECKING\ndef f[**TYPE_CHECKING]():\n"
                "    if TYPE_CHECKING:\n        import _typeshed\n"
            ),
            {"IMP-3"},
        ),
        (
            (
                "from typing import TYPE_CHECKING\ndef f[*TYPE_CHECKING]():\n"
                "    if TYPE_CHECKING:\n        import _typeshed\n"
            ),
            {"IMP-3"},
        ),
        (
            (
                "import typing as t\nt.TYPE_CHECKING = True\n"
                "if t.TYPE_CHECKING:\n    import _typeshed\n"
            ),
            {"IMP-3"},
        ),
        (
            (
                "import typing\ntyping.TYPE_CHECKING = True\n"
                "if typing.TYPE_CHECKING:\n    import _typeshed\n"
            ),
            {"IMP-3"},
        ),
        (
            (
                "import typing\ndel typing.TYPE_CHECKING\n"
                "if typing.TYPE_CHECKING:\n    import _typeshed\n"
            ),
            {"IMP-3"},
        ),
        (
            (
                "import foreign as t\nif t.TYPE_CHECKING:\n    import _typeshed\n"
                "def f():\n    import typing as t\n"
            ),
            {"IMP-3"},
        ),
        (
            (
                "from foreign import TYPE_CHECKING\nif TYPE_CHECKING:\n    import _typeshed\n"
                "def f():\n    from typing import TYPE_CHECKING\n"
            ),
            {"IMP-3"},
        ),
        (
            (
                "from typing import TYPE_CHECKING\nfrom foreign import *\n"
                "if TYPE_CHECKING:\n    import _typeshed\n"
            ),
            {"IMP-3"},
        ),
        (
            (
                "from typing import TYPE_CHECKING\nTYPE_CHECKING = True\n"
                "if TYPE_CHECKING:\n    import _typeshed\n"
            ),
            {"IMP-3"},
        ),
        (
            (
                "from typing import TYPE_CHECKING\n"
                "if TYPE_CHECKING:\n    pass\nelse:\n    import _typeshed\n"
            ),
            {"IMP-3"},
        ),
        (
            (
                "from typing import TYPE_CHECKING\n"
                "if TYPE_CHECKING:\n    import not_installed_runtime_library\n"
            ),
            {"IMP-3"},
        ),
        ("from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import trader\n", {"IMP-2"}),
    ],
)
def test_only_real_static_typeshed_is_outside_the_runtime_lock(
    source: str, rules: set[str]
) -> None:
    findings = scan_process_boundary(
        ast.parse(source),
        "src/trader_domain/example.py",
        "trader_domain",
        frozenset({"foreign"}),
        {"foreign": frozenset({"foreign"})},
    )
    assert {finding.rule for finding in findings} == rules
