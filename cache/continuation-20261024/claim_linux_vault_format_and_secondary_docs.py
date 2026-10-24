from pathlib import Path
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';tree=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO');out=base/'linux-runtime-reconciliation/format-and-secondary-claims'
def git(t,*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=t,text=True,encoding='utf-8').strip()
format_paths=['src/trader/admin/vault/vaultkey.py','src/trader/admin/vault/fileformat.py',*['tests/unit/vault/'+n+'.py' for n in ('test_vault_key','test_key_intake','test_file_header','test_subkeys','test_authenticated_payload','test_entry_payload','test_index_codec','test_file_composition','test_linux_vault_vectors')],'tests/fixtures/vault/linux_vault_v1.json']
docs=['docs/SECURITY.md','docs/DEPLOYMENT_DESKTOP.md','docs/GLOSSARY.md']
assert len(format_paths)==12
assert git(tree,'rev-parse','HEAD')=='73832bcc5ec111599ed76896701f15b7d212944c'
assert git(root,'rev-parse','HEAD')=='cb48e441b86e2b55e5d88efc7550758828b39382'
assert not out.exists();out.mkdir()
for name in format_paths:assert not (tree/name).exists(),name
for name in docs:assert (tree/name).is_file(),name
updates=[]
for t in (tree,root):
    p=t/'docs/HANDOFF.md';raw=p.read_bytes();hand=raw.decode('utf-8');(out/(t.name+'.HANDOFF.before.md')).write_bytes(raw)
    a=hand.index('## Now (');b=hand.index('## Work board (',a)
    old=hand[a:b];(out/(t.name+'.previous-current-Now.md')).write_text(old,encoding='utf-8',newline='\n')
    now='''## Now (single current state; 2026-10-25; owners remain on the work board)

- **User priority: fix Windows information AND real dependency.** ALLproductruntime belongs
  on LinuxCCR2116 containers; Windowsdevelopment/build/LinuxDocker-tests/sync/browseronly.
  Actual sourceaudit a4761f4a confirms ctl/entry.py+vault/__main__.py hard WindowsVault/Win32
  dependency; migration is OPEN. No realcredentialread/copy or Windowspackage install.
- **Primary2docs corrected on codex/linux-runtime-reconciliation source73832bcc.** Master
  1b971976/ARCH404d6caf/proposal5b750ee3/ROOTreview applied aftersync53225EXIT0. Originalbytes
  Git/cache,33targetedplatform corrections, RULES oldquotes labelledsuperseded. Not yet a
  published/fullruntimefix. MV nowclaims ONLY SECURITY/DEPLOYMENT_DESKTOP/GLOSSARY aftersync.
- **L6 governing A3 preserved:** readme800-808/decisions179-199 authorize program CORELinux
  vault+KeyManager untilSI9 plus separateSBvault/sharedKAT/no crossimports/TMP/LOCKEDedits.
  KR4 recovered .cache/si-impl/SI3/candidate42files/13parts, recovery32c84b70. Retained1429x64
  perleg are unadopted candidate evidence with explicit provisioning/closure/ARM debts.
  Reader/privateatomic mechanics are not publicCRUD/flock5s/rotation/backup production owner.
  KR4claims exact12NEWcoreformat/key/KAT/test paths below, AFTER successfulclaimsync;
  reuse verifiedkernels/pairedformat, no newcryptoalgorithms or claimed1429COREpasses.
  handoff_audit publicFileVault owner/errors/IOstates ABI proposal is CACHEONLY pendingclaim.
  ROOTowns Git/sharedmetadata/pyproject/L6scope+CLI/processguard planning; sourceclaims next.
- **Phase4 CLOSED/published/mergedPR9 bcdf167c2.** Source97e nativepair/40x10k/H4/ARMqualified/
  finalreviews/literalphaseAPIpassed retained. Actual publicCHECK remainsREJECTED/report,
  noLIVEauthority. No oldquicklist/proof replay.
- **PR10 originalfullgate RED6StageA** b3dd/1291unchanged/raw02377b77/review2fc2. Diagnostic
  six selected cases PASS on5c918/1291unchanged/rawda5b9e7a =nonreproduction, nofailurecontext
  or productfix/fullGREEN. **PR14 originalfullgate RED2R12**1b1/1283unchanged/raw4b1b5beb,
  reviewc6eb4864; exactinnercauses unresolved. E0onefileobserverproposaleb93cache-only,
  unclaimed/native0. All originalfullgate processes terminal, no restart/poll/replay.
- **P5/P6 preserved while Windowscorrection proceeds.** PR13source708 server65PASS(53new12
  affected)/1360unchanged plus149/8/70/145/97/2327 qualifiedoldcomponents; fullIMAGE/SF1/
  charter/attest/authorityledger/toolobserver/contextadapter/Phase6 OPEN. PR15 models/ports
  qualified148union(143retained+5corrected)/1292unchanged; IDs94/write426+2OP4x10k retained.
  UserEvent2frozen9c0276d9/c46eb815+a574dfb6/peer58054ea2/staticGREEN,133expected/native0.
  Exact3typeSTREAMgrantsproposal78c4b21f+VenueEvents97534bb0 unapplied; E1mutations/finalgate
  and fullPhase5 OPEN. No stubs/fakecaptures/acceptance/deployment or successful-check replay.
- **Handoff discipline:** PR16 actuallyMERGED0d8f68d6; eachmeaningfulrepair/result/review/
  merge updates this onecurrentNow+row+summary SAMEcommit wsource/evidence/owner/blocker/NEXT.
  Existing sharedClaude memory only, latestmemory7fa1ca8e; originalCRYPTO owns cache/sync.
  Userdefers accounts/subscriptionsactivation untilend. Refused7697cachedeletions preserved.
- **NEXT:** sync these claims; MVcorrects3secondarydocs and KR4implements12recoveredformat/key
  paths. ROOTclaims owner/CLI exactpaths afterABI, reviewsdocs/source, publishescorrected
  documents and runs meaningfulfocusedLinux/ARM gates only on changedcode. No runtime migration
  completion claim until realFileVault/CLI and all applicable acceptance evidence pass.

'''
    hand=hand[:a]+now+hand[b:]
    at=hand.index('|---|---|---|\n',hand.index('## Work board ('))+len('|---|---|---|\n')
    rows='''| Linux L6 CORE format/key reuse (A3) | win-naji; Codex01a16a93 ROOT / kr4_review; codex/linux-runtime-reconciliation | CLAIMED exact12NEW paths listed currentNow/format-and-secondary-claims receipt: vaultkey.py/fileformat.py+9format/keytests+publicsyntheticKAT. Source AFTER successfulsync. Reuse existingSI3purekernels/oneCREDimport/sharedKAT, preserve5sbudget/noenv/fdsecurity. Candidate1429 is NOTCOREacceptance. |
| Linux runtime secondary documentation | win-naji; Codex01a16a93 ROOT / mv14c_review; codex/linux-runtime-reconciliation | CLAIMED ONLY docs/SECURITY.md, docs/DEPLOYMENT_DESKTOP.md, docs/GLOSSARY.md aftersuccessfulsync; inventory418dcea0/A3addendumcea07f91. CurrentLinuxroles/portableIPC/A3interimkeys, historicalevidencekept. ROOTalonepyprojectmetadata; nofinancial/authrulechanges or fullmigrationclaim. |
'''
    assert '| Linux L6 CORE format/key reuse (A3) |' not in hand
    hand=hand[:at]+rows+hand[at:]
    lines=hand.splitlines()
    for i,line in enumerate(lines):
        if line.startswith('| P5 E1/E3 pure UserEvent projections |'):
            parts=line.split('|');parts[3]=' FROZEN2source9c0276d9/c46eb815+a574dfb6, staticGREEN/independentpeer58054ea2.133staticexpected/native0. Exact3typeSTREAMscope andVenueEventsproposals unapplied; preservedwhileuserLinuxruntimecorrectionpriority, no reimplementation/fullE1claim. ';lines[i]='|'.join(parts)
    hand='\n'.join(lines)+'\n'
    marker='## Historical checkpoints (superseded; not current claims or instructions)\n'
    assert marker in hand;hand=hand.replace(marker,marker+'\n### Superseded current-state checkpoint before Linux source claims\n\n'+old+'\n',1)
    assert p.read_bytes()==raw;p.write_text(hand,encoding='utf-8',newline='\n')
    subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=t,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: claim recovered Linux vault format and secondary platform corrections'],cwd=t,check=True)
    head=git(t,'rev-parse','HEAD');branch=git(t,'branch','--show-current');subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=t,check=True);updates.append({'branch':branch,'head':head})
receipt={'updates':updates,'kr4_format_key_paths':format_paths,'mv_secondary_doc_paths':docs,'root_exclusive':'Git/shareddocs/pyproject/contracts/scope/CLI/processguard planning; source-specific claims before editing','source_release':'WAIT_SUCCESSFUL_SYNC','meaningful_native_replays':0}
(out/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n');print(json.dumps(receipt),flush=True)
