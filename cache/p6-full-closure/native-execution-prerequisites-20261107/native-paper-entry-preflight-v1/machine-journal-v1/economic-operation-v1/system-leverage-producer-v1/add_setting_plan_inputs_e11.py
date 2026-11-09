import ast
import hashlib
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p5-native-paper-system-settings"
Q = Path(__file__).parent
p = W / "src/trader/sys/service/paper_plans.py"
before = p.read_bytes()
(Q / "ORIGINAL_PaperPlans_before_setting_inputs.py").write_bytes(before)
text = before.decode("utf-8")
text = text.replace("    EXEC_ENTRY_RESTING_ALLOWED,\n", "    EXEC_ENTRY_RESTING_ALLOWED,\n    EXEC_REPORT_WAIT_MS,\n", 1)
text = text.replace(
    "from trader.risk.engine import _NATIVE_PAPER_ENTRY_PREPARATION, RiskEngine\n",
    "from trader.risk.engine import (\n    _NATIVE_PAPER_ENTRY_PREPARATION,\n    _NATIVE_PAPER_SETTING_READ_ROLE,\n    _native_paper_setting_read_definition,\n    PaperSettingInputs,\n    RiskEngine,\n)\n", 1,
)
text = text.replace("from trader_domain.risk_intent import RiskBook\n", "from trader_domain.risk_intent import ENTRY_ACTIONS, RiskBook, TradeIntent\n", 1)
tree = ast.parse(text)
kind = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "NativePaperPlans")
anchor = next(n for n in kind.body if isinstance(n, ast.FunctionDef) and n.name == "retain_dispatch")
lines = text.splitlines(keepends=True)
position = sum(map(len, lines[:anchor.lineno - 1]))
method = '''    async def setting_inputs(
        self, intent: TradeIntent, *, deadline_ns: int
    ) -> NativePaperSettingInputs:
        """Bind the real latest P4 and read current H5 DATA, without an H1 lease."""
        for name, operation, code, namespace in _SETTING_PARENT_OPERATIONS:
            if (
                globals().get(name) is not operation
                or operation.__code__ is not code
                or operation.__globals__ is not namespace
            ):
                raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_PLAN_INPUTS_REQUIRED")
        owner = _PLAN_OWNED(self)
        if (
            type(intent) is not TradeIntent
            or intent.book is not RiskBook.PAPER
            or intent.action not in ENTRY_ACTIONS
        ):
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_ENTRY_INTENT_REQUIRED")
        task = asyncio.current_task()
        now = _MONO(owner.source.clock)
        wait = _GET(owner.settings, EXEC_REPORT_WAIT_MS)
        if task is None or type(deadline_ns) is not int or type(wait) is not int or wait <= 0:
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_INPUT_HORIZON_REQUIRED")
        deadline = min(deadline_ns, now + wait * NS_PER_MS)
        if now >= deadline:
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_INPUT_HORIZON_REQUIRED")
        held = _INTAKE_LATEST(owner.intake, intent)
        if held is None or held.answer is None or held.answer.approval is None:
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ACTUAL_LATEST_P4_REQUIRED")
        approval = held.answer.approval
        if _held(owner, approval) is not held:
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ACTUAL_LATEST_P4_REQUIRED")
        active = _active(owner)
        if active is None:
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ACTIVE_CONFIGURATION_REQUIRED")
        configuration, view = active
        root = _REPOSITORY_ROOT(owner.repository)
        role, code, namespace, closure, contents = _NATIVE_PAPER_SETTING_READ_ROLE
        if (
            role is not _native_paper_setting_read_definition
            or role.__code__ is not code
            or role.__globals__ is not namespace
            or namespace.get("_native_paper_setting_read_definition") is not role
            or role.__closure__ is not closure
            or any(
                cell.cell_contents is not value
                for cell, value in zip(closure or (), contents, strict=True)
            )
        ):
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_RISK_READ_REQUIRED")
        read = role(owner.risk)
        inputs = await read(owner.risk, held.intent, deadline_ns=deadline)
        _check_owners(owner)
        _check_risk(owner.risk)
        end = _MONO(owner.source.clock)
        if (
            asyncio.current_task() is not task
            or _REPOSITORY_ROOT(owner.repository) is not root
            or _held(owner, approval) is not held
            or _REPOSITORY_CONFIG(owner.repository, RiskBook.PAPER) is not configuration
            or _CONFIGURATION_CAPTURE(configuration) != view
            or type(inputs) is not PaperSettingInputs
            or end < now
            or end >= deadline
        ):
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_CURRENT_PARENT_CHANGED")
        spec = _INSTRUMENT(OwnedInstruments(_REPOSITORY_MARKET(owner.repository)), approval.key)
        profile = next((row for row in owner.venue.settings.profiles if row.key == approval.key), None)
        if spec is None or profile is None or not _profile_matches(profile, spec):
            raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_PROFILE_REQUIRED")
        return NativePaperSettingInputs(held, inputs, spec, profile, view, deadline)

'''
text = text[:position] + method + text[position:]
text += '''

@dataclass(frozen=True, slots=True)
class NativePaperSettingInputs:
    """Original latest P4 and current H5 DATA; no SYSTEM send/ENTRY permission."""

    held: IntakeResult
    inputs: PaperSettingInputs
    spec: InstrumentRiskSpec
    profile: VenueProfile
    configuration: NativePaperConfigView
    deadline_ns: int


_SETTING_PARENT_OPERATIONS = tuple(
    (name, operation, operation.__code__, operation.__globals__)
    for name in (
        "_PLAN_OWNED", "_check_owners", "_check_risk", "_held", "_active", "_profile_matches",
    )
    for operation in (cast("FunctionType", globals()[name]),)
)
'''
p.write_text(text, encoding="utf-8", newline="\n")
print(hashlib.sha256(before).hexdigest())
