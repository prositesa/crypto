from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-system-settings')
p=W/'src/trader/execution/settings_writes.py';s=p.read_text(encoding='utf-8')
old='''        _ready, _not_sent = _setting_cast(
            "tuple[SettingsVerdict, SettingsVerdict]",
            _require_native_paper_settings_writer(
                _NATIVE_PAPER_SETTINGS_WRITER_COMPLETION, verdict=True
            ),
        )
'''
new='''        _members = _require_native_paper_settings_writer(
            _NATIVE_PAPER_SETTINGS_WRITER_COMPLETION, verdict=True
        )
        if type(_members) is not tuple or len(_members) != 2:
            raise SettingsError("PAPER_SETTINGS_ORIGINAL_VERDICT_REQUIRED")
        _ready, _not_sent = _members
'''
assert s.count(old)==2;s=s.replace(old,new)
target='''        if type(target) is not SettingTarget:
            raise SettingsError("SETTINGS_TARGET_REFUSED")
'''
assert s.count(new+target)==1;s=s.replace(new+target,target+new,1)
p.write_text(s,encoding='utf-8',newline='\n')
p=W/'src/trader/sys/service/paper_settings.py';s=p.read_text(encoding='utf-8');s=s.replace('    async def prepare(self, intent: TradeIntent, *, deadline_ns: int) -> SettingsOutcome:','    async def prepare(self, intent: TradeIntent, *, deadline_ns: int) -> SettingsOutcome:  # noqa: PLR0915 -- One original settings/physical outcome lifetime; defining verdict adds only a closed metadata read.')
p.write_text(s,encoding='utf-8',newline='\n')
