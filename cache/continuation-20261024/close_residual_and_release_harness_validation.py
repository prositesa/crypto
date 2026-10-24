from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
cache = root / '.cache/continuation-20261024'
out = cache / 'gate-closure-180'
archive = cache / 'linux-archives/P4-RESIDUAL-CLOSURE'
result = json.loads((archive / 'P4-RESIDUAL-CLOSURE-FOCUSED/result.json').read_text(encoding='utf-8'))
assert result['exit'] == 0 and result['source_unchanged'] and result['exact_counts']
assert result['native_report']['outcomes'] == {'passed': 234}
peer_raw = (out / 'native-independent-review.json').read_bytes()
peer = json.loads(peer_raw)
assert hashlib.sha256(peer_raw).hexdigest() == '9566072d7dbe54b6ad5799d9c5ac1928e8bd7db60f9a05b73e3a8bc9b1a059bb'
assert peer.get('status') == 'CLOSED_INDEPENDENT_FOCUSED_NATIVE234_GREEN_NO_PHASE_ACCEPTANCE'
assert peer['source_and_raw_unchanged_during_audit'] and peer['source']['files'] == 1257

harness = cache / 'h4-execution/harness'
static_raw = (harness / 'static-verification.json').read_bytes()
assert hashlib.sha256(static_raw).hexdigest() == 'fa6dcf2ed882ba9df3908cee9d4613b96c56bfdb51369556a9d0fc005f3c2a3f'
static = json.loads(static_raw)
for name, entry in static['pins'].items():
    assert hashlib.sha256((harness / name).read_bytes()).hexdigest() == entry['sha256']
review = {'status': 'CLOSED_FOR_BOUNDED_RUNTIME_VALIDATION_ONLY',
          'reviewer': 'root', 'static_receipt_sha256': hashlib.sha256(static_raw).hexdigest(),
          'source_head': result['head'],
          'scope': 'Read common/fresh_pytest/inner/host, README, schema and exact three-row smoke proposal.',
          'constraints': ['Immutable1257 source inputs; exact reviewed local image and frozen bundle.',
                          'Offline unchanged ContainerSpec/run_container6slots7200, each child<=300.',
                          'Real named fresh-process baseline; exact anchors; call assertion candidates only.',
                          'Actual survivor and actual import failure must remain zero-credit.',
                          'Full inventory/byte restore, native module origins and unchanged profile.',
                          'Zero H4 credit for validation; no campaign release until independent raw audit.'],
          'runtime_unverified': True, 'campaign_execution_released': False, 'issues': []}
(harness / 'root-source-review.json').write_text(json.dumps(review, indent=2) + '\n', encoding='utf-8')

block = '''
- 2026-10-24, Codex01a16a93 / win-naji: residual integration closure GREEN focused234.
  Source0431127aa1b6b7889d03898bb63f9b39ac77c50a, native Linux3.14.8 x86_64:234 PASS,
  zero failures/errors/skips/deselected; pytest29.94s. All1257 source pins unchanged.
  Exact146 argv targets expand to122 glossary +84 venue +23 ctl +5 record cases, with all
  old126 new failing nodes covered once. Independent raw/coverage/source audit CLOSED.
  Archive f8b3537aebe0bc35a5c46a6a552796ddf3750af65fd042527e1382c954793756;
  raw log63b9e62fd021bd9a6189809ea7b52dde1efe97df1138c7727abb520dbe174cb6.
  GLOSSARY49bd preserves both complete parents including later KR1 additions; record0395
  preserves legacyv1 and separately pins full v2 count1/headroom5; architecture0431127
  narrows typed identity/lineage and exact AST comparison, accounts for existing OKX grant.
  No production/grant/ledger/profile/limit change. Source180 whole RED stays RED, not waived.
  User's phase/repetition concern is valid: obsolete phase2/R2/5% figures are historical;
  current phase4 plus venue extensions, with real merge repair now closed. No new ETA/percent.
  Avoid replay of closed234/H3177/R14three10000 or old whole gates without new causal need.

  H4 cache harness source review completed (common/fresh/inner/host, schema/smoke/README),
  frozen static receiptfa6dcf2e. ROOT releases ONLY one three-row zero-credit native validation
  after this claim is synced: existing quote-age oracle baseline, real assertion edit,
  equivalent survivor and actual ImportError. Use corrected0431127 archive and refreshed pins,
  one offline container/install, fresh OS pytest children, exact restores/native origins,
  unchanged6slots/7200/300/profile. Runtime is unverified; all H4 campaigns remain HOLD until
  independent raw audit. Cache catalogue work continues in disjoint already-claimed paths.
  NEXT sync, freeze/review validation bundle and run that bounded validation, then rebind
  reviewed task packs and fresh-apply required H4 rows plus >=20 truly new controls.
  H4 gate, V twice/same-tree/ARM/thorough/scope, SI1 adoption, three production facts,
  actual user public-command acceptance and missing original Kraken capture remain OPEN.
'''
arabic = '- 2026-10-24، أُغلق إصلاح التكامل المحدد:234نجاحًا على Linux بلا فشل أو تخطٍّ، تغطي كل126إخفاقًا جديدًا سابقًا وضوابطها. حُفظت النتائج الحمراء الأصلية؛ المرحلة الحالية4وتوسعات المنصات، وليست المرحلة2. التالي تحقق أداةH4 ثم تنفيذ المتبقي؛ لا قبول كامل ولا موعد أو نسبة مختلقة.\n'
rows = {
    '| Integrated180 residual gate closure |': '| Integrated180 residual gate closure | win-naji; Codex01a16a93 ROOT / kr4_review / handoff_audit / mv14c_review; PR9 | Focused delivery CLOSED: native234PASS0fail/skip, all1257 source0431127 pins unchanged; all126 old new failures covered once, independent review closed. Whole180RED preserved; no phase acceptance. |',
    '| P4 H4 final mutation campaign |': '| P4 H4 final mutation campaign | win-naji; Codex01a16a93 ROOT / handoff_audit / kr4_review / mv14c_review; PR9 | ACTIVE cache catalogues; root reviewed frozen harness and releases only three-row zero-credit validation after sync on corrected0431127 archive. All campaigns HOLD until independent native validation audit; >=20 new and task reapplication/gate pending. |',
    '| Coherent phase4/venue integration review |': '| Coherent phase4/venue integration review | win-naji; Codex01a16a93 ROOT; PR9 | H3+R14 merged with file pins preserved; focused residual closure234PASS source0431127 and independent audit closed. Old180 whole terminalRED retained; ARM926 bounded. H4/final V pending, main user merge only. |',
}
message = out / 'closure-message.txt'
message.write_text('docs: close focused integration repairs and stage bounded H4 validation\n', encoding='utf-8')
checkpoints = []
for tree, branch in [(root, 'claude/project-status-remaining-dd262f'), (root / '.claude/worktrees/codex-phase4-integration', 'codex/phase4-integration')]:
    def git(*args):
        return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=tree, text=True).strip()
    assert git('branch', '--show-current') == branch and not git('status', '--porcelain=v1')
    path = tree / 'docs/HANDOFF.md'
    text = path.read_text(encoding='utf-8')
    assert 'residual integration closure GREEN focused234' not in text
    marker = next(line for line in text.splitlines() if line.startswith('## Now (')) + '\n'
    text = text.replace(marker, marker + block, 1)
    for prefix, replacement in rows.items():
        matches = [line for line in text.splitlines() if line.startswith(prefix)]
        assert len(matches) == 1, prefix
        text = text.replace(matches[0], replacement, 1)
    heading = '## ملخص للمستخدم (Arabic summary for the user)\n'
    text = text.replace(heading, heading + '\n' + arabic + '\nملخصات المتابعة الأقدم أدناه تاريخية؛ حالة العمليات الحالية في أول Now ولوحة العمل.\n', 1)
    path.write_text(text, encoding='utf-8', newline='\n')
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'add', '--', 'docs/HANDOFF.md'], cwd=tree, check=True)
    assert git('diff', '--cached', '--name-only') == 'docs/HANDOFF.md'
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--check', '--cached'], cwd=tree, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '-F', str(message)], cwd=tree, check=True)
    subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', branch], cwd=tree, check=True)
    checkpoints.append({'branch': branch, 'head': git('rev-parse', 'HEAD')})
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
text = memory.read_text(encoding='utf-8')
assert 'LATEST focused residual234 CLOSED' not in text
memory.write_text(text + '\n\n2026-10-24 LATEST focused residual234 CLOSED on0431127aa: native234P0F/skip, all1257 pins unchanged.\nAll126 new old failures covered once (122glossary/venue84/ctl23/golden5 total234),146selectors.\nGLOSSARY49bd restores fullparentunion; v2record0395 preserves v1; architecture0431127 exacttyped\nidentity/lineage/ASTnode and existingOKXgrant. Independent raw audit closed. Old180whole remainsRED,\nexec91571 CLOSED EXIT0; no wholejob running. ArchiveP4-RESIDUAL-CLOSURE; raw63b9e62f.\nNever rerun closed234/H3177/R14three10000/oldwholegates merely after takeover. H4 root source review\nclosed for ONLY3rowzero-credit harness validation, after sync. Freeze/review newbundle oncorrected\narchive, actualkill/survivor/importINFRA and restore proof; campaigns stillHOLD pending rawaudit.\nExisting R0-R8/rootlegacy/own24/remaininglegacy cachecatalogues preserved; refreshbindings and\nreview namedcausalassertions, no oldresult donated. H4 freshreapply+>=20new, H4gate/V/ARM/thorough/\nscope/SI1/production3facts/actualusercommands/KRrawcapture stillOPEN. Userphase2fear: currentphase4\nplusvenueextensions; obsoleteR2/5% historical, actualmergeerroracknowledgedandfixed, noETA/percent.\n', encoding='utf-8', newline='\n')
roadmap = root / '.cache/ROADMAP.md'
text = roadmap.read_text(encoding='utf-8')
old = '  منها122تابعة لقاموس بُتر في دمج سابق، وأربع حالات أخرى؛ الإصلاح المحدد محجوز قبل تشغيل H4.'
new = '  أُغلقت أسبابها الأربعة على0431127:234نجاحًا Linux بلا فشل أو تخطٍّ، وكل126إخفاقًا سابقًا مغطاة مرة.\n  استُعيد القاموس مع كل الإضافات وحُفظ السجل القديم؛ البوابة الحمراء الأصلية تبقى محفوظة.\n  أداةH4 تنتظر تحققًا محدودًا بثلاث حالات بلا رصيد قبول، ثم التنفيذ المتبقي بعد مراجعة نتائجه.'
assert text.count(old) == 1
roadmap.write_text(text.replace(old, new, 1), encoding='utf-8', newline='\n')
(out / 'closure-checkpoints.json').write_text(json.dumps({'checkpoints': checkpoints, 'native_peer_sha256': hashlib.sha256(peer_raw).hexdigest()}, indent=2) + '\n', encoding='utf-8')
print(json.dumps(checkpoints), flush=True)
