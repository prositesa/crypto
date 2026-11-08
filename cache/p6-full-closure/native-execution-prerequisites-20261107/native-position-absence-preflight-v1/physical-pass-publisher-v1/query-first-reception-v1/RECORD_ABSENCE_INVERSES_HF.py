from pathlib import Path
ROOT = Path('C:/Users/NSDAA/CRYPTO')
p = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime/docs/HANDOFF.md'
lines = p.read_text(encoding='utf-8').splitlines()
changes = {
    'SOURCE156 CURRENT /': [('_publish_full_owned/finalmarker completeinverse stillpending.', 'WHOLEoriginal3moduleASTinverses nowEXACT P/SOURCE_ABSENCE_WHOLE_INVERSES.json SHA1fa67d065dcc9049cf9bb3b174774fa04a0f67984d1bb029cdf2472ed074fec0 includingcompletepublish/write andoldempty5fieldmarker/guards; originalimportdeltas explicit/no behaviororacceptance inferred fromASTalone.'), ('afterthischeckpoint RootmaysequenceUIDordinaryintegration', 'ProtectionwriterRELEASED sequentiallytoUID afteractual5af2378cb checkpoint/ordinaryintegration; IeditnoProtectionwhileUIDactive')],
    'E13/E17 remains SOURCE_WIP on PR156.': [('fullpublish+markerinverse pending', 'whole3moduleASTinverse1fa67d nowEXACTinclfullpublish/marker; newwholeSource receiver stillUNAUTHORED')],
    '| E13/E17 native reconciliation runtime |': [('fullpublish+markerinversepending', 'WHOLE3moduleASTinverse1fa67dEXACTinclpublish/marker; wholeSource teststillUNAUTHORED')],
}
for prefix, replacements in changes.items():
    found = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(found) == 1, prefix
    at = found[0]
    for old, new in replacements:
        assert old in lines[at], (prefix, old)
        lines[at] = lines[at].replace(old, new, 1)
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
