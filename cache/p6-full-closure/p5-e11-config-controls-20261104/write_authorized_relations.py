from pathlib import Path
out=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-e11-config-controls-20261104');files=out/'files'
def save(name,t):
    p=files/name;p.parent.mkdir(parents=True,exist_ok=True);assert not p.exists();p.write_bytes(t.encode('utf-8'))
text=(out/'readonly-inputs/src/trader/config/registry.py').read_text(encoding='utf-8')
anchor='NAMESPACE_RULES: Final[tuple[NamespaceRule, ...]] = (\n'
row='''    NamespaceRule(
        "exec.manual.symbol_lock", KeyClass.H, AiReach.NEVER, "EXECUTION",
        human_rows_only=True,
    ),
'''
assert text.count(anchor)==1;text=text.replace(anchor,anchor+row);save('src/trader/config/registry.py',text)
text=(out/'readonly-inputs/docs/GLOSSARY.md').read_text(encoding='utf-8')
line=next(x for x in text.splitlines(keepends=True) if x.startswith('| `exec.*`, `stream.*`'))
row='| `exec.manual.symbol_lock` | EXECUTION | H | NEVER | P5 E11: bool, default true; only HUMAN rows, never AI or SYSTEM. Registration does not implement manual-intake runtime enforcement. |\n'
assert text.count(line)==1;text=text.replace(line,line+row);save('docs/GLOSSARY.md',text)
text=(out/'readonly-inputs/src/trader/config/consistency.py').read_text(encoding='utf-8')
anchor='    issues += _settlement(values)\n';assert text.count(anchor)==1;text=text.replace(anchor,anchor+'    issues += _execution_windows(values)\n')
text+='''

def _execution_windows(values: Mapping[str, object]) -> list[ConfigIssue]:
    """P5 section 13: stream settlement cannot outlive the protection verification budget."""
    settle = values.get(keys.EXEC_SETTLE_WINDOW_MS.name)
    protect = values.get(keys.PROTECT_VERIFY_DEADLINE_MS.name)
    if type(settle) is int and type(protect) is int and settle > protect:
        return [ConfigIssue(
            IssueKind.CONTRADICTION,
            keys.EXEC_SETTLE_WINDOW_MS.name,
            "exec.settle_window_ms must not exceed protect.verify_deadline_ms",
        )]
    return []
''';save('src/trader/config/consistency.py',text)
text=(out/'originals/tests/unit/config/test_properties.py').read_text(encoding='utf-8')
anchor='    "exec.entry.resting_allowed",  # P5 E2: EXECUTION EX-34, RD-Q-33 (a switch)\n';assert text.count(anchor)==1;text=text.replace(anchor,anchor+'    "exec.manual.symbol_lock",  # P5 E11: HUMAN boolean switch\n')
anchor='    "exec.report_wait_ms",  # P5 E11: existing EX-03 caller report wait (milliseconds)\n';assert text.count(anchor)==1
ints=['exec.intent.max_revisions','exec.settle_window_ms','exec.indeterminate.recheck_ms','exec.indeterminate.max_wait_s','exec.retry.entry_attempts','exec.retry.reduce_only_attempts','exec.fault.unknown_trip_count','exec.fault.unknown_trip_window_s']
text=text.replace(anchor,anchor+''.join(f'    "{name}",\n' for name in ints))
anchor='        **dict.fromkeys(_LIST_KEYS, tuple),\n';assert text.count(anchor)==1;text=text.replace(anchor,anchor+'        "exec.retry.backoff_ms": tuple,  # E11 integer array, not a _LIST_KEYS string array\n');save('tests/unit/config/test_properties.py',text)
print('Authorized exact registry/GL/consistency/property DATA candidates written')
