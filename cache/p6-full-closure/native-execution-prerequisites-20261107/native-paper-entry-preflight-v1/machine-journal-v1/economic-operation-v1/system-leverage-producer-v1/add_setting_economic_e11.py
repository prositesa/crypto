from pathlib import Path
W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-system-settings")
p=W/"src/trader/sys/service/paper_financial_source.py"
t=p.read_text(encoding="utf-8")
t=t.replace("from trader_domain.venue_models import OrderRequest, VenueOrder, VenueResult\n","from trader_domain.venue_models import OrderRequest, SettingRequest, VenueConfig, VenueOrder, VenueResult\n",1)
t=t.replace("    phase: _EconomicPhase\n","    phase: _EconomicPhase\n    setting: object | None = None\n",1)
t=t.replace("request: OrderRequest, deadline_ns: int","request: OrderRequest | SettingRequest, deadline_ns: int",1)
start=t.index("    async def submit_economic(")
end=t.index("    async def _run_economic(",start)
s=t[start:end].replace("submit_economic(", "submit_setting(",1)
assert "async def submit_setting(" not in t
s=s.replace("request: OrderRequest","request: SettingRequest").replace("VenueResult[VenueOrder]","VenueResult[VenueConfig]")
s=s.replace("type(request) is not OrderRequest","type(request) is not SettingRequest")
s=s.replace("token.key.purpose is not DispatchPurpose.PRIMARY","token.key.purpose is not DispatchPurpose.SETTING_LEVERAGE")
s=s.replace("PAPER_ECONOMIC_ACTUAL_PRIMARY_CALL_REQUIRED","PAPER_SETTING_ACTUAL_SYSTEM_CALL_REQUIRED")
s=s.replace("if actor_lease.recovery:","if actor_lease.recovery or not actor_lease.system:")
s=s.replace("        repository = owner.repository\n","        stage = methods[\"_system_stage\"](economic.records, owner, caller)\n        repository = owner.repository\n",1)
s=s.replace("WriteOperation.ORDER_NEW","WriteOperation.LEVERAGE")
s=s.replace("            known = _economic_known(before, record)\n","            known = stage.inputs.held\n",1)
s=s.replace("            phase = _EconomicPhase(resources=resources)\n","            funding = _FUNDING[\"capture\"](origin.funding, max_age_ns=origin.max_age_ns)\n            phase = _EconomicPhase(resources=resources, funding=funding)\n",1)
s=s.replace("                _fingerprint(known),","                _setting_parent_fingerprint(stage),",1)
s=s.replace("                phase,\n","                phase,\n                setting=stage,\n",1)
t=t[:end]+s+t[end:]
old="""            outcome.value = await operation.binding.venue.submit_order(
                cast("DispatchToken", operation.token),
                cast("OrderRequest", operation.request),
                deadline_ns=operation.deadline_ns,
            )"""
assert t.count(old)==1
t=t.replace(old,"            if operation.setting is None:\n"+"".join("    "+x+"\n" for x in old.splitlines())+"""            else:
                outcome.value = await operation.binding.venue.set_leverage(
                    cast("DispatchToken", operation.token),
                    cast("SettingRequest", operation.request),
                    deadline_ns=operation.deadline_ns,
                )""",1)
old="""        known = cast("DecisionReceipt", operation.receipt)
        approval = known.answer.approval
"""
# Explicit parentheses avoid mutation of the original PRIMARY branch.
i=t.index(old,t.index("    def capture_economic_clock("))
replacement="""        if operation.setting is not None:
            held = _setting_parent(operation)
            approval = None if held.answer is None else held.answer.approval
        else:
"""+ "".join("    "+x+"\n" for x in old.rstrip("\n").splitlines())
t=t[:i]+replacement+t[i+len(old):]
i=t.index("    def capture_economic_clock(")
t=t[:i]+"""    def setting_operation_clock(self, venue: PaperVenue) -> PaperOperationClock | None:
        operation = _economic_operation_current(self, venue)
        if operation.setting is None:
            return None
        cut = operation.phase.funding
        origin = _CHECK_SOURCE(self)
        if cut is None or operation.phase.clock is not None:
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_ORIGINAL_FUNDING_CUT_REQUIRED")
        _FUNDING["validate"](origin.funding, cut, max_age_ns=origin.max_age_ns)
        return PaperOperationClock(cut.utc_ns, cut.mono_ns)

"""+t[i:]
i=t.index('        known = cast("DecisionReceipt", operation.receipt)',t.index("    def context("))
t=t[:i]+"""        if operation.setting is not None:
            held = _setting_parent(operation)
            approval = None if held.answer is None else held.answer.approval
            if approval is None or approval.provenance is None or type(key) is not DispatchKey or key != record.key:
                raise NativePaperFinancialUnavailableError("PAPER_SETTING_ORIGINAL_PROVENANCE_REQUIRED")
            return PaperIntentContext(dispatch_key=key, origin=record.origin.value, limit_set_hash=approval.limit_set_hash, verdict_id=approval.verdict_hash, reservation_id=approval.reservation_id, strategy_version_id=held.intent.strategy_version_id, decision_id=held.intent.decision_id)
"""+t[i:]
t=t.replace('            or transition.operation != "SUBMIT_ORDER"\n','            or transition.operation != ("SUBMIT_ORDER" if operation.setting is None else "LEVERAGE")\n',1)
i=t.index('        known = cast("DecisionReceipt", operation.receipt)',t.index("    async def _prepare_economic_commit("))
end=t.index("        previous = history.financial.inputs",i)
old=t[i:end]
t=t[:i]+"""        if operation.setting is None:
"""+ "".join("    "+x+"\n" for x in old.rstrip("\n").splitlines())+"""        else:
            held = _setting_parent(operation)
            approval = None if held.answer is None else held.answer.approval
            if approval is None or approval.provenance is None:
                raise NativePaperFinancialUnavailableError("PAPER_SETTING_ORIGINAL_FINANCIAL_PARENT_REQUIRED")
            stage = operation.setting
            financial = PaperIntentFinancial(dispatch_key=cast("DispatchRecord", operation.record).key, is_fast=stage.inputs.inputs.is_fast, declared_stop=approval.provenance.declared_stop)
"""+t[end:]
anchor='        cut = _FUNDING["capture"](origin.funding, max_age_ns=origin.max_age_ns)\n'
i=t.index(anchor,t.index("    async def _prepare_economic_commit("))
t=t[:i]+"""        cut = (
            _FUNDING["capture"](origin.funding, max_age_ns=origin.max_age_ns)
            if operation.setting is None
            else operation.phase.funding
        )
        if cut is None or (operation.setting is not None and cut.utc_ns != proposed.utc_ns):
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_ORIGINAL_OPERATION_CUT_CHANGED")
        _FUNDING["validate"](origin.funding, cut, max_age_ns=origin.max_age_ns)
"""+t[i+len(anchor):]
t=t.replace('            source="NATIVE_ORIGINAL_PRIMARY_SENT_OPERATION",','            source="NATIVE_ORIGINAL_PRIMARY_SENT_OPERATION" if operation.setting is None else "NATIVE_ORIGINAL_SYSTEM_SETTING_SENT_OPERATION",',1)
t=t.replace('_fingerprint(cast("DecisionReceipt", operation.receipt)) != operation.receipt_fingerprint','_operation_parent_fingerprint(operation) != operation.receipt_fingerprint')
anchor="\n\ndef _economic_known("
assert t.count(anchor)==1
t=t.replace(anchor,"""

def _setting_parent(operation: _EconomicOperation) -> Any:
    source = operation.source()
    if source is None or operation.setting is None:
        raise NativePaperFinancialUnavailableError("PAPER_SETTING_ACTUAL_PARENT_REQUIRED")
    owner, _engine, methods = _economic_actor(operation.binding, source=source)
    stage = methods["_system_stage"](operation.actor, owner, operation.caller)
    if stage is not operation.setting or operation.receipt is not stage.inputs.held:
        raise NativePaperFinancialUnavailableError("PAPER_SETTING_ORIGINAL_PARENT_CHANGED")
    return stage.inputs.held


def _setting_parent_fingerprint(stage: Any) -> str:
    held = stage.inputs.held
    if held.answer is None:
        raise NativePaperFinancialUnavailableError("PAPER_SETTING_PARENT_ANSWER_REQUIRED")
    return sha256(canonical_bytes({"intent":loads_strict(held.intent.model_dump_json()), "answer":loads_strict(held.answer.model_dump_json()), "policy_hash":stage.inputs.inputs.policy_hash, "is_fast":stage.inputs.inputs.is_fast})).hexdigest()


def _operation_parent_fingerprint(operation: _EconomicOperation) -> str:
    if operation.setting is None:
        return _fingerprint(cast("DecisionReceipt", operation.receipt))
    _setting_parent(operation)
    return _setting_parent_fingerprint(operation.setting)
"""+anchor,1)
p.write_text(t,encoding="utf-8",newline="\n")
p=W/"src/trader/adapters/paper/venue.py"
t=p.read_text(encoding="utf-8")
old="""        try:
            clock = self._clock()
        except ValueError as error:
"""
assert t.count(old)==1
t=t.replace(old,"""        try:
            source, methods = _economic_access(self.store)
            captured = None if source is None else methods["setting_operation_clock"](source, self)
            clock = self._clock() if captured is None else captured
        except ValueError as error:
""",1)
anchor="""    async def set_leverage(
        self, token: DispatchToken, request: SettingRequest, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
"""
assert t.count(anchor)==1
t=t.replace(anchor,anchor+"""        source, methods = _economic_access(self.store)
        if source is not None and not methods["economic_in_task"](source, self, token, request, deadline_ns):
            return cast("VenueResult[VenueConfig]", await methods["submit_setting"](source, self, token, request, deadline_ns=deadline_ns))
""",1)
p.write_text(t,encoding="utf-8",newline="\n")
print("Distinct setting operation authored, reuses original Venue/Core/FULL/physical worker; outcome/coordinator still WIP")

