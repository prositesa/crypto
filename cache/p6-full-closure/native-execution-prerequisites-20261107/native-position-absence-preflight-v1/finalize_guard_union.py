import json
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime');C=Path(__file__).parent/'guard-group-current-union'
q={'status':'HOST_IMPORT_UNQUALIFIED_PLATFORM','interpreter_platform':'Windows development host','failed_module':'trader.sys.service.control_fallback -> trader.execution.ejournal -> fcntl','exception_class':'ModuleNotFoundError','missing':'fcntl','scope':'No tests/runtime constructors/native launched; no fake fcntl/emulation/source waiver','required':'Actual Linux source/import/affected architecture qualification before expensive gate','preparation_corrections':['Anchor helper first assumed all modules live in src; tests.contract target correctly resolved from repository tests without importing tests','Initial221 RUN-only inventory omitted one EQUIVALENT row; exact documented RUN+EQUIVALENT inventory222 now each once']}
(C/'HOST_IMPORT_PLATFORM_LIMIT.json').write_text(json.dumps(q,indent=2)+'\n',encoding='utf-8')
h=W/'docs/HANDOFF.md';s=h.read_text(encoding='utf-8')
needle='The released3554 GuardGroup/control dependency is ordinarily integrated with all HANDOFF stages preserved.'
assert needle in s
s=s.replace(needle,needle+' All 17 incoming Python files pass Ruff, format and strict mypy. All 222 documented RUN/EQUIVALENT anchors occur exactly once; this inventory is not H1-H5 execution. The attempted Windows source import stops at genuine Linux-only fcntl; preserve HOST_IMPORT_PLATFORM_LIMIT.json without a fake module or source waiver. Actual Linux affected imports/architecture remain required before the expensive gate.')
s=s.replace('Released3554 GuardGroup/control dependency ordinary union.','Released3554 GuardGroup/control ordinary union; static17 pass, anchors222 inventory only. Windows import is platform-unqualified at fcntl; Linux qualification remains.')
h.write_text(s,encoding='utf-8')
print('GuardGroup/control union recorded as NOT READY, static17 PASS, actual Linux checks pending')
