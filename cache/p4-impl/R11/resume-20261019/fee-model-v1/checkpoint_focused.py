"""Record the verified bounded fee checkpoint in the existing HANDOFF/SAME memory."""
from pathlib import Path
import hashlib
import json

root=Path('C:/Users/NSDAA/CRYPTO')
here=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
freeze=json.loads((here/'focused-retained-repair-before.json').read_text())
assert all(sha(root/p)==s for p,s in freeze['pins'].items())
peer=here/'independent-focused-review-01a15df5-run0003.json'
assert sha(peer)=='1a850256cbfb9a965e8e4f4ddc3e35f2a4a8ab312c7284a2ac2bd3d1b55eeb3d'
assert sha(here/'focused-root-audit-run0003.json')=='6c10dc65247549e770481300accde4cd18e5f10fa7a573be353f4e62a3097e29'
block='''- SAME R11 native configured MODEL FEES / actual focused GREEN / full gate NEXT, 2026-10-21
  Codex01a15df5/win-naji/main SAME chunk-B/original checkout/shared Claude memory. Exact eleven-path claim bcebac9d committed+ordinarysynced BEFORE actual source adoption. All eleven paths now implemented: seven production, two new test modules (domain25/native28 cases), two existing fixture migrations. Actual changed code Ruff/checkformat/strictmypy PASS; final lifecycle repair actual3 PASS independently. Every new native positive uses original configured-factory account, selection/T and fixed owner, real evaluate/independent verify/V2/commit; old complete no-double-debit oracle includes exact cash2001/20. Generic genesis-only positive became honest missing-config negative; StageA reservation now uses original actual model and retimes only its synthetic financial fixture. No actual account/fee/time fact is restamped.
  Original fee Linux run0001 ACTUAL RED257PASS/3collection errors: root adoption hunk put three fee operation names on PaperGuardOwner rather than PaperConfigurationOwner. Root+peer source audit preserved wrong bytes/raws and corrected only the class-anchored literals; six other production files were exact. Run0002 ACTUAL RED146PASS/19FAIL then exposed genuine source failure before financial oracles: strict initial binding expected aliveTrue/stageCOMPLETE after the original factory finalizer changed them to False/ENDED. Offline original Linux diagnostic c872d9ea (no test/economic/commit execution, networknone) confirmed ONLY those2 of2492 original links differ, risk slots/current root held. Neither RED is relabeled.
  Final reviewed repair v4 configfae25a64/admin0a62fb90 and appended native test533face9 adopted byte-exact with all965 preimages checked (root adoption da2f21cb). Default initializer common prefix and original link loop remain exact; only held fee_current uses private retained-model checking, recognizing exactly one original producer-storage True->False and exact str COMPLETE->ENDED link each, all other metadata/class/storage/scalar/link identities unchanged. New private helper identity is pinned in existing core and actual paper_config module inventory. Failed-static v1/v2 and wrong-module v3 CACHE drafts preserved; root caught v3 before actual adoption; v4 AST export/module proof plus independent5cf4c414 clear. Recognized lifecycle state and installed original finalizer provenance are NOT a finalizer execution receipt against arbitrary private rewriting. Arbitrary same-tuple private history-row mutation in the final window remains outside this finite proof; no new history traversal/hash/copy under final lock.
  Actual authoritative focused R11-MODEL-FEES/run0003 GREEN173PASS/0fail/error/skip/deselect (139.25s/RSS142940/Python3.14.8), all three complete native/StageA/config modules including28 new native controls. Root focused-root-audit-run0003.json6c10dc65 and peer independent-focused-review-01a15df5-run0003.json1a850256 prove all965 exact vs BEFORE-launch ff8eb35f and complete raws before these docs edits. Retained original successful257 risk cases (including25 new domain model cases) plus173 are historical union430, not one430-case run. All68 original compatibility files remain exact at original after-adoption b20695e0 domain epoch; later changes only application/private lifecycle+native tests. No repeat serializer claim from a self-roundtrip. FeeRates/RiskInputs, pair-absent behavior/None-age closure and ALL20 frozen v1 AST definitions remain unchanged; new MODEL semantics live only in explicit policy pair and optional outer V2 object/full policy helper.
  Source semantics remain configured PAPER/SIM model at original local activation T until actual configuration sticky closure, no invented numeric fee TTL or exchange observation. Every novel positive on actual virtual leaves requires same-source model through original wholeRootCAS, including protection; generic DTO/model donation and closed-source omission fallback refuse. Exact duplicate-first, genuine minimal reduction/rejected audit independence and real competing-root Stale are tested. This is not full RiskGate/18P/69/effective-policy/nonflat native account/durable orders/protection/Linuxvault/e-mail delivery/economic acceptance.
  NEXT commit actual11+this HANDOFF, ordinarysync; separately verify clean HEAD==origin/main, then fresh965 BEFORE-launch freeze and ONE authoritative full gate R11-MODEL-FEES (expected next run0004; expected23957PASS/leg=accepted23904+25+28, original known5failed/3collect/115skip/6mypy only). Hold all tracked sources/docs through root+peer raw/source audit; do not waive ledger/fingerprints/limits/skips or repeat unchanged focused groups. Then update existing HANDOFF/SAME2 and sync/selectively verify publication. Continue SAME R11 with actual configured operands/native collector; feasibility cannot be a full-size dry-run wrapper because its contract requires exact minimum size. No router/account/mail/LIVE action.


'''
handoff=root/'docs/HANDOFF.md'
text=handoff.read_text(encoding='utf-8')
original_handoff=text
anchor='## Now (2026-10-19; Codex laptop sequential continuation; earlier context preserved below)\n\n'
assert text.count(anchor)==1
text=text.replace(anchor,anchor+block,1)
old='  اكتمل جزء المعاينة ببوابته الشاملة؛ ربط الرسوم وبقية R11 ما زال قيد العمل.'
new='  اكتمل جزء المعاينة ببوابته الشاملة؛ ربط الرسوم نجح في فحص Linux المركز173 حالة،\n  وبوابته الشاملة هي التالية. بقية R11 ما زالت قيد العمل.'
assert text.count(old)==1
text=text.replace(old,new,1)
lines=text.splitlines(keepends=True)
matches=[i for i,line in enumerate(lines) if line.startswith('| P4 chunk B (R8-R14, H1-H4,')]
assert len(matches)==1
i=matches[0]; pieces=lines[i].split('|'); assert len(pieces)==5
pieces[3]=' ACTIVE SAME R11. dry_run component COMPLETE wholeLinux23904/leg. Actual eleven-path configured MODEL FEES implemented/focused GREEN173+retained257 union430, root/peer all965 held; original RED1/2 and original68 compatibility preserved. Lifecycle retained model checks exactly2 original producer end links; initial checks/all other links unchanged, no finalizer-execution proof. NEXT commit+sync actual11/HF, clean published freeze965, ONE full R11-MODEL-FEES gate expected23957/leg with unchanged debt. FullRiskGate/P01-P18/69/nonflataccount/durability/Linuxvault/e-mail/economic proof incomplete. '
lines[i]='|'.join(pieces)
text=''.join(lines)
memory_dir=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
index=memory_dir/'MEMORY.md'; note=memory_dir/'project_ai-trader-desktop.md'
idx=index.read_text(encoding='utf-8'); idx_lines=idx.splitlines(keepends=True)
original_index=idx
assert idx_lines[0].startswith('- [AI trader desktop app]')
idx_lines[0]='- [AI trader desktop app](project_ai-trader-desktop.md) — current project: status, Arabic-only, code-only working rules, decision files, workflow gotchas; SAME R11 dry_run23904/leg complete, actual model-fee173 focused GREEN/full gate NEXT (2026-10-21)\n'
idx=''.join(idx_lines)
nt=note.read_text(encoding='utf-8'); nt_lines=nt.splitlines(keepends=True)
original_note=nt
current=[i for i,line in enumerate(nt_lines) if line.startswith('CURRENT 2026-10-21 SAME R11/Codex01a15df5: dry_run component COMPLETE,')]
assert len(current)==1
nt_lines[current[0]]='CURRENT 2026-10-21 SAME R11/Codex01a15df5: actual11path configured MODEL FEES implemented after publishedclaimbcebac9d; Linuxfocusedrun0003 GREEN173(28newnative)/0fail/collect/skip/deselect, root6c10/peer1a850 all965 held vs BEFOREff8eb. Historical257riskPASS incl25domain +173=union430, not singlefullfocused; originalRED1(257/3collect misappliedadminhunk) andRED2(146/19 initialproducer vs retainedlifecycle) preserved. Original offlineLinuxdiagnosticc872 confirms ONLYalive/stage2/2492 linkdelta, no economic/test/commit action. Finalrepairfae25/0a62/test533face exactadoptionda2f; originalinitialchecks/otherlinks remain strict, private retainedmodel recognizes exactoriginalTrueCOMPLETE->FalseENDED pair, helperpinnedrightpaper_configmodule; no finalizerexecutionreceipt/privatearbitrarywrite claim. AllchangedstaticsPASS; old68bytecompatb206+baseline43d5 remain originaldomain epoch, ALL20V1 ASTexact/pairabsent+FeeRates/RiskInputs unchanged. Actualvirtualleaf positives requireactualmodel/owner/sameRootCAS; duplicates/reductions/reject independent; genuinefinancialoracle2001/20 retained. NEXT commitactual11+HF/SAME2, ordinarysync, separately cleanpublishedcheck, fresh965fullfreeze and ONE R11-MODEL-FEES wholegateexpected23957/leg with originaldebt5failed/3collect/115skip+6mypy unchanged. Holdsource/docs throughroot+peeraudit. Prior dryrun23904/map23866 accepted their epochs. FullRiskGate/P01-P18/69/nonflataccount/durableorders+protection/Linuxvault/emaildelivery/economicproof incomplete. Continue SAME originalcheckout/main/Claude memory untilactualusage; no routinepermissionstops or account/mail/deploy/LIVE action.\n'
nt=''.join(nt_lines)
changes=[(handoff,text),(index,idx),(note,nt)]
original_texts={handoff:original_handoff,index:original_index,note:original_note}
saved=here/'focused-checkpoint-doc-preimages'
saved.mkdir(exist_ok=False)
receipt=[]
for p,newtext in changes:
    before=p.read_bytes()
    assert p.read_text(encoding='utf-8')==original_texts[p], 'concurrent update: '+str(p)
    (saved/p.name).write_bytes(before)
    p.write_text(newtext,encoding='utf-8')
    receipt.append({'path':str(p),'before':hashlib.sha256(before).hexdigest(),'after':sha(p)})
out=here/'focused-checkpoint-doc-receipt.json'; assert not out.exists()
out.write_text(json.dumps({'schema':'same-r11-focused-fee-existing-handoff-memory-checkpoint','changes':receipt},indent=2)+'\n')
print(sha(out))
