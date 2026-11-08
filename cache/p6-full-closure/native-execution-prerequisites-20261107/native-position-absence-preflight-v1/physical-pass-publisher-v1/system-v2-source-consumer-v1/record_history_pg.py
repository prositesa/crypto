from pathlib import Path

path = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime/docs/HANDOFF.md')
text = path.read_text(encoding='utf-8')
replacements = {
    'fresh current-HEAD preparation NEXT after TESTONLY additions.':
        'freshcurrentHEAD c482 defaultPG TERMINAL GREEN159STATIC/CLEAN source/tree/index/originmain/tools/plans allheld, printedall159affected paths/nooverrides; receipt history-receiver-c482/PG_RECEIPT.json/loge313b4564b06. No native/fullgate acceptance.',
    'freshcurrentHEAD PG NEXT. UID native':
        'currentc482 defaultPG159STATIC GREEN/CLEAN/loge313b4564b06 (all159printed). UID native',
    'NEXT freshcurrentHEAD PG, UID actualorigin producer qualification then Root-coordinated first healthy receiver native run;':
        'Currentc482 defaultPG TERMINAL GREEN159STATIC/CLEAN/source+tools+plans held, receipt history-receiver-c482/PG_RECEIPT.json/loge313b4564b06. NEXT UID actualorigin producer qualification then Root-coordinated first healthy receiver native run;',
    'Sync60617 LOCK_HELD/nooverride; tracked checkpoint push and normal sync retry NEXT;':
        'Sync60617 LOCK_HELD/nooverride; c482 trackedcheckpoint pushed/GH156 DRAFT OPEN exacthead verified; result-onlyHF next qualifiedseparately, normal sync retry NEXT;',
}
for old, new in replacements.items():
    assert text.count(old) == 1, (old, text.count(old))
    text = text.replace(old, new, 1)
path.write_text(text, encoding='utf-8', newline='\n')
print('Recorded actual c482 static terminal in current Now/row/summary; native remains UNRUN.')
