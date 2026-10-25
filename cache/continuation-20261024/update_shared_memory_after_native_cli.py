from pathlib import Path
import hashlib,json,subprocess
root=Path('C:/Users/NSDAA/CRYPTO')
memory=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
out=root/'.cache/continuation-20261024/linux-runtime-reconciliation/shared-memory-after-native-cli'
assert not out.exists()
out.mkdir()
raw=memory.read_bytes()
assert hashlib.sha256(raw).hexdigest()=='aff67f1459fd3413b9a3c187d0494673d557037b7addb5a9f2fc01bbe0bc1593'
(out/'project_pr-workflow.before.md').write_bytes(raw)
text=raw.decode('utf-8')
start=text.index('## 2026-10-25 current handoff')
end=text.index('name: pr-workflow',start)
prefix='''## 2026-10-25 current handoff, Linux CLI source and actual bounded checks

Read sync and the ONE current HANDOFF summary/Now/work board. Every meaningful repair,
result/review/merge updates all three in the same commit; old checkpoints are historical.
Canonical CRYPTO owns cache/coordination and this SAME memory; no alternate provider memory.
Product runtime is Linux-only across CCR2116 vps/brain/sbox/workshop; Windows is development,
build/Linux-test/sync/browser only. Partial deployment never creates Windows production.

PR17 actually merged main1fecfae8/headfad0dfb6; source/ref docs corrected and received on all
six branches with runtime entries/UserEvent2 preserved. Phase4 CLOSED/published/merged PR9
bcdf167c2; no R9/H4/R14/H3/KR12/fullgate replay. PublicCHECK REJECTED, no LIVE.

Continue same task worktree C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO,
branch codex/linux-runtime-reconciliation, current source af5bcd0896be8c0aebe480d8317aef4f9e71900c;
canonical branch claude/project-status-remaining-dd262f at252656b5e. Other P5/P6 branches kept.
A3/readme800-808 permits CORE Linux vault/currentKeyManager untilSI9 plus separate SI3 vault,
shared format/KAT DATA only, no cross-import/shim/TMP/LOCKED exception or copied credentials.

Actual CLI Windows composition is SOURCE-REPLACED by reviewed15+V2 native factory/FIFO/
sharedMasker/originalmastercleanup/7verbs, publicmarket/risk strictly Vault-cold. Source8fc
official Linux run:133PASS/12FAIL/all1300pins unchanged/rawdcfafc5c. All63new CLI, repaired4
opaque and2owner regression cases PASS;9legacy fixture failures use invalid FileKeys(None,
None,()),3console cases require preserved wording. MV authors minimalV4exact4; don't relax
FileKeys validation or replay133. One formerlyfalse-cause console test is concretely affected.

CORE source2e89:1190PASS/4obsolete placementFAIL/all1296pins/raw59158804; repaired4 now pass
in8fc run. Retain qualified old1190; no freshwhole1194 claim or old SI3/1429 donation.
WriterV4f9f0827a/IObef5,32originalkernels retained, native named-missing/wiped2 nowPASS.
Guard2 actual11LinuxPASS/source0ea/all1281pins/raw067709bf; no unchanged guard replay.

ActualWT mypy32 source8fc REDonly4implicit-export references in ONE test/raw7a5caaa7; reviewed
V3test9b3/peer08444149 is applied ataf5b. Metadata8/a9ad87cf/peerfb014da0 also SOURCE-APPLIED:
original22contracts/Winfixtures+rawscope unchanged, exact1CREDgrant, supported separate13scope/
2dotprefix directAST contract. No dynamic/transitive/universal internalrootlink rejection claim.
Fresh actualWT39mypy and firstnative metadata selection RUNNING, not yet acceptance.
Initial CLI native attempt INFRA0tests/Docker pipe absent/raw14303089 retained; ordinary
Docker Desktop hidden startup restored engine, then actual133/12 ran. No operational stop.

Integration8/3e8b714e cache-only; peer6ab2d02a found2static-control gaps(localIO/env aliases,
missing owner/phase on migrated docs). Handoff authors onefileV2overlay plus FileVaultDOCONLY
owner marker; other7 integrationfiles/oldcontractassertions unchanged. Fullpath candidate:
.cache/continuation-20261024/windows-runtime-audit/linux-vault-recovery/l6-integration-candidate.
L7 inventory45ec4768 is readonly proposal: Windows backend orphan stillpresent, old Windows
tests/markers/ledger remain. No deletion before legitimate replacements/required strictgates.
Current L6/L7/fullruntime/deployment OPEN; init--replace archive/custody/export debt explicit.

Claims released by completed watch1532/1591 on89fb/0975aa7b and manual7852 EXIT0 on ee52c684
(up0/down0/conflicts0). Preserve7697refused historical cache deletions; no breaklock/watchstop/
bulkrestore. New evidence belongs in canonical cache, source to GitHub normally.

PR10 wholegate RED6StageA/raw02377b77, diagnostic6PASS is nonreproduction only. PR14 RED2unique
R12/raw4b1b5beb, observereb93 unapplied. PR13 server65LinuxPASS/1360pins+prior149/8/70/145/97/
2327 retained; IMAGE/SF1/charter/attestation/authorityledger/toolobserver/context/fullP6 OPEN.
PR15 models qualified148union(143retained+5fixed),IDs94,write426+2OP4x10k retained; UserEvent2
c46eb815/a574dfb6 frozen/static/peer,133expected/native0; STREAM78c4b21f/VenueEvents97534bb0
unapplied; fullP5 OPEN. Accounts/subscriptions deferred; no login/paidcalls/fakecaptures/LIVE.
Router files ONLY sync_state.py deploy. ReadyPRs merge after actual required GREEN/sourcepeer,
expectedhead verified and ordinarymerge; emptyCI/mergeable true never acceptance.

NEXT: obtain terminal39static/metadata native results, fix actual failures, peer/apply exact
CLIV4 and integrationV2/FileVaultdoc overlay, run only12failed+1concretelyaffected and new
integration cases, then legitimate L6/L7 ledger/wholegate/ARM closure. Keep HANDOFF current.

'''
new=text[:start]+prefix+text[end:]
assert memory.read_bytes()==raw
memory.write_text(new,encoding='utf-8',newline='\n')
result={'path':str(memory),'before_sha256':hashlib.sha256(raw).hexdigest(),'after_sha256':hashlib.sha256(memory.read_bytes()).hexdigest(),'same_existing_file':True,'new_provider_memory':False,'current_source':'af5bcd0896be8c0aebe480d8317aef4f9e71900c'}
(out/'receipt.json').write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(result),flush=True)