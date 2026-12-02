"""The pinned provider specs: how each official AI CLI is started, read and signed in (L0).

"With which exact binary, arguments and environment is a provider's CLI run, how does its answer
come back, and what may its sign-in screen show?" One frozen ``ProviderSpec`` per provider holds
the answer as data. Brain AMENDMENT 6 makes the execution fields a pinned SUBSET mirror of
SAFE_BOX's deciders.toml: attestd owns the actual command, environment and output pipes. This L0
module neither imports nor reads SAFE_BOX. Core and runners never supply execution overrides.
``SPECS`` holds the four SAFE_BOX execution profiles. ``PREPARED_SPECS`` holds Kimi and
Copilot source preparations, which cannot be selected by ``spec_of`` until the launch owner
adds their matching profiles and observed admission facts.

What a spec pins, and the evidence for it (CAPTURED: the redacted O2 transcripts of 2026-10-15,
``.cache/brain-design/captures/<provider>/``; DOC: a vendor page the plan cites; UNVERIFIED: not
seen yet, listed in ``ProviderSpec.unverified`` and settled by the login transcript or task B12):

* the binary by absolute path under ``/data/bin/<provider>/<version>/bin`` (brain plan 3.1) and
  its version pin (readme row "AI tool downloads approved": Claude Code 2.1.292, agy 1.3.5); the
  tree digest is ``None`` until the release channel (task B10) pins it, and ``None`` passes no
  static probe (UNKNOWN is never PASS);
* the argument template: whole-token placeholders ``{name}`` only, so a literal such as the JSON
  of ``--settings`` is never touched by ``render_argv``; Claude's flag set is the one O2 ran and
  2.1.292 accepted, ``--max-turns 2`` because a schema answer takes two turns (the StructuredOutput
  tool call), and never ``--bare``, ``--restricted`` (O2 did not show it keeps the subscription
  sign-in) or ``setup-token``; agy runs without ``--sandbox`` (brain plan C14);
* how the prompt and the system text travel (stdin and a file for Claude, the argument vector
  for agy, which has no system-prompt flag, so its system text is prefixed to the prompt and the
  whole is capped at the Linux single-argument limit);
* the environment: ``BASE_ENV`` plus the provider's own names; ``ENV_FORBIDDEN_*`` are the names
  that must be absent from every child (brain plan 5.2: an API key in the environment silently
  replaces the subscription sign-in), and ``env_name_forbidden`` judges a name, case-insensitively;
* the status command and its parser, the sign-in command and kind, the hosts a sign-in URL may
  have, the paste and sign-in prompts, the success line, the sign-out, and the model id grammar;
* the anchored error texts (``ErrorText``): each one a line-start pattern, the ``BrainReason`` it
  stands for and its evidence. A text that is in no table is CLI_ERROR, never a guessed QUOTA or
  sign-in (brain plan B5, "evidence order").

Owner document: the brain plan of 2026-10-15, task B5 (provider specs) and task B13 (the ChatGPT
    provider), section 5.2 (invocation,
    forbidden environment, lockdown), section 3.1 (paths), C14 (no sandbox flag), C16 (Claude
    2.1.292), C17 (``claude auth login`` in a PTY, never ``setup-token``), C21 (local roles), and
    its O2 capture kit (section 3.5); readme-answers rows "AI tool downloads approved" and "No API
    keys for AI" (2026-10-15).
Filled in: the early brain (brain plan task B5, 2026-10-15), Stage A.

Pure L0: no I/O, no clock, no process, no environment read.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_outputs import SchemaMode
from trader_domain.brain_wire import (
    MAX_USER_TEXT_BYTES,
    PASTE_CODE_MAX_CHARS,
    PASTE_CODE_MIN_CHARS,
    BrainReason,
)

BIN_ROOT: Final = "/data/bin"
"""Brain plan 3.1: the pinned official CLIs live under ``/data/bin/<id>/<version>/``."""
BIN_DIR_TEMPLATE: Final = "/data/bin/{provider}/{version}/bin"
"""The directory of a pinned CLI's executables; also the first entry of the child's PATH."""
DECIDERS_PROFILE_SHA256: Final = "4247de082cebed51588f1a4b3b56d7f93d941e92f0b75e14deaf0a13a047fab8"
"""AMENDMENT 6: literal byte pin of attestd/data/deciders.toml, checked by boundary tests.

This is static provenance, never a release signature or an accepted CLI tree hash.
"""
DECIDERS_SUBSET_SHA256: Final = "70c2f09de2a2cffadc893487580b8176322d4689b5cadc03732109a47c3bb88b"
"""Pin of the four-provider execution projection: binary, version, tree_sha256, argv, env,
prompt_via, system_via and model_pattern. The canonical bytes are compact sorted ASCII JSON
``{format: 1, profiles: {provider: fields}}`` plus one LF; an unknown tree stays None.
Status, sign-in and parser evidence remain B5 metadata. UID, resource and custody authority
stay exclusively in SAFE_BOX/IMAGE and are not copied into this subset.
"""
MAX_ARG_BYTES: Final = 131_071
"""Linux MAX_ARG_STRLEN with 4 KiB pages is 32 pages = 131072 bytes including the final NUL: the
longest single argument (a prompt passed in the argument vector). Larger pages allow more; the
smallest is assumed until the container's page size is measured (brain plan section 12)."""
CLAUDE_VERSION_PIN: Final = "2.1.292"
"""readme row "AI tool downloads approved (2026-10-15)": Claude Code 2.1.292, not 2.1.300 (C16)."""
AGY_VERSION_PIN: Final = "1.3.5"
"""readme row "AI tool downloads approved (2026-10-15)": Antigravity agy 1.3.5."""
CLAUDE_MAX_TURNS: Final = 2
"""O2 (CAPTURED s01, s02): a schema answer takes 2 turns (the StructuredOutput tool call), and an
unsatisfiable schema ends as ``error_max_turns``; 1 would refuse every answer."""

_PLACEHOLDER: Final = re.compile(r"\{([a-z][a-z0-9_]*)\}")
_NUL: Final = "\x00"


class Provenance(StrEnum):
    """Where a pinned fact comes from (brain plan, evidence labels)."""

    CAPTURED = "CAPTURED"
    """Seen in a redacted O2 transcript of the pinned version (2026-10-15)."""
    DOC = "DOC"
    """A vendor page the brain plan cites."""
    UNVERIFIED = "UNVERIFIED"
    """Not seen yet; to be settled by the named later step."""


class PromptVia(StrEnum):
    """How the user text reaches the CLI."""

    STDIN = "STDIN"
    ARGV = "ARGV"


class SystemVia(StrEnum):
    """How the system text reaches the CLI."""

    FILE = "FILE"
    """A file in the run's ``in`` directory, named by a flag (``--system-prompt-file``)."""
    PROMPT = "PROMPT"
    """No system flag exists: the runner puts the system text before the user text."""


class IoMode(StrEnum):
    """How the CLI's output is read during a call (O2: both work with plain pipes)."""

    PIPE = "PIPE"
    PTY = "PTY"


class OutputKind(StrEnum):
    """The shape of a call's standard output, which picks the parser in ``brain_cli``."""

    CLAUDE_STREAM_JSON = "CLAUDE_STREAM_JSON"
    """One JSON event per line; the last ``result`` event carries ``structured_output``."""
    AGY_JSON_ENVELOPE = "AGY_JSON_ENVELOPE"
    """One JSON object: ``status``, ``response``, ``structured_output``, ``usage``, ``error``."""
    CODEX_JSONL = "CODEX_JSONL"
    """Codex ``exec --json``: one JSON event per line; the last completed ``agent_message`` item
    of a completed turn carries the schema answer as its text (brain plan B13; the item model of
    the O2 kit: only agent_message, reasoning and error items may appear in a call)."""
    KIMI_STREAM_JSON = "KIMI_STREAM_JSON"
    """Pinned prompt-mode role/content messages; candidate EXTRACT text, not native schema."""
    COPILOT_JSONL = "COPILOT_JSONL"
    """Pinned JSON event stream; candidate EXTRACT text, not native schema."""
    GROK_JSON_ENVELOPE = "GROK_JSON_ENVELOPE"
    """One JSON object (O2 grok 02, CAPTURED: it may be pretty-printed): ``text`` (the answer as
    a JSON string, never read for the answer), ``structuredOutput`` (the parsed answer object),
    ``stopReason``, ``usage``, ``num_turns``, ``modelUsage``; stderr is empty on success."""


class StatusParser(StrEnum):
    """How the CLI's status command is read (the L1 probe)."""

    CLAUDE_AUTH_STATUS_JSON = "CLAUDE_AUTH_STATUS_JSON"
    CODEX_LOGIN_STATUS = "CODEX_LOGIN_STATUS"
    """``codex login status``: the status line is on standard error, standard out stays empty;
    exit 0 signed in, exit 1 signed out (O2 case1 and case1b, both CAPTURED)."""
    GROK_MODELS_STATUS = "GROK_MODELS_STATUS"
    """``grok models``: the state is in the TEXT while the exit code is 0 in both (O2 grok 01
    signed in, 2026-10-24 s11 signed out, both CAPTURED)."""
    NONE = "NONE"
    """No status command is documented: the canary call (L2) is the only check."""


class LoginKind(StrEnum):
    """How the official sign-in hands the user's approval back to the CLI."""

    PASTE_CODE = "PASTE_CODE"
    """The CLI prints a URL; the user signs in in a browser and pastes a code back."""
    DEVICE_CODE = "DEVICE_CODE"
    """The CLI prints a URL and a short code; the user types the code on the vendor's page."""


@dataclass(frozen=True, slots=True)
class ErrorText:
    """One anchored text of a provider and the reason it stands for.

    ``pattern`` is a regular expression matched at the START of a line (after leading white space
    and an optional ``Error:`` prefix), never searched inside prose, so a quoted or echoed text
    cannot fire it. ``resets`` marks a usage-limit text whose ``resets <when>`` is parsed for the
    end of the QUOTA (``brain_cli.parse_reset``).
    """

    pattern: str
    reason: BrainReason
    provenance: Provenance
    source: str
    resets: bool = False


@dataclass(frozen=True, slots=True)
class ProviderSpec:
    """How one provider's official CLI is run, read and signed in (brain plan task B5)."""

    provider: ProviderId
    binary_name: str
    """The executable in ``BIN_DIR_TEMPLATE``."""
    version_pin: str
    version_argv: tuple[str, ...]
    version_regex: str
    """Full match of the trimmed ``--version`` output; group 1 is the version."""
    tree_sha256: str | None
    """The digest of the installed tree, pinned by the release channel (task B10). ``None``
    accepts no tree: the static probe fails closed until it is pinned."""
    argv_template: tuple[str, ...]
    """The call's arguments after the binary; a token that is exactly ``{name}`` is replaced."""
    prompt_via: PromptVia
    system_via: SystemVia
    prompt_max_bytes: int
    """The largest prompt (UTF-8 bytes) the CLI is given; more is PROMPT_TOO_LARGE (task B6)."""
    io_mode: IoMode
    output_kind: OutputKind
    schema_mode: SchemaMode
    env_required: tuple[tuple[str, str], ...]
    """The provider's own child environment, after ``BASE_ENV``; values may hold ``{name}``."""
    autoupdate_env: tuple[str, str] | None
    """The name and value that switch the CLI's self-update off (also in ``env_required``), or
    ``None`` when the CLI has no environment switch: codex's update check is switched off in the
    argument vector instead (O2 case4, CAPTURED: ``-c check_for_update_on_startup=false``), and
    its pinned musl binary does not self-update (ai-tools plan, the codex install correction)."""
    status_argv: tuple[str, ...] | None
    status_parser: StatusParser
    login_argv: tuple[str, ...]
    login_kind: LoginKind
    login_url_hosts: frozenset[str]
    """The exact host names a sign-in URL may have (lower case, no wildcard)."""
    code_regex: str
    """PASTE_CODE: the pattern a pasted code must fully match before it reaches the PTY.
    DEVICE_CODE: the pattern that finds the code the CLI shows."""
    menu_keys: tuple[str, ...]
    """The fixed keys the sign-in may send to the PTY besides the code (task B6)."""
    paste_prompts: tuple[str, ...]
    """Line-start patterns of the CLI's "paste the code" prompt."""
    sign_in_prompts: tuple[str, ...]
    """Line-start patterns that mean "sign-in needed" during a CALL: the runner stops the call
    at once instead of waiting for the CLI's own timeout (O2 agy s10 waited 60 s)."""
    success_detector: str | None
    """A line-start pattern of a finished sign-in, or ``None`` (the status probe and the canary
    decide in any case)."""
    logout_argv: tuple[str, ...] | None
    logout_menu_key: str | None
    model_regex: str
    """Full match of a model id the configuration may name (``provider.<id>.models.*``)."""
    lockdown_tools: frozenset[str]
    """The only tools a call may have or use; any other tool or MCP server is LOCKDOWN_VIOLATION."""
    lockdown_init_required: bool
    """True when the CLI reports its tools in an init event: no init, no proof, no answer."""
    error_texts: tuple[ErrorText, ...]
    unverified: tuple[str, ...] = field(default=())
    """The fields not seen in a capture yet, each with the step that settles it."""


# --- the child environment (brain plan 5.2) -------------------------------------------------------

BASE_ENV: Final[tuple[tuple[str, str], ...]] = (
    ("PATH", BIN_DIR_TEMPLATE + ":/usr/bin:/bin"),
    ("HOME", "{home}"),
    ("LANG", "C.UTF-8"),
    ("LC_ALL", "C.UTF-8"),
    ("TZ", "UTC"),
    ("TERM", "dumb"),
    ("NO_COLOR", "1"),
    ("TMPDIR", "{tmp}"),
)
"""Brain plan 5.2 "always": built from constants, never from ``os.environ``."""

ENV_FORBIDDEN_NAMES: Final = frozenset(
    {
        "CODEX_API_KEY", "XAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY",
        "GOOGLE_APPLICATION_CREDENTIALS", "GH_TOKEN", "GITHUB_TOKEN", "COPILOT_GITHUB_TOKEN",
        "MISTRAL_API_KEY", "DEEPSEEK_API_KEY", "MOONSHOT_API_KEY", "KIMI_API_KEY",
        "CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_BASE_URL", "OPENAI_BASE_URL", "HTTP_PROXY",
        "HTTPS_PROXY", "ALL_PROXY", "NODE_OPTIONS", "LD_PRELOAD", "LD_LIBRARY_PATH", "PYTHONPATH",
        "SSH_AUTH_SOCK", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS",
    }
)  # fmt: skip
"""Brain plan 5.2, the exact names (compared in upper case, so ``http_proxy`` is forbidden too)."""
ENV_FORBIDDEN_PREFIXES: Final = (
    "ANTHROPIC_",
    "OPENAI_",
    "CLAUDE_CODE_USE_",
    "XDG_",
    "TRADER_VAULT_KEY",
)
"""Brain plan 5.2: ``ANTHROPIC_*``, ``OPENAI_*``, ``CLAUDE_CODE_USE_*``, ``XDG_*``,
``TRADER_VAULT_KEY*``."""
ENV_FORBIDDEN_SUFFIXES: Final = ("_API_KEY", "_AUTH_TOKEN", "_OAUTH_TOKEN")
"""Brain plan 5.2: ``*_API_KEY``, ``*_AUTH_TOKEN``, ``*_OAUTH_TOKEN``."""


def env_name_forbidden(name: str) -> bool:
    """True if a child process must never see an environment variable called ``name``.

    The comparison is in upper case: no required name is lower case, and a lower-case proxy or
    key name (``https_proxy``) is honoured by many tools.
    """
    upper = name.upper()
    return (
        upper in ENV_FORBIDDEN_NAMES
        or upper.startswith(ENV_FORBIDDEN_PREFIXES)
        or upper.endswith(ENV_FORBIDDEN_SUFFIXES)
    )


# --- rendering ------------------------------------------------------------------------------------


def _checked_value(name: str, values: Mapping[str, str]) -> str:
    if name not in values:
        raise ValueError(f"no value for the placeholder {{{name}}}")
    value = values[name]
    if _NUL in value:
        raise ValueError(f"the value of {{{name}}} holds a NUL character")
    return value


def render_template(text: str, values: Mapping[str, str]) -> str:
    """``text`` with every ``{name}`` replaced by ``values[name]`` (an environment value, a path).

    Raises:
        ValueError: a placeholder has no value, or a value holds a NUL.
    """
    return _PLACEHOLDER.sub(lambda match: _checked_value(match[1], values), text)


def render_argv(spec: ProviderSpec, values: Mapping[str, str]) -> tuple[str, ...]:
    """The call's arguments: each token that is exactly ``{name}`` becomes ``values[name]``.

    Only whole tokens are placeholders, so a value is one argument whatever it holds (no shell, no
    splitting) and a literal with braces (the JSON of ``--settings``) stays as it is. Every value
    must be used: a value for a name the template does not have is refused, so a caller cannot
    believe it passed something that the CLI never sees.

    Raises:
        ValueError: a placeholder has no value, a value is unused, or a value holds a NUL.
    """
    used: set[str] = set()
    rendered: list[str] = []
    for token in spec.argv_template:
        match = _PLACEHOLDER.fullmatch(token)
        if match is None:
            rendered.append(token)
            continue
        used.add(match[1])
        rendered.append(_checked_value(match[1], values))
    unused = sorted(set(values) - used)
    if unused:
        raise ValueError(f"values for placeholders the template does not have: {unused}")
    return tuple(rendered)


def bin_dir(spec: ProviderSpec) -> str:
    """The pinned CLI's executable directory: ``/data/bin/<provider>/<version>/bin``."""
    return render_template(
        BIN_DIR_TEMPLATE, {"provider": spec.provider.value, "version": spec.version_pin}
    )


def binary_path(spec: ProviderSpec) -> str:
    """The absolute path the CLI is started by (brain plan 3.1: never found through PATH)."""
    return f"{bin_dir(spec)}/{spec.binary_name}"


def render_env(spec: ProviderSpec, values: Mapping[str, str]) -> tuple[tuple[str, str], ...]:
    """The whole child environment: ``BASE_ENV`` then ``spec.env_required``, rendered.

    ``values`` gives ``home``, ``tmp`` and the provider's own placeholders (Claude:
    ``api_timeout_ms``); ``provider`` and ``version`` come from the spec. Task B6 builds the child
    environment from this tuple and nothing else.

    Raises:
        ValueError: a placeholder has no value, ``values`` names ``provider`` or ``version``, a
            name occurs twice, or a name is forbidden.
    """
    if {"provider", "version"} & set(values):
        raise ValueError("provider and version come from the spec, never from the caller")
    merged = {**values, "provider": spec.provider.value, "version": spec.version_pin}
    pairs = tuple(
        (name, render_template(template, merged))
        for name, template in (*BASE_ENV, *spec.env_required)
    )
    names = [name for name, _ in pairs]
    if len(set(names)) != len(names):
        raise ValueError("an environment name occurs twice")
    forbidden = [name for name in names if env_name_forbidden(name)]
    if forbidden:
        raise ValueError(f"forbidden environment names: {forbidden}")
    return pairs


def model_accepted(spec: ProviderSpec, model: str) -> bool:
    """True if ``model`` is a model id this provider's configuration may name.

    A refused id is MODEL_REJECTED before any process starts (task B6); the regex also keeps a
    provider on its own family (agy offers other vendors' models too, which would break the
    family rules of the discussion, brain plan B4).
    """
    return re.fullmatch(spec.model_regex, model) is not None


def paste_code_accepted(spec: ProviderSpec, code: str) -> bool:
    """True if a code the user pasted may be written to the sign-in PTY (task B6)."""
    if spec.login_kind is not LoginKind.PASTE_CODE:
        return False
    return re.fullmatch(spec.code_regex, code) is not None


# --- Claude (claude_cli) --------------------------------------------------------------------------

_CLAUDE_ERRORS_DOC: Final = "DOC code.claude.com/docs/en/errors (brain plan task B5)"
_O2_CLAUDE: Final = "CAPTURED .cache/brain-design/captures/claude"
_O2_AGY: Final = "CAPTURED .cache/brain-design/captures/agy"
_MIDDLE_DOT: Final = "·"

CLAUDE_ARGV: Final[tuple[str, ...]] = (
    "-p",
    "--json-schema",
    "{schema_json}",
    "--output-format",
    "stream-json",
    "--verbose",
    "--model",
    "{model}",
    "--system-prompt-file",
    "{system_file}",
    "--tools",
    "",
    "--disallowedTools",
    "mcp__*",
    "--strict-mcp-config",
    "--settings",
    '{"disableAllHooks":true,"disableClaudeAiConnectors":true}',
    "--permission-mode",
    "dontAsk",
    "--permission-prompts",
    "none",
    "--no-session-persistence",
    "--disable-slash-commands",
    "--max-turns",
    str(CLAUDE_MAX_TURNS),
)
"""Brain plan 5.2, in the order O2 ran it (CAPTURED s01: 2.1.292 accepts every flag, including the
hidden ``--system-prompt-file`` and ``--max-turns``; ``--tools ""`` leaves only StructuredOutput).
The prompt is written to stdin."""

CLAUDE_ERROR_TEXTS: Final[tuple[ErrorText, ...]] = (
    ErrorText(
        "You've hit your session limit",
        BrainReason.QUOTA_EXHAUSTED,
        Provenance.DOC,
        _CLAUDE_ERRORS_DOC,
        resets=True,
    ),
    ErrorText(
        "You've hit your weekly limit",
        BrainReason.QUOTA_EXHAUSTED,
        Provenance.UNVERIFIED,
        "the weekly form of the session limit text (brain plan B5 parses 'resets Mon 12:00am')",
        resets=True,
    ),
    ErrorText(
        r"Server is temporarily limiting requests \(not your usage limit\)",
        BrainReason.SERVER_THROTTLED,
        Provenance.DOC,
        _CLAUDE_ERRORS_DOC,
    ),
    ErrorText(
        rf"Not logged in {_MIDDLE_DOT} Please run /login",
        BrainReason.NOT_SIGNED_IN,
        Provenance.CAPTURED,
        _O2_CLAUDE + "/s10-signed-out.txt (result text)",
    ),
    ErrorText(
        rf"Login expired {_MIDDLE_DOT} Please run /login",
        BrainReason.NOT_SIGNED_IN,
        Provenance.DOC,
        _CLAUDE_ERRORS_DOC,
    ),
    ErrorText(
        "Credit balance is too low",
        BrainReason.QUOTA_EXHAUSTED,
        Provenance.DOC,
        _CLAUDE_ERRORS_DOC,
    ),
)

_PASTE_CODE_REGEX: Final = rf"[\x21-\x7e]{{{PASTE_CODE_MIN_CHARS},{PASTE_CODE_MAX_CHARS}}}"

CLAUDE_SPEC: Final = ProviderSpec(
    provider=ProviderId.CLAUDE_CLI,
    binary_name="claude",
    version_pin=CLAUDE_VERSION_PIN,
    version_argv=("--version",),
    version_regex=r"(\d+\.\d+\.\d+) \(Claude Code\)",
    tree_sha256=None,
    argv_template=CLAUDE_ARGV,
    prompt_via=PromptVia.STDIN,
    system_via=SystemVia.FILE,
    prompt_max_bytes=MAX_USER_TEXT_BYTES,
    io_mode=IoMode.PIPE,
    output_kind=OutputKind.CLAUDE_STREAM_JSON,
    schema_mode=SchemaMode.NATIVE,
    env_required=(
        ("CLAUDE_CONFIG_DIR", "{home}/.claude"),
        ("CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", "1"),
        ("DISABLE_AUTOUPDATER", "1"),
        ("ENABLE_CLAUDEAI_MCP_SERVERS", "false"),
        ("CLAUDE_CODE_MAX_RETRIES", "2"),
        ("API_TIMEOUT_MS", "{api_timeout_ms}"),
    ),
    autoupdate_env=("DISABLE_AUTOUPDATER", "1"),
    status_argv=("auth", "status"),
    status_parser=StatusParser.CLAUDE_AUTH_STATUS_JSON,
    login_argv=("auth", "login"),
    login_kind=LoginKind.PASTE_CODE,
    login_url_hosts=frozenset({"claude.ai", "claude.com"}),
    code_regex=_PASTE_CODE_REGEX,
    menu_keys=(),
    paste_prompts=("Paste code here if prompted",),
    sign_in_prompts=(),
    success_detector="Login successful",
    logout_argv=("auth", "logout"),
    logout_menu_key=None,
    model_regex=r"sonnet|opus|haiku|claude-[a-z0-9][a-z0-9.-]{0,62}",
    lockdown_tools=frozenset({"StructuredOutput"}),
    lockdown_init_required=True,
    error_texts=CLAUDE_ERROR_TEXTS,
    unverified=(
        "login_url_hosts: claude.ai and claude.com expected, no login transcript captured (B6)",
        "menu_keys: the login method menu was not captured (B6 login transcript)",
        "paste_prompts and success_detector: not captured (B6 login transcript)",
        "tree_sha256: pinned by the release channel (B10)",
    ),
)
"""Claude Code 2.1.292 (brain plan 5.2; O2 CAPTURED status, version, s01, s02, s10, bad flag)."""


# --- Gemini (agy_cli) -----------------------------------------------------------------------------

AGY_ARGV: Final[tuple[str, ...]] = (
    "-p",
    "{prompt}",
    "--output-format",
    "json",
    "--json-schema",
    "{schema_file}",
    "--model",
    "{model}",
    "--print-timeout",
    "{print_timeout}",
)
"""Brain plan 5.2 (CAPTURED 02-success without ``--model``; ``--model`` is listed by ``--help``).
Never ``--sandbox`` (C14) and never ``--dangerously-skip-permissions``."""

AGY_ERROR_TEXTS: Final[tuple[ErrorText, ...]] = (
    ErrorText(
        r"Authentication required\. Please visit the URL to log in:",
        BrainReason.NOT_SIGNED_IN,
        Provenance.CAPTURED,
        _O2_AGY + "/s10-signed-out.txt (stderr)",
    ),
    ErrorText(
        "authentication failed or timed out",
        BrainReason.NOT_SIGNED_IN,
        Provenance.CAPTURED,
        _O2_AGY + "/s10-signed-out.txt (envelope error and stderr)",
    ),
)

AGY_SPEC: Final = ProviderSpec(
    provider=ProviderId.AGY_CLI,
    binary_name="agy",
    version_pin=AGY_VERSION_PIN,
    version_argv=("--version",),
    version_regex=r"(\d+\.\d+\.\d+)",
    tree_sha256=None,
    argv_template=AGY_ARGV,
    prompt_via=PromptVia.ARGV,
    system_via=SystemVia.PROMPT,
    prompt_max_bytes=MAX_ARG_BYTES,
    io_mode=IoMode.PIPE,
    output_kind=OutputKind.AGY_JSON_ENVELOPE,
    schema_mode=SchemaMode.NATIVE,
    env_required=(("AGY_CLI_DISABLE_AUTO_UPDATE", "1"),),
    autoupdate_env=("AGY_CLI_DISABLE_AUTO_UPDATE", "1"),
    status_argv=None,
    status_parser=StatusParser.NONE,
    login_argv=(),
    login_kind=LoginKind.PASTE_CODE,
    login_url_hosts=frozenset({"accounts.google.com"}),
    code_regex=_PASTE_CODE_REGEX,
    menu_keys=(),
    paste_prompts=("Or, paste the authorization code here",),
    sign_in_prompts=(
        r"Authentication required\. Please visit the URL to log in:",
        "Or, paste the authorization code here",
    ),
    success_detector=None,
    logout_argv=None,
    logout_menu_key="/logout",
    model_regex=r"gemini-[a-z0-9][a-z0-9.-]{0,62}",
    lockdown_tools=frozenset(),
    lockdown_init_required=False,
    error_texts=AGY_ERROR_TEXTS,
    unverified=(
        "model_regex: the slugs of 'agy models' were not captured (B12)",
        "menu_keys: the first-run menu was not captured (B6 login transcript)",
        "quota and model texts: not captured; they classify as CLI_ERROR until O2 sees them",
        "tree_sha256: pinned by the release channel (B10)",
        (
            "telemetry: settings.json enableTelemetry is ignored by the current schema; no "
            "working off-switch is proven for the pinned version (B10 egress allow-list; B12 "
            "capture)"
        ),
        (
            "auto-update: AGY_CLI_DISABLE_AUTO_UPDATE is not proven for the pinned version (B12 "
            "capture: tree digest unchanged and no executable under the account home after the "
            "canary)"
        ),
    ),
)
"""Antigravity agy 1.3.5 (brain plan 5.2; O2 CAPTURED help, version, 02-success, 03-schema,
04-invalid-flag, s10-signed-out; plain pipes work, no PTY needed)."""


# --- ChatGPT (codex_cli) --------------------------------------------------------------------------

_O2_CODEX: Final = "CAPTURED .cache/brain-design/captures/codex"
_O2_GROK: Final = "CAPTURED .cache/brain-design/captures/grok"

CODEX_VERSION_PIN: Final = "0.162.1"
"""Brain plan section 4 (Codex rust-v0.162.1); O2 case5: ``codex-cli 0.162.1`` (CAPTURED)."""

CODEX_ARGV: Final[tuple[str, ...]] = (
    "exec",
    "-",
    "--json",
    "--ephemeral",
    "--skip-git-repo-check",
    "--sandbox",
    "read-only",
    "-c",
    "features.shell_tool=false",
    "-c",
    "features.unified_exec=false",
    "-c",
    "web_search=disabled",
    "-c",
    "check_for_update_on_startup=false",
    "-m",
    "{model}",
    "--output-schema",
    "{schema_file}",
)
"""The production exec flag set of O2 case4 (CAPTURED: 0.162.1 accepts every one of these flags,
and rejects an unknown one with exit 2 before any file is opened); ``exec -`` reads the prompt
from standard input. Brain plan C14: the sandbox is read-only and is never widened. O2 README
finding 2: ``-c features.unified_exec=false`` does not take effect in 0.162.1 and other
tool-bearing features stay on, so the JSONL item-type lockdown is the real guard; the capture
author's ``--disable``/``--ignore-user-config`` suggestions stay OUT of the argv until a capture
of the pinned binary proves them. AMENDMENT 6/PC2-19 removes the captured -o/{last_file} pair:
attestd reads the final JSONL message from its own pipe, never a provider-writable answer file."""

CODEX_ERROR_TEXTS: Final[tuple[ErrorText, ...]] = (
    ErrorText(
        r"unexpected argument",
        BrainReason.CLI_ERROR,
        Provenance.CAPTURED,
        _O2_CODEX + "/case4-exec-invalid-flag.txt (stderr; exit 2, empty stdout; the leading "
        "'error:' prefix is stripped before matching)",
    ),
    ErrorText(
        r"workspace routing discovery unauthorized \(401\)",
        BrainReason.NOT_SIGNED_IN,
        Provenance.CAPTURED,
        _O2_CODEX + "/case2-exec-success.txt (2026-10-24: the stored token was revoked; the"
        " turn.failed message and the error events, while stderr logged token_revoked and 'Your"
        " session has ended. Please log in again.'). The same day's `login status` still printed"
        " signed-in: the probe alone cannot see a revoked token, so this row is what stops a"
        " dead-token call being misread",
    ),
)
"""The captured usage error (case4) and the captured dead-token text (case2 of 2026-10-24). No
codex quota or throttle text is captured, so any of them is CLI_ERROR, never a guessed QUOTA
(the plan's evidence order)."""

_NEVER_MATCH: Final = r"(?!)"
"""A pattern that matches nothing: the fail-closed value of a field whose shape no capture shows."""

CODEX_SPEC: Final = ProviderSpec(
    provider=ProviderId.CODEX_CLI,
    binary_name="codex",
    version_pin=CODEX_VERSION_PIN,
    version_argv=("--version",),
    version_regex=r"codex-cli (\d+\.\d+\.\d+)",
    tree_sha256=None,
    argv_template=CODEX_ARGV,
    prompt_via=PromptVia.STDIN,
    system_via=SystemVia.PROMPT,
    prompt_max_bytes=MAX_USER_TEXT_BYTES,
    io_mode=IoMode.PIPE,
    output_kind=OutputKind.CODEX_JSONL,
    schema_mode=SchemaMode.NATIVE,
    env_required=(("CODEX_HOME", "{home}/.codex"),),
    autoupdate_env=None,
    status_argv=("login", "status"),
    status_parser=StatusParser.CODEX_LOGIN_STATUS,
    login_argv=("login", "--device-auth"),
    login_kind=LoginKind.DEVICE_CODE,
    login_url_hosts=frozenset(),
    code_regex=_NEVER_MATCH,
    menu_keys=(),
    paste_prompts=(),
    sign_in_prompts=(),
    success_detector=None,
    logout_argv=None,
    logout_menu_key=None,
    model_regex=r"gpt-[a-z0-9][a-z0-9.-]{0,62}",
    lockdown_tools=frozenset(),
    lockdown_init_required=False,
    error_texts=CODEX_ERROR_TEXTS,
    unverified=(
        (
            "the JSONL event and item shapes of a SUCCESSFUL call: not captured (O2 case 2 of"
            " 2026-10-24 reached only the dead-token failure shape, which IS captured; the"
            " success and schema shapes wait for the user's re-login, then cases 2/3 rerun)."
            " The parser fails closed on anything outside the kit's documented item model (B13)"
        ),
        (
            "login_url_hosts: the device-auth screen and its URL host (the plan names the"
            " expected host, B13) are not captured; the empty set refuses every sign-in URL"
            " until the transcript exists (B13)"
        ),
        (
            "code_regex: the shape of the one-time code 'codex login --device-auth' prints is"
            " not captured, so no code is ever extracted from a sign-in screen (B13)"
        ),
        "the sign-out command (logout_argv, logout_menu_key): not captured (B13)",
        (
            "quota and throttle texts: not captured; they classify as CLI_ERROR until O2 sees"
            " them (the account's token was revoked before any quota could show, O2 2026-10-24)"
        ),
        (
            "the schema enforcement of --output-schema: not captured (O2 case 3 settles it);"
            " core validates the answer against the schema in any case (B2)"
        ),
        (
            "the read-only sandbox start and the musl segfault of issue #14474 in the container:"
            " the binary starts and streams under the wrapper (O2 case 2, 2026-10-24), but no"
            " tool execution under the sandbox is captured yet (brain plan C14;"
            " SANDBOX_UNAVAILABLE keeps the provider disabled if it cannot start)"
        ),
        "tree_sha256: pinned by the release channel (B10)",
    ),
)
"""ChatGPT via the Codex CLI 0.162.1 (brain plan wave 2.1, task B13; O2 CAPTURED 2026-10-15:
version, ``login status`` signed in, invalid-flag rejection; O2 CAPTURED 2026-10-24: signed-out
status ``Not logged in``/exit 1, and a call dying on the revoked token). The prompt is piped on
stdin."""


# --- Grok (grok_cli) ------------------------------------------------------------------------------

GROK_VERSION_PIN: Final = "1.0.52"
"""Brain plan section 4 (Grok Build 1.0.52); O2 grok 05 captured
``grok 1.0.52 (0920c8169e27)``."""

GROK_ARGV: Final[tuple[str, ...]] = (
    "--no-auto-update",
    "--cwd",
    "{cwd}",
    "-p",
    "{prompt}",
    "--output-format",
    "json",
    "--json-schema",
    "{schema_json}",
    "-m",
    "{model}",
    "--max-turns",
    "1",
    "--disable-web-search",
    "--no-subagents",
    "--no-plan",
    "--tools",
    "todo_write",
    "--disallowed-tools",
    "run_terminal_cmd,grep,read_file,search_replace,list_dir,web_search,web_fetch,todo_write,task,Agent",
)
"""O2 finding 7's recommended B13 argv, derived from the captured strict call 02c.

The capture also passed the inactive ``write_file`` denylist entry and a capture-only
``--debug-file``; the recommendation omits both. This tuple is not a verbatim captured argv.
``--tools todo_write`` restricts the tool set to one tool and the denylist then removes it
(the 2c debug log: todo_write "recognized but not enabled"). Never ``--sandbox`` (C14; kernel
namespaces are unavailable in the container). Finding 12's hidden flags (``--storage-mode``
and friends) stay UNVERIFIED and unused until captured."""

GROK_ERROR_TEXTS: Final[tuple[ErrorText, ...]] = (
    ErrorText(
        r"unexpected argument",
        BrainReason.CLI_ERROR,
        Provenance.CAPTURED,
        _O2_GROK + "/04-invalid-flag.txt (stderr; exit 2, empty stdout; the leading 'error:'"
        " prefix is stripped before matching)",
    ),
    ErrorText(
        r"invalid value",
        BrainReason.CLI_ERROR,
        Provenance.CAPTURED,
        _O2_GROK + "/04b-invalid-value.txt (stderr; exit 2)",
    ),
)
"""The captured clap argument errors (O2 grok 04/04b). No grok quota, throttle or signed-out CALL
text is captured, so any of them is CLI_ERROR, never a guessed reason
(the plan's evidence order)."""

GROK_SPEC: Final = ProviderSpec(
    provider=ProviderId.GROK_CLI,
    binary_name="grok",
    version_pin=GROK_VERSION_PIN,
    version_argv=("--version",),
    version_regex=r"grok (\d+\.\d+\.\d+) \([0-9a-f]+\)",
    tree_sha256=None,
    argv_template=GROK_ARGV,
    prompt_via=PromptVia.ARGV,
    system_via=SystemVia.PROMPT,
    prompt_max_bytes=MAX_ARG_BYTES,
    io_mode=IoMode.PIPE,
    output_kind=OutputKind.GROK_JSON_ENVELOPE,
    schema_mode=SchemaMode.NATIVE,
    env_required=(("GROK_DISABLE_AUTOUPDATER", "1"), ("GROK_MEMORY", "0")),
    autoupdate_env=("GROK_DISABLE_AUTOUPDATER", "1"),
    status_argv=("models",),
    status_parser=StatusParser.GROK_MODELS_STATUS,
    login_argv=("login", "--device-auth"),
    login_kind=LoginKind.DEVICE_CODE,
    login_url_hosts=frozenset(),
    code_regex=_NEVER_MATCH,
    menu_keys=(),
    paste_prompts=(),
    sign_in_prompts=(),
    success_detector=None,
    logout_argv=None,
    logout_menu_key=None,
    model_regex=r"grok-[a-z0-9][a-z0-9.-]{0,62}",
    lockdown_tools=frozenset(),
    lockdown_init_required=False,
    error_texts=GROK_ERROR_TEXTS,
    unverified=(
        (
            "the failure shapes of the json envelope (quota, overload, refusal texts and any"
            " failure stopReason): not captured; they classify as CLI_ERROR until O2 sees them"
            " (B13)"
        ),
        (
            "tool-event visibility: the json envelope carries no tool field (O2 finding 7), so"
            " the lockdown rests on the pinned argv denylist until a streaming-json capture shows"
            " a tool event (B13)"
        ),
        (
            "login_url_hosts and code_regex: the device-auth screen of 'grok login"
            " --device-auth' is not captured; the empty host set refuses every sign-in URL and"
            " no code is extracted (B13)"
        ),
        "the sign-out command (logout_argv, logout_menu_key): not captured (B13)",
        (
            "the signed-out text of a CALL: not captured; the status command's signed-out text"
            " 'You are not authenticated.' IS captured (O2 2026-10-24, s11); the binary's"
            " 'No cached credentials found' string stays unused (UNVERIFIED in the O2 README)"
            " (B13)"
        ),
        (
            "model_regex: the account's model list held only grok-4.7 (O2 finding 1); other"
            " grok-* ids are admitted by the grammar but unproven (B12)"
        ),
        "tree_sha256: pinned by the release channel (B10)",
    ),
)
"""Grok Build 1.0.52 (brain plan wave 2.2, task B13; O2 CAPTURED 2026-10-15: status, success
envelope, schema conflict and the unsatisfiable hang, both argument errors, version; O2 CAPTURED
2026-10-24: the signed-out status text). The prompt travels in the argument vector."""


# --- prepared provider metadata; no execution profile is admitted -------------------------------

KIMI_VERSION_PIN: Final = "2.1.1"
COPILOT_VERSION_PIN: Final = "1.0.95"

KIMI_ARGV: Final = (
    "-p",
    "{prompt}",
    "--output-format",
    "stream-json",
    "--model",
    "{model}",
)
"""Pinned package option definitions and the approved ai-tools plan prompt-mode recipe.
The leased account's fifteen deny rules are checked by providers.kimi.prep before launch.
"""

COPILOT_ARGV: Final = (
    "-p",
    "{prompt}",
    "--output-format",
    "json",
    "--model",
    "{model}",
    "--no-ask-user",
    "--no-auto-update",
    "--no-custom-instructions",
    "--disable-builtin-mcps",
    "--deny-tool",
    "shell,write,read,url,memory",
    "--log-level",
    "error",
)
"""Pinned native help options and the bundled comma-delimited denied-rule normalizer.
These are source preparations; the native rule-acceptance canary still precedes admission.
"""

KIMI_SPEC: Final = ProviderSpec(
    provider=ProviderId.KIMI_CLI,
    binary_name="kimi",
    version_pin=KIMI_VERSION_PIN,
    version_argv=("--version",),
    version_regex=_NEVER_MATCH,
    tree_sha256=None,
    argv_template=KIMI_ARGV,
    prompt_via=PromptVia.ARGV,
    system_via=SystemVia.PROMPT,
    prompt_max_bytes=MAX_ARG_BYTES,
    io_mode=IoMode.PIPE,
    output_kind=OutputKind.KIMI_STREAM_JSON,
    schema_mode=SchemaMode.EXTRACT,
    env_required=(
        ("KIMI_CODE_NO_AUTO_UPDATE", "1"),
        ("KIMI_DISABLE_TELEMETRY", "1"),
        ("KIMI_DISABLE_CRON", "1"),
    ),
    autoupdate_env=("KIMI_CODE_NO_AUTO_UPDATE", "1"),
    status_argv=None,
    status_parser=StatusParser.NONE,
    login_argv=("login",),
    login_kind=LoginKind.DEVICE_CODE,
    login_url_hosts=frozenset(),
    code_regex=_NEVER_MATCH,
    menu_keys=(),
    paste_prompts=(),
    sign_in_prompts=(),
    success_detector=None,
    logout_argv=None,
    logout_menu_key=None,
    model_regex=_NEVER_MATCH,
    lockdown_tools=frozenset(),
    lockdown_init_required=False,
    error_texts=(),
    unverified=(
        "version_regex and model_regex: await pinned installed CLI output (B14 O2)",
        "login_url_hosts, code_regex and sign-out: await official portal login (B14 O2)",
        "success/schema/signed-out captures S01/S02/S10-S11 and quotas: pending (B14 O2)",
        "hook output shares assistant content: prove no hooks at the launch boundary (B14 O2)",
        "tree_sha256 and SAFE_BOX execution profile/pre-call deny checks: pending (B10/B14)",
    ),
)

COPILOT_SPEC: Final = ProviderSpec(
    provider=ProviderId.COPILOT_CLI,
    binary_name="copilot",
    version_pin=COPILOT_VERSION_PIN,
    version_argv=("--version",),
    version_regex=_NEVER_MATCH,
    tree_sha256=None,
    argv_template=COPILOT_ARGV,
    prompt_via=PromptVia.ARGV,
    system_via=SystemVia.PROMPT,
    prompt_max_bytes=MAX_ARG_BYTES,
    io_mode=IoMode.PIPE,
    output_kind=OutputKind.COPILOT_JSONL,
    schema_mode=SchemaMode.EXTRACT,
    env_required=(("COPILOT_HOME", "{home}/.copilot"), ("COPILOT_AUTO_UPDATE", "false")),
    autoupdate_env=("COPILOT_AUTO_UPDATE", "false"),
    status_argv=None,
    status_parser=StatusParser.NONE,
    login_argv=("login", "--device-code"),
    login_kind=LoginKind.DEVICE_CODE,
    login_url_hosts=frozenset(),
    code_regex=_NEVER_MATCH,
    menu_keys=(),
    paste_prompts=(),
    sign_in_prompts=(),
    success_detector=None,
    logout_argv=None,
    logout_menu_key=None,
    model_regex=_NEVER_MATCH,
    lockdown_tools=frozenset(),
    lockdown_init_required=False,
    error_texts=(),
    unverified=(
        "version_regex and model_regex: await pinned installed CLI output (B13 O2)",
        "login_url_hosts, code_regex and sign-out: await official portal login (B13 O2)",
        "success/schema/signed-out captures S01/S02/S10-S11 and quotas: pending (B13 O2)",
        "tree_sha256 and SAFE_BOX execution profile/pre-call account checks: pending (B10/B13)",
    ),
)

PREPARED_SPECS: Final[Mapping[ProviderId, ProviderSpec]] = MappingProxyType(
    {ProviderId.KIMI_CLI: KIMI_SPEC, ProviderId.COPILOT_CLI: COPILOT_SPEC}
)
"""Metadata only. ``spec_of`` deliberately admits neither prepared provider.

Pinned-package evidence: canonical .cache/integration/p8-resume-20261201/
p8-provider-bundles/pinned-cli-static-options.json (static archive/member SHA256 and offsets).
No tree, version-output grammar, model choice, login host or quota is invented here.
Copilot Free's existing NEVER_FINAL policy remains in brain_ensemble, not this CLI metadata.
"""


SPECS: Final[Mapping[ProviderId, ProviderSpec]] = MappingProxyType(
    {
        ProviderId.CLAUDE_CLI: CLAUDE_SPEC,
        ProviderId.AGY_CLI: AGY_SPEC,
        ProviderId.CODEX_CLI: CODEX_SPEC,
        ProviderId.GROK_CLI: GROK_SPEC,
    }
)
"""The providers the runner can call now (brain plan wave 1, plus ChatGPT and Grok of wave 2 by
task B13); B14 and B15 add one row each."""


def spec_of(provider: ProviderId) -> ProviderSpec:
    """The spec of ``provider``.

    Raises:
        ValueError: the provider has no spec yet (it cannot be called).
    """
    spec = SPECS.get(provider)
    if spec is None:
        raise ValueError(f"no provider spec for {provider.value}")
    return spec
