from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WORK=ROOT/'.claude/worktrees/p5-paper-model-keys'
Q=Path(__file__).resolve().parent
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=WORK,text=True).strip().startswith('cac541887')
assert subprocess.check_output(['git','rev-parse','--abbrev-ref','HEAD'],cwd=WORK,text=True).strip()=='codex/p5-paper-model-keys'
assert not subprocess.check_output(['git','status','--porcelain'],cwd=WORK)
claim=json.loads((Q/'CLAIM.json').read_text(encoding='utf-8'))
before={name:(WORK/name).read_bytes() for name in claim['scope']}
assert not (Q/'SOURCE_BEFORE.json').exists()
(Q/'SOURCE_BEFORE.json').write_text(json.dumps({name:hashlib.sha256(data).hexdigest() for name,data in before.items()},indent=2)+'\n',encoding='utf-8')
for name,data in before.items():
    saved=Q/'before'/name;saved.parent.mkdir(parents=True,exist_ok=True);saved.write_bytes(data)

def edit(name,old,new):
    path=WORK/name;value=path.read_text(encoding='utf-8');assert value.count(old)==1,(name,old)
    path.write_text(value.replace(old,new,1),encoding='utf-8',newline='\n')

section='''# --- Phase 5 E15 keyless PAPER model (class H, AI reach NEVER) -----------------------------
_P5_E15: Final = "P5 E15, PLAN section 8: proposed default, to be calibrated by evidence"
PAPER_LATENCY_SOURCE: Final[Key[str]] = Key(
    name="paper.latency.source",
    cls=KeyClass.H,
    annotation=Literal["MEASURED_REST_RTT"],
    type_name="str",
    default=with_default("MEASURED_REST_RTT"),
    source=f"{_P5_E15}. Actual per-host measured REST RTT; no zero latency fallback",
)
PAPER_IMPACT_COEFFICIENT: Final = decimal_key(
    "paper.impact.coefficient",
    default=Decimal("0"),
    ge=_ZERO,
    le=_ZERO,
    source=f"{_P5_E15}. PaperSettings v1 implements only zero impact (pure book walk)",
)
PAPER_QUEUE_AHEAD_FACTOR: Final = decimal_key(
    "paper.queue.ahead_factor",
    default=Decimal("1.0"),
    ge=_ONE,
    le=_ONE,
    source=f"{_P5_E15}. PaperSettings v1 implements only the unit queue factor",
)
PAPER_FAULT_RATE: Final = decimal_key(
    "paper.fault.rate",
    default=Decimal("0.002"),
    ge=_ZERO,
    le=_ONE,
    source=f"{_P5_E15}. Probability of lost replies and duplicated or delayed events",
)
PAPER_SEED: Final = int_key(
    "paper.seed",
    default=1,
    ge=0,
    source=f"{_P5_E15}. Deterministic keyless fill-model seed",
)
PHASE_5_PAPER_KEYS: Final[tuple[AnyKey, ...]] = (
    PAPER_LATENCY_SOURCE,
    PAPER_IMPACT_COEFFICIENT,
    PAPER_QUEUE_AHEAD_FACTOR,
    PAPER_FAULT_RATE,
    PAPER_SEED,
)


'''
edit('src/trader/config/keys.py','REGISTERED_KEYS: Final[tuple[AnyKey, ...]] = (',section+'REGISTERED_KEYS: Final[tuple[AnyKey, ...]] = (')
edit('src/trader/config/keys.py','    *PHASE_5_TOOL_KEYS,\n','    *PHASE_5_TOOL_KEYS,\n    *PHASE_5_PAPER_KEYS,\n')
edit('src/trader/config/keys.py','    Phase 5 E14 registers PHASE_5_TOOL_KEYS (the four ``exec.twap.*`` keys, C-26).','    Phase 5 E14 registers PHASE_5_TOOL_KEYS (the four ``exec.twap.*`` keys, C-26).\n    Phase 5 E15 registers PHASE_5_PAPER_KEYS (the five original keyless model defaults).')
path=WORK/'src/trader/config/deferred.py';value=path.read_text(encoding='utf-8')
for name in ('paper.latency.*','paper.impact.coefficient','paper.queue.ahead_factor','paper.fault.rate','paper.seed'):
    row=f'        ("{name}", None),\n';assert value.count(row)==1;value=value.replace(row,'',1)
old='''        note="the document fixes no literal and marks it UNCALIBRATED (latency measured on this "
        "PC, fees read from the account, no seed for the rest)",'''
assert value.count(old)==1
value=value.replace(old,'''        note="open fee-family names beyond the Phase 4 registered PAPER maker/taker rates; "
        "P5 E15 promotes its five concrete model settings separately",''',1)
path.write_text(value,encoding='utf-8',newline='\n')
edit('tests/unit/config/test_deferred_keys.py','    assert len(names) == 44  # Original 52 rows minus the eight rows promoted by P5 E11.','    assert len(names) == 39  # Original 52 minus E11 eight and E15 five promoted rows.')

defaults='''# Typed independently from the five literals in P5 E15, not derived from the registry.
PHASE_5_PAPER_DEFAULTS: Mapping[str, object] = {
    "paper.latency.source": "MEASURED_REST_RTT",
    "paper.impact.coefficient": Decimal("0"),
    "paper.queue.ahead_factor": Decimal("1.0"),
    "paper.fault.rate": Decimal("0.002"),
    "paper.seed": 1,
}


@pytest.mark.parametrize("name", sorted(PHASE_5_PAPER_DEFAULTS))
def test_paper_model_defaults_reach_settings_without_an_execution_owner(
    settings: Settings, name: str
) -> None:
    expected = PHASE_5_PAPER_DEFAULTS[name]
    assert settings.values[name] == expected
    assert type(settings.values[name]) is type(expected)
    assert {key.name for key in k.PHASE_5_PAPER_KEYS} == set(PHASE_5_PAPER_DEFAULTS)


'''
edit('tests/unit/config/test_defaults.py','from collections.abc import Mapping\n','from collections.abc import Mapping\nfrom decimal import Decimal\n')
edit('tests/unit/config/test_defaults.py','def test_every_registered_default_is_covered_by_a_decision_row() -> None:',defaults+'def test_every_registered_default_is_covered_by_a_decision_row() -> None:')
edit('tests/unit/config/test_defaults.py','    covered |= set(PHASE_5_TOOL_DEFAULTS)  # P5 E14 (C-26): typed in in test_tool_keys.py','    covered |= set(PHASE_5_TOOL_DEFAULTS)  # P5 E14 (C-26): typed in in test_tool_keys.py\n    covered |= set(PHASE_5_PAPER_DEFAULTS)  # P5 E15: original fixed keyless model defaults.')

registry_tests='''

@pytest.mark.parametrize(
    ("name", "raw", "expected"),
    [
        ("paper.latency.source", "MEASURED_REST_RTT", "MEASURED_REST_RTT"),
        ("paper.impact.coefficient", "0", Decimal("0")),
        ("paper.queue.ahead_factor", "1.0", Decimal("1.0")),
        ("paper.fault.rate", "0.002", Decimal("0.002")),
        ("paper.seed", 1, 1),
    ],
)
def test_paper_model_keys_keep_original_native_types_and_no_ai_reach(
    name: str, raw: object, expected: object
) -> None:
    registry = default_registry()
    key = registry.resolve(name)
    assert key.cls is KeyClass.H
    rule = registry.rule_for(name)
    assert rule is not None and rule.ai_reach is AiReach.NEVER
    actual = registry.parse_value(key, json.dumps(raw))
    assert actual == expected and type(actual) is type(expected)
    for access in ("read", "write"):
        with pytest.raises(ConfigError) as refused:
            if access == "read":
                registry.check_ai_read(name)
            else:
                registry.check_ai_write(name, tool="config.set", role="CONFIG")
        assert refused.value.kinds == {IssueKind.CLASS_VIOLATION}


@pytest.mark.parametrize(
    ("name", "raw"),
    [
        ("paper.latency.source", "ZERO"),
        ("paper.latency.source", None),
        ("paper.latency.source", 1),
        ("paper.impact.coefficient", "1"),
        ("paper.impact.coefficient", "-1"),
        ("paper.impact.coefficient", 0),
        ("paper.queue.ahead_factor", "0"),
        ("paper.queue.ahead_factor", "2"),
        ("paper.queue.ahead_factor", 1),
        ("paper.fault.rate", "-0.001"),
        ("paper.fault.rate", "1.001"),
        ("paper.fault.rate", 0.002),
        ("paper.fault.rate", True),
        ("paper.seed", -1),
        ("paper.seed", True),
        ("paper.seed", "1"),
        ("paper.seed", 1.0),
    ],
)
def test_paper_model_refuses_coercion_or_unsupported_v1_settings(name: str, raw: object) -> None:
    registry = default_registry()
    with pytest.raises(ConfigError):
        registry.parse_value(registry.resolve(name), json.dumps(raw))
'''
path=WORK/'tests/unit/config/test_registry.py';value=path.read_text(encoding='utf-8')
assert 'import json\n' not in value and 'from decimal import Decimal\n' not in value
value=value.replace('import re\n','import json\nimport re\nfrom decimal import Decimal\n',1)
path.write_text(value+registry_tests,encoding='utf-8',newline='\n')

# The two generators are actual project pure consumers. No tests are imported.
sys.path.insert(0,str(WORK/'src'))
from trader.config.export import render_defaults_toml
from trader.config.deferred import render_markdown_table
(WORK/'config/settings/defaults.export.toml').write_text(render_defaults_toml(),encoding='utf-8',newline='\n')
path=WORK/'docs/evidence/step-1b/config-deferred-keys-and-bounds.md';value=path.read_text(encoding='utf-8')
start='<!-- deferred-keys:start -->\n';end='<!-- deferred-keys:end -->'
assert value.count(start)==value.count(end)==1
lo=value.index(start)+len(start);hi=value.index(end,lo)
path.write_text(value[:lo]+render_markdown_table()+value[hi:],encoding='utf-8',newline='\n')
for name in claim['scope']:
    if name.endswith('.py'):
        tree=ast.parse((WORK/name).read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize' and node.args:
                try: names=ast.literal_eval(node.args[0])
                except (ValueError,TypeError):continue
                assert 'request' not in (names.split(',') if isinstance(names,str) else names),name
subprocess.run(['git','diff','--check'],cwd=WORK,check=True)
print('Seven-file source authored; no native test or commit from this helper.',flush=True)
