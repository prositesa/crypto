from trader.config.settings import build_settings
from trader.config.bootstrap import parse_bootstrap
from trader.config.rows import ConfigRow, ActorRef
from trader.config.vocab import ActorKind, KeyClass
from trader.config.errors import ConfigError
from trader.config import keys
from trader.config.keys import default_registry

BOOT = parse_bootstrap(r"""
[paths]
data_dir = 'C:\TD\data'
backups_dir = 'C:\TD\backups'
logs_dir = 'C:\TD\logs'
run_dir = 'C:\TD\run'
[dashboard]
port = 8765
[ipc]
kind = 'named_pipe'
[release]
current = '0.1.0'
""")
reg = default_registry()
HUMAN = ActorRef(kind=ActorKind.HUMAN)
SYSTEM = ActorRef(kind=ActorKind.SYSTEM)


def AI(role="RISK_GOVERNOR"):
    return ActorRef(kind=ActorKind.AI, role=role, episode_id="ep1")


def row(key, value_json, version=1, actor=HUMAN, cls=None, tname=None, rationale=None, ev=()):
    k = reg.resolve(key)
    return ConfigRow(key=key, key_class=cls or k.cls, type_name=tname or k.type_name, value_json=value_json,
                     version=version, ts_utc_ns=1, actor=actor, rationale=rationale, evidence_refs=ev)


def try_(label, rows):
    try:
        s = build_settings(BOOT, rows)
        print("ACCEPTED", label)
        return s
    except ConfigError as e:
        print("refused ", label, "|", str(e)[:200])
    except Exception as e:
        print("EXC     ", label, type(e).__name__, str(e)[:200])


try_("defaults", [])
try_("live_requires 1", [row("phase.live_requires", "1")])
try_("live_requires 18", [row("phase.live_requires", "18")])
try_("live_requires 19", [row("phase.live_requires", "19")])
try_("live_requires 20", [row("phase.live_requires", "20")])
try_("live_requires 19.0", [row("phase.live_requires", "19.0")])
try_("live_requires 1.9e1", [row("phase.live_requires", "1.9e1")])
try_("exit gate false", [row("phase.01.exit.user_approval", "false")])
try_("exit gate 1", [row("phase.01.exit.user_approval", "1")])
try_("bool 1", [row("setup.complete", "1")])
try_("bool 'true'", [row("setup.complete", '"true"')])
try_("bool true", [row("setup.complete", "true")])
try_("provider claude on", [row("provider.claude_cli.enabled", "true")])
try_("provider agy on", [row("provider.agy_cli.enabled", "true")])
try_("provider gemini on", [row("provider.gemini_api.enabled", "true")])
try_("provider anthropic_api on", [row("provider.anthropic_api.enabled", "true")])
try_("exchange env demo", [row("exchange.env", '"demo"')])
try_("exchange env LIVE upper", [row("exchange.env", '"LIVE"')])
try_("isolation L2 no harness", [row("sec.isolation.level", '"L2"')])
try_("isolation l1 lower", [row("sec.isolation.level", '"l1"')])
try_("confirm OFF", [row("sec.gov.confirm_policy", '"OFF"')])
try_("loosen delay 1", [row("sec.gov.loosen_effect_delay_s", "1")])
try_("loosen delay 0", [row("sec.gov.loosen_effect_delay_s", "0")])
try_("loosen interval 1", [row("sec.gov.loosen_min_interval_s", "1")])
try_("max_loosen_step OFF", [row("sec.gov.max_loosen_step_fraction", '"OFF"')])
try_("max_loosen_step 0.5", [row("sec.gov.max_loosen_step_fraction", "0.5")])
try_("max_loosen_step 1e308", [row("sec.gov.max_loosen_step_fraction", "1e308")])
try_("max_loosen_step 1e999", [row("sec.gov.max_loosen_step_fraction", "1e999")])
try_("max_loosen_step 1e-320", [row("sec.gov.max_loosen_step_fraction", "1e-320")])
try_("max_loosen_step true", [row("sec.gov.max_loosen_step_fraction", "true")])
try_("max_loosen_step NaN", [row("sec.gov.max_loosen_step_fraction", "NaN")])
try_("max_loosen_step 5 (500%)", [row("sec.gov.max_loosen_step_fraction", "5")])
try_("privacy abs true", [row("privacy.external_absolute_values", "true")])
try_("busy timeout huge", [row("runtime.db.busy_timeout_ms", str((1 << 31) - 1))])
try_("autocheckpoint huge", [row("runtime.db.wal_autocheckpoint_pages", str((1 << 31) - 1))])
try_("hold_awake bad", [row("runtime.power.hold_awake", '"NEVER"')])
try_("live_requires_ac false", [row("runtime.power.live_requires_ac", "false")])
try_("outage flatten 1s", [row("ai_outage.flatten_after_s", "1"), row("ai_outage.position_policy", '"FLATTEN_AFTER"')])
try_("AI writes H", [row("setup.complete", "true", actor=AI())])
try_("AI writes C-restrictable", [row("universe.eligible.quote_assets", '["USDT"]', actor=AI())])
try_("human restricts quote ok", [row("universe.eligible.quote_assets", '["USDT"]')])
try_("human adds quote BUSD", [row("universe.eligible.quote_assets", '["USDT","BUSD"]')])
try_("human empty quote", [row("universe.eligible.quote_assets", "[]")])
try_("C const require_status", [row("universe.eligible.require_status", '"TRADING"')])
try_("class mismatch", [row("setup.complete", "true", cls=KeyClass.A)])
try_("type mismatch", [row("setup.complete", "true", tname="int")])
try_("active_set by AI w/ evidence", [row("universe.active_set", '["BTCUSDT"]', actor=AI(), rationale="r", ev=("e1",))])
try_("active_set by AI no evidence", [row("universe.active_set", '["BTCUSDT"]', actor=AI())])
try_("active_set by human", [row("universe.active_set", '["BTCUSDT"]')])
try_("active_set wrong role", [row("universe.active_set", '["BTCUSDT"]', actor=AI("OTHER"), rationale="r", ev=("e1",))])
try_("active_set lower sym", [row("universe.active_set", '["btcusdt"]', actor=AI(), rationale="r", ev=("e1",))])
try_("active_set empty", [row("universe.active_set", "[]", actor=AI(), rationale="r", ev=("e1",))])
try_("active_set dup", [row("universe.active_set", '["BTCUSDT","BTCUSDT"]', actor=AI(), rationale="r", ev=("e1",))])
try_("active_set whitespace rationale", [row("universe.active_set", '["BTCUSDT"]', actor=AI(), rationale="   ", ev=("e1",))])
for name in ["risk.limits.max_leverage", "live_authorized", "sec.stepup.max_failures", "withdraw.enabled",
             "margin.type", "sec.target.vault_main", "sec.target.Bad", "inv.x", "exchange.base_url",
             "binance.api_key", "runtime.live_authorized", "phase.ceiling", "sec.mfa.enabled", "x.transfer.y",
             "exchange.margin_type", "runtime.asset_mode"]:
    try:
        reg.resolve(name)
        print("RESOLVES", name)
    except ConfigError as e:
        print("resolve refused", name, [i.kind.value for i in e.issues])


def target_row(value):
    return ConfigRow(key="sec.target.vault_main", key_class=KeyClass.H, type_name="secret_ref",
                     value_json=value, version=1, ts_utc_ns=1, actor=HUMAN)


try_("secret-shaped target", [target_row('"' + "a" * 41 + '"')])
try_("target name ok", [target_row('"trader_binance_trade"')])
try_("target name with secret=", [target_row('"x_secret_abc"')])
try_("version gap", [row("setup.step", "1", version=2)])
try_("dup version", [row("setup.step", "1", version=1), row("setup.step", "2", version=1)])
try_("version 1,2 latest wins", [row("setup.step", "1", version=1), row("setup.step", "2", version=2)])
try_("v1 invalid, v2 valid", [row("setup.step", "99", version=1), row("setup.step", "2", version=2)])
try_("v1 AI-written H, v2 human", [row("setup.step", "1", version=1, actor=AI()), row("setup.step", "2", version=2)])
try_("dup json key", [row("setup.step", '{"a":1,"a":2}')])
try_("session filter on no window", [row("trigger.session_filter.enabled", "true")])
try_("window 00:00-00:00", [row("trigger.session_filter.enabled", "true"), row("trigger.session_filter.windows_utc", '["00:00-00:00"]')])
try_("window 24:00", [row("trigger.session_filter.enabled", "true"), row("trigger.session_filter.windows_utc", '["00:00-24:00"]')])
try_("window 23:59-00:01", [row("trigger.session_filter.enabled", "true"), row("trigger.session_filter.windows_utc", '["23:59-00:01"]')])
try_("harness identity at L1", [row("runtime.harness.identity", '"x"')])
s = try_("defaults2", [])
print({k: s.values[k] for k in ["phase.live_requires", "phase.01.exit.user_approval", "exchange.env", "sec.isolation.level"]})
print(s.start_posture, s.code_constants)
try:
    s.values["x"] = 1
except TypeError as e:
    print("values immutable:", e)
