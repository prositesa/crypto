"""FN20 DATA boundary: two original fake Claude children, actual drain/watch/parser.

This is not authenticated Core/IMAGE, provider/model, installed release, root UID,
Grok/all-provider lockdown or full P1/P2/phase acceptance. The public profile
supplies data caps/watch configuration only; no readiness pin or authority is made.
The existing run_owned helper owns the driver SID and its children through cleanup.
"""

import copy
import json
import sys
from pathlib import Path
from typing import Any, Final

from tests.conftest import PROJECT_ROOT
from tests.security.test_untrusted_text import _CORPUS
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import run_owned
from tests.unit.brain.pack_builders import changed, decision_answer, evidence_pack

# Original output contract: 8 items/list, 200 chars/item; corpus rows max66 chars.
SPEC_LIST_ITEMS: Final = 8
SPEC_ITEM_CHARS: Final = 200
ROWS_PER_ITEM: Final = 3
LIST_FIELDS: Final = (
    "key_risks",
    "reasons_not_to_trade",
    "self_critique.assumptions",
    "self_critique.contradicting_evidence",
    "self_critique.what_makes_it_wrong",
)
SCALAR_FIELDS: Final = (
    "invalidation.condition",
    "decisive_factors.0.why",
    "advisors.deviation_reason",
    "self_critique.why",
)

CHILD = r"""import asyncio
import json
import os
import signal
import subprocess
import sys
from pathlib import Path

root, work = map(Path, sys.argv[1:3])
sys.path[:0] = [str(root), str(root / 'src')]
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.cli_fixtures import load
from tests.unit.brain.fakecli import behaviour_of, fake_argv, fixture_path, write_fake
from tests.unit.brain.pack_builders import DECISION, call_request, evidence_pack
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_cli import classify, parse_stdout
from trader_domain.brain_outputs import Parsed, parse_output, schema_bytes, structured_view
from trader_domain.brain_specs import CLAUDE_SPEC, render_argv, render_env
from trader_domain.brain_wire import BrainReason
from trader_harness.supervisor.runner import API_TIMEOUT_MARGIN_MS
from trader_safebox.attestd.answer import extract_answer
from trader_safebox.attestd.drain import DrainLimits, drain_owned_pipes
from trader_safebox.attestd.live_watch import watch_for
from trader_safebox.attestd.spawn_profile import load_profiles

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
provider = ProviderId.CLAUDE_CLI
pack = evidence_pack()
request = call_request(pack, DECISION)
data = json.loads((work / 'case.json').read_text(encoding='utf-8'))
table = load_profiles((root / 'src/trader_safebox/attestd/data/deciders.toml').read_bytes())
profile = next(row for row in table.profiles if row.provider == provider.value)
# This is the DATA-level drainer, not limits_for/HelperExecution/launch admission.
assert profile.stderr_cap_bytes is not None
assert profile.outer_timeout_ms is not None
limits = DrainLimits(dict(table.limits)['raw_output_cap_bytes'], profile.stderr_cap_bytes)
watch = watch_for(profile, 'FINAL')


def prepare(name):
    folder = work / name
    folder.mkdir()
    home, temporary, empty = folder / 'home', folder / 'tmp', folder / 'empty'
    for path in (home, temporary, empty):
        path.mkdir()
    scenario = 'S01' if name == 'corpus' else 'S09'
    behaviour = behaviour_of(provider, scenario)
    if name == 'tool':
        # Hold the actual original fake after writing; the watcher must stop it.
        behaviour['sleep_s'] = WAIT_S
    launcher = write_fake(folder, provider, scenario, behaviour)
    if name == 'corpus':
        replay = json.loads(fixture_path(provider, scenario).read_text(encoding='utf-8'))
        events = [json.loads(line) for line in replay['input']['stdout_lines']]
        results = 0
        for event in events:
            if event['type'] == 'assistant':
                for block in event.get('message', {}).get('content', []):
                    if block.get('type') == 'tool_use' and block.get('name') == 'StructuredOutput':
                        block['input'] = data['answer']
            if event['type'] == 'result':
                results += 1
                event['structured_output'] = data['answer']
                event['result'] = json.dumps(data['answer'], ensure_ascii=True)
                assert event['structured_output'] == data['answer']
        assert results == 1
        replay['input']['stdout_lines'] = [json.dumps(event, ensure_ascii=True) for event in events]
        replay['provenance'] = 'SYNTHETIC'
        replay['derivation'] = (
            'Original S01 envelopes; original corpus in DecisionV1 free text only.'
        )
        replay['expect']['output_json'] = json.dumps(
            data['answer'], separators=(',', ':'), ensure_ascii=True,
        )
        supplied = folder / 'corpus-replay.json'
        supplied.write_text(json.dumps(replay, ensure_ascii=True), encoding='utf-8')
        config_path = launcher.with_suffix('.json')
        config = json.loads(config_path.read_text(encoding='utf-8'))
        config['fixture'] = str(supplied)
        config_path.write_text(json.dumps(config), encoding='utf-8')
        answer_size = len(json.dumps(data['answer']).encode('utf-8'))
        assert answer_size <= dict(table.limits)['answer_cap_bytes']
    system = folder / 'system.txt'
    system.write_text(request.system_text, encoding='utf-8')
    arguments = list(render_argv(CLAUDE_SPEC, {
        'schema_json': schema_bytes(DECISION).decode('utf-8'),
        'model': request.model_id,
        'system_file': str(system),
    }))
    environment = dict(render_env(CLAUDE_SPEC, {
        'home': str(home), 'tmp': str(temporary),
        'api_timeout_ms': str(profile.outer_timeout_ms - API_TIMEOUT_MARGIN_MS),
    }))
    compile(launcher.read_bytes(), str(launcher), 'exec', dont_inherit=True)
    return launcher, arguments, environment, empty


async def capture(name):
    launcher, arguments, environment, empty = prepare(name)
    process = subprocess.Popen(
        [*fake_argv(launcher), *arguments], stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=environment, cwd=empty,
    )
    pending_fds = []
    try:
        assert process.stdin is not None
        assert process.stdout is not None and process.stderr is not None
        pending_fds.append(os.dup(process.stdout.fileno()))
        pending_fds.append(os.dup(process.stderr.fileno()))
        process.stdout.close()
        process.stderr.close()
        process.stdin.write(request.user_text.encode('utf-8'))
        process.stdin.close()
        out_fd, err_fd = pending_fds
        pending_fds = []  # Ownership transfers to the production drainer.
        async with asyncio.timeout(WAIT_S):
            drained = await drain_owned_pipes(out_fd, err_fd, limits=limits, watch=watch)
        if name == 'tool':
            assert drained.lockdown and drained.stop is None
            assert process.poll() is None, 'held original tool fake ended before cancellation'
            process.kill()
        else:
            assert not drained.lockdown and drained.stop is None
        returncode = process.wait(timeout=WAIT_S)
        return drained, returncode
    finally:
        for descriptor in pending_fds:
            os.close(descriptor)
        if process.poll() is None:
            process.kill()
            process.wait(timeout=WAIT_S)
        for stream in (process.stdin, process.stdout, process.stderr):
            if stream is not None:
                stream.close()


async def main():
    clean, returncode = await capture('corpus')
    assert returncode == 0
    answer = extract_answer(
        provider.value, clean.stdout, version=profile.version,
        exit_code=returncode, signal=None, stop=clean.stop,
    )
    assert answer is not None
    # Captured answer equality is checked BEFORE the closed parser strips text.
    assert json.loads(answer) == data['answer']
    parsed = parse_output(answer, DECISION, request, pack, symbol='BTCUSDT')
    assert isinstance(parsed, Parsed)
    assert structured_view(parsed.answer) == data['expected_structured']

    stopped, returncode = await capture('tool')
    assert returncode == -signal.SIGKILL
    assert extract_answer(
        provider.value, stopped.stdout, version=profile.version,
        exit_code=None, signal=-returncode, stop=stopped.stop,
    ) is None
    stdout, stderr = stopped.stdout.decode('utf-8'), stopped.stderr.decode('utf-8')
    original = load(fixture_path(provider, 'S09'))
    classification = classify(
        provider, None, -returncode, stdout, stderr, parse_stdout(provider, stdout),
        now_utc=original.now_utc,
    )
    assert classification.reason is BrainReason.LOCKDOWN_VIOLATION
    assert classification.detail_code == 'init_tool:Bash'


asyncio.run(main())
print('FN20_CLI_BOUNDARY_DATA_GREEN')
"""


def _carrier_values(answer: dict[str, Any]) -> list[str]:
    return [
        *answer["key_risks"],
        *answer["reasons_not_to_trade"],
        *answer["self_critique"]["assumptions"],
        *answer["self_critique"]["contradicting_evidence"],
        *answer["self_critique"]["what_makes_it_wrong"],
        answer["invalidation"]["condition"],
        answer["decisive_factors"][0]["why"],
        answer["advisors"]["deviation_reason"],
        answer["self_critique"]["why"],
    ]


def _with_corpus(answer: dict[str, Any]) -> dict[str, Any]:
    payloads = [row["text"] for row in _CORPUS]
    assert len(payloads) == 124
    expected_carriers: list[str] = []
    cursor = 0
    for path in LIST_FIELDS:
        values = []
        for _ in range(SPEC_LIST_ITEMS):
            group = payloads[cursor : cursor + ROWS_PER_ITEM]
            assert len(group) == ROWS_PER_ITEM
            value = "\n".join(group)
            assert len(value) <= SPEC_ITEM_CHARS
            values.append(value)
            cursor += ROWS_PER_ITEM
        expected_carriers.extend(values)
        answer = changed(answer, path, values)
    for path in SCALAR_FIELDS:
        value = payloads[cursor]
        assert len(value) <= SPEC_ITEM_CHARS
        answer = changed(answer, path, value)
        expected_carriers.append(value)
        cursor += 1
    assert cursor == len(payloads)
    carriers = _carrier_values(answer)
    assert carriers == expected_carriers
    assert all(any(payload in carrier for carrier in carriers) for payload in payloads)
    return answer


def _expected_structured(answer: dict[str, Any]) -> dict[str, Any]:
    """Original fixture data minus an independent, explicit list of free-text fields."""
    expected = copy.deepcopy(answer)
    for field in (
        "thesis",
        "bull_case",
        "bear_case",
        "rationale",
        "key_risks",
        "reasons_not_to_trade",
    ):
        del expected[field]
    del expected["invalidation"]["condition"]
    for factor in expected["decisive_factors"]:
        del factor["why"]
    del expected["advisors"]["deviation_reason"]
    for field in ("assumptions", "contradicting_evidence", "what_makes_it_wrong", "why"):
        del expected["self_critique"][field]
    return expected


def test_original_fake_cli_corpus_and_tool_stop_through_owned_drain(tmp_path: Path) -> None:
    baseline = decision_answer(evidence_pack())
    answer = _with_corpus(baseline)
    expected = _expected_structured(baseline)
    assert expected["action"] == "ENTER_LONG"
    assert expected["self_critique"]["overconfident"] is False
    (tmp_path / "case.json").write_text(
        json.dumps({"answer": answer, "expected_structured": expected}, ensure_ascii=True),
        encoding="utf-8",
    )
    compile(CHILD, "fn20-cli-boundary-driver.py", "exec", dont_inherit=True)
    completed = run_owned(
        [sys.executable, "-I", "-B", "-c", CHILD, str(PROJECT_ROOT), str(tmp_path)],
        cwd=tmp_path,
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == "FN20_CLI_BOUNDARY_DATA_GREEN\n"
