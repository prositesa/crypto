from __future__ import annotations

from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
path = ROOT / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
lines = text.splitlines()
prefix = 'SOURCE SYSTEM V2 CONSUMER CURRENT / recon_takeover / Root01a187fc / win-naji SAME156:'
matches = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(matches) == 1
lines[matches[0]] = (
    prefix + ' SOURCE_WIP product0ab5 unchanged; original Source101+Store78 whole inverses '
    'e2eb/d447 retained; current-source defaultPG159STATIC GREEN exact0ab5 a65e historical, '
    'fresh current-HEAD preparation NEXT after TESTONLY additions. ExistingStore2/native '
    'census and ef37 ownershipV2 SQL1 remain UNRUN. AUTHORED historical genuine '
    'NativeMarketPlans/Engine TX1+TX2 producer → controlled observer loss at original '
    'SignedVenueClient.write entry AFTER TX2 (requires actual SENT/UNKNOWN, never '
    'knownNOT_SENT relabel) → original owner close → SAME SQLite/Clock/realKernelBoot '
    'reopen → unchanged RuntimeInputs startup/restore/admission/fence/intake/Source '
    'QUERY+fill+firstCover → actual Engine SYSTEM issuer/privateQUERY/financial FULL. '
    'TESTONLY preopened optional None helper retains original receiver module inverse '
    '+original3param oracles; original2SYSTEM test bodies exact. New healthy receiver '
    'selector UNRUN, not closedB/tradeReduced/default/RootREADY/LIVE. Precise proof '
    'system-v2-source-consumer-v1/HISTORY_FIXTURE_SOURCE_PROOF.json 01f7954f8617; '
    'Ruff/format/mypy2/cheapasyncfixture AST GREEN, preparation/static corrections '
    'retained/no native productfailure inferred. UID current frozen e1e682 descriptor/'
    'ARCH SOURCE checkpoint static159; actual originalEngine native positive94 '
    'V2stages EMPTY cause UNKNOWN/diagnostic pending, restartO2 WIP, so upstream '
    'genuineV2/wholeSource/native/closedB/cancel/CAS/replay acceptance remains OPEN. '
    'No new native dispatch. Completed b0d22/5/20/28/8/6 preserved on qualified '
    'originalinputs/no replay. Sync60617 LOCK_HELD/nooverride; tracked checkpoint '
    'push and normal sync retry NEXT; no inboxACK/seed.'
)
row = '| P5 E13/E17 native reconciliation runtime |'
matches = [i for i, line in enumerate(lines) if line.startswith(row)]
assert len(matches) == 1
lines[matches[0]] = (
    row + ' recon_takeover / Root01a187fc / win-naji SAME156 | SOURCE_WIP product0ab5 '
    'held; test-only genuine NativeMarketPlans TX1/TX2/sameSQLite reopen→actualSource '
    'SYS QUERY/FULL positive AUTHORED/UNRUN. Historyproof01f7954f8617, originalreceiver '
    'moduleinverse/3param oracles+oldSYSTEM2 exact; Ruff/format/mypy2/asyncfixtureAST '
    'PASS. Prior0ab5 PG159STATIC GREEN retained, freshcurrentHEAD PG NEXT. UID native '
    'positive94 V2stages EMPTY cause UNKNOWN/restartO2 OPEN. Current4 native controls '
    'UNRUN (Store2+ownershipSQL1+Source1); no wholeSource/default/closedB/phase '
    'acceptance. Original b0d22+prior boundedresults preserved/no replay. |'
)
summary = '- **P5 E13/E17 native reconciliation runtime CURRENT:**'
matches = [i for i, line in enumerate(lines) if line.startswith(summary)]
assert len(matches) == 1
lines[matches[0]] = (
    summary + ' recon_takeover / Root01a187fc / win-naji SAME DRAFT156 SOURCE_WIP. '
    'Production0ab5 optional actualJournal/V2 census/issued Source contexts/real '
    'Cover+allselected+ownedClock/sortedheldunion/SAMEFULL custody unchanged, '
    'whole Source101/Store78 inverse and prior159STATIC proof held. Actual historical '
    'NativeMarketPlans/Engine TX1TX2/sameSQLite reopen/currentSource SYS receiver '
    'positive now AUTHORED with complete helper inverse (01f7954f8617) and '
    'Ruff/format/mypy2/cheapfixturePASS; existing primitive2+ownershipSQL1 also '
    'UNRUN. Upstream originalEngine V2 positive94 currently empty audited stages '
    '(cause UNKNOWN, UID diagnostic pending), not accepted from old V1/DATA. '
    'Native healthySource/closedB/nonzero tradeFSM/cancel/CAS/replay/default/full/'
    'ARM/phase5+6 remain OPEN. Historical b0d Router22PASS551.12s/CLEAN and prior '
    'bounded receipts remain qualified only to their actual inputs; earlier RED '
    'and static preparation failures preserved. NEXT freshcurrentHEAD PG, UID '
    'actualorigin producer qualification then Root-coordinated first healthy '
    'receiver native run; no oldGREEN replay or readiness flags.'
)
arabic = '- ربط Source مع SYSTEM مكتوب، واختبار الأمر الأصلي ثم إعادة فتح نفس القاعدة واستقباله جاهز للفحص؛ فحوص الملفين ناجحة فقط. التشغيل الفعلي لهذا المسار لم يثبت بعد، ومنتج V2 الأصلي لدى الزميل ما زال تحت تشخيص السبب. لا إغلاق للمرحلتين من فحص ثابت.'
header = lines.index('## ملخص للمستخدم (Arabic summary for the user)')
assert not any(line.startswith('- ربط Source مع SYSTEM مكتوب') for line in lines)
lines.insert(header + 2, arabic)
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
print('Updated SAME current Now, work-board row, task summary and Arabic summary.')
