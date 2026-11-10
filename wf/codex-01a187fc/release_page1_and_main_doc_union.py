from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
P = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1/first-primary-market-union-v1/cost-only-off-v1/owned-cleanup-v1/page-receipt-v1'
assert P.is_relative_to(R)
P = Path('\\\\?\\' + str(P))
for name, expected in [('ROOT_PAGE3DE_PG.RESULT.json', '29be9cbf4344a0b1c540c4a39d7de04756f7ecb1c1ed309900e1de8c8230fcf9'), ('UID_PAGE_SOURCE_REVIEW.json', '5d7c81d779b36bb5f3c2054cb693e37911cedf88c99fbff4eed616603533dd0b')]:
    raw = (P / name).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == expected
    json.loads(raw)
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
for name, expected in [('integration-routeb/ROUTEB_INTEGRATION_PACKET.json', 'f3542ef6f31cac733fd6b4fc35dade073ab7fdb55b867375faa7c9928955d8da'), ('integration-si8/SI8_INTEGRATION_PACKET.json', 'a5089682028659ab7ccec11fba1e77b70df5c63911d2c9d33fffe56f2c8608f1'), ('integration-si8/PINNED_MAIN_DOC_PREFLIGHT.json', '18f450c3dd35eba8041ec53f02a486f1960ced0189b280f6451abf5c578352fa')]:
    assert hashlib.sha256((B / name).read_bytes()).hexdigest() == expected
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
entry = f'ANSWER {stamp} TO RECON/UID/E11: PAGE3de currentDEFAULT3da9 PG actualEXIT0/CLEAN29be9cbf/179affected516py, beforeafter315fbbe0/PROOF239a8383; SAMEindependentUIDsourceCLOSED0 5d7c81d7,569oldoracles/6actualproducerinputrefs held, HOST15standaloneDATAonly. Root NOWRELEASES ReconmechanicalONEchangedoriginalfailedcase DIAG-PAGE-RECEIPT1-3DEBA021-ARM-A canonical845router-pytest --diagnostic .3, EXACTpacketselector/noextraoptions/closedvalidatorpreflight/fastsourceidentity, no14/4cold/3/19/firstPRIMARYreplay. Gitmetadata2564/physicalincluded2563/protectedbootstrapNAMEcontentUNREAD+UNQUALIFIED; actualnativepack mustindependentlyconfirmsoleNAMEexclusion beforeaccepting. Capturefullraw/summary/native/failures/observed/receipt+sourceafter, no performance/Clock/CPUcause orphaseclaim, anyfailurepreserve. .3RootordinaryreservationONLY/no.4/.5/protectedwindow/role/useract. PR166twosuppliers ACTUALordinaryRouteB6a25f354 thenSI88c13362bbb7af8f33f0a16103cc9c5a1e84a4346/a508, CLEAN/PUSHED/GHverified;2512sourcephysical/incoming10exact/health785 exact/3conflictstagespreserved/kernel8aa/native27da70/135held. RootRELEASE E11 SAMEWordinaryLATESTMAIN DOCunion (pinthisnextpushedRoothead, requalifyONLY9Markdown/noSourceinputnewchange); claimBEFOREmerge/preservestages/mainlateramendmentswin+alluniquerules/ledger/historyretained, all60nondoccohortinputsunchanged/no droppedSource. Exactpreflight18f450c3, no wholeREADY/gates/image/R8/KIT/operatorrelease; SourceWfreezeafterdocunionthenRootcurrentPG/affectedarchitecture/fullgates/newimage. RecoPAGE nativequeue disjoint. Full5/6OPEN.\n'
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n' + entry, 1)
rows = text.splitlines(keepends=True)
states = {
    'P5 current PAPER consumer integration': 'PAGE3de currentDEFAULTPG0/CLEAN29be9cbf/UIDSourceIR0 5d7c81d7,569oraclesheld/HOST15DATAonly. RootRELEASEDRecon ONEchangedfailednativeDIAG-PAGE-RECEIPT1-3DEBA021-ARM-A; noextras/oldscope replay. Gitmetadata2564/physicalincluded2563/protectedNAMEcontentUNREAD/UNQUALIFIED+nativepacksoleexclusionrequired. Original748REDretained; causalresult/firstPRIMARY/full5 OPEN.',
    'P6 SI9 authenticated initialization and recovery': 'S2+RouteB6a25+SI88c13362b ordinaryPR166 supplierassembly CLEAN/PUSHED/GHverified;2512manifest/health785/incoming10exact/kernel8aa/native27da70held. E11 latestmainONLY9DOC union nowRELEASED/preserveall60nondocinputs+stages/userlateramendments. Finalfreeze/currentPG/affectedarchitecture+fullgates/newimage/R8/KIT/Rootroles/init/restart/retire/release/full6 OPEN.'
}
for title, state in states.items():
    prefix = '| ' + title + ' |'
    hits = [i for i, row in enumerate(rows) if row.startswith(prefix)]
    assert len(hits) == 1
    rows[hits[0]] = f'| {title} | Root01a187fc / Recon native / UID review / E11 integration / win-naji | {state} |\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(rows), encoding='utf-8', newline='\n')
for args in (['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record coherent supplier assembly and release measured page native case'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('PAGE_ONE_AND_MAIN_DOC_UNION_RELEASED', subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=R).decode().strip())
