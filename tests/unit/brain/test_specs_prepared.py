"""B13/B14 source preparation from pinned public packages; no runtime admission.

The four existing SAFE_BOX profiles remain the entire admitted SPECS table. The
new metadata has no accepted tree, observed version grammar, model or login host.
"""

import pytest

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_cli import parse_stdout, version_of
from trader_domain.brain_outputs import SchemaMode
from trader_domain.brain_specs import (
    COPILOT_SPEC,
    KIMI_SPEC,
    PREPARED_SPECS,
    SPECS,
    PromptVia,
    SystemVia,
    binary_path,
    model_accepted,
    render_argv,
    render_env,
    spec_of,
)


def test_prepared_metadata_cannot_select_a_runtime_profile() -> None:
    assert set(PREPARED_SPECS) == {ProviderId.KIMI_CLI, ProviderId.COPILOT_CLI}
    for provider, spec in PREPARED_SPECS.items():
        assert provider not in SPECS
        assert spec.provider is provider
        assert spec.tree_sha256 is None
        assert spec.error_texts == ()
        assert spec.login_url_hosts == frozenset()
        assert spec.schema_mode is SchemaMode.EXTRACT
        assert spec.prompt_via is PromptVia.ARGV
        assert spec.system_via is SystemVia.PROMPT
        assert spec.unverified
        assert not model_accepted(spec, "unobserved-model")
        assert version_of(spec, spec.version_pin) is None
        with pytest.raises(ValueError, match="no provider spec"):
            spec_of(provider)
        with pytest.raises(ValueError, match="no provider spec"):
            parse_stdout(provider, '{"answer":"synthetic"}')


def test_kimi_pinned_command_preserves_the_prompt_as_one_argument() -> None:
    assert binary_path(KIMI_SPEC) == "/data/bin/kimi_cli/2.1.1/bin/kimi"
    assert render_argv(KIMI_SPEC, {"prompt": "first line\nsecond line", "model": "held"}) == (
        "-p",
        "first line\nsecond line",
        "--output-format",
        "stream-json",
        "--model",
        "held",
    )
    env = dict(render_env(KIMI_SPEC, {"home": "/account/home", "tmp": "/account/tmp"}))
    assert env["HOME"] == "/account/home"
    assert env["KIMI_CODE_NO_AUTO_UPDATE"] == "1"
    assert env["KIMI_DISABLE_TELEMETRY"] == "1"
    assert env["KIMI_DISABLE_CRON"] == "1"
    assert any("hook" in item for item in KIMI_SPEC.unverified)


def test_copilot_pinned_denials_and_account_home() -> None:
    assert binary_path(COPILOT_SPEC) == "/data/bin/copilot_cli/1.0.95/bin/copilot"
    argv = render_argv(COPILOT_SPEC, {"prompt": "synthetic", "model": "held"})
    assert argv == (
        "-p",
        "synthetic",
        "--output-format",
        "json",
        "--model",
        "held",
        "--no-ask-user",
        "--no-auto-update",
        "--no-custom-instructions",
        "--disable-builtin-mcps",
        "--deny-tool",
        "shell,write,read,url,memory",
        "--log-level",
        "error",
    )
    env = dict(render_env(COPILOT_SPEC, {"home": "/leased/home", "tmp": "/leased/tmp"}))
    assert env["HOME"] == "/leased/home"
    assert env["COPILOT_HOME"] == "/leased/home/.copilot"
    assert env["COPILOT_AUTO_UPDATE"] == "false"
