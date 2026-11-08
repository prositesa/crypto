from pathlib import Path
import ast,datetime,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-clock';Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/paper-post-start-market-clock-v1/candidate-guard-v1';p=W/'tests/unit/service/test_native_paper_market_clock.py';old=p.read_text(encoding='utf-8');assert not subprocess.check_output(['git','status','--porcelain'],cwd=W).strip();assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()=='22e20a440887a5a9ed597ed3b040dd90755ef99b';(Q/'CACHE_DIAG_ORIGINAL_TEST.py').write_bytes(p.read_bytes())
marker='                with pytest.raises(RuntimeError, match="ORIGINAL_CONSTRUCTION_REQUIRED"):\n                    native_paper_market_bundle_values(shell)';assert old.count(marker)==1
extra='''                changes = []
                for owner_kind, originals, mro, bases, _error in paper_clock._CLOCK_NAMESPACES:
                    current = vars(owner_kind)
                    expected = dict(originals)
                    changes.append(
                        {
                            "kind": owner_kind.__name__,
                            "added": sorted(current.keys() - expected.keys()),
                            "removed": sorted(expected.keys() - current.keys()),
                            "changed": [
                                name for name, value in originals
                                if name in current and current[name] is not value
                            ],
                            "same_mro": owner_kind.__mro__ == mro,
                            "same_bases": owner_kind.__bases__ == bases,
                        }
                    )
                print(  # noqa: T201 -- Bounded actual class-name/field-name diagnostic only.
                    "CLOCK-COPY-CLASS-DELTA " + json.dumps(changes, sort_keys=True), flush=True
                )
'''
new=old.replace(marker,extra+marker,1);p.write_text(new,encoding='utf-8',newline='\n');assert new.replace(extra,'',1)==old
proof={'grade':'TEST_ONLY_ACTUAL_CLASS_NAMESPACE_DIAGNOSTIC_NATIVE_UNRUN','base':'22e20a440887a5a9ed597ed3b040dd90755ef99b','whole_module_inverse_exact':True,'all_product_unchanged':True,'diagnostic':'ONLY original5class names +added/removed/changed fieldnames +MRO/base bool AFTER real copy before originalguard. No fieldvalues/callback/source replacement or guard change. Original failingassertion/cleanup unchanged.','selector':'tests/unit/service/test_native_paper_market_clock.py::test_only_original_completed_clock_instance_can_bind_market_metadata[copy]','expected':'SourcecauseUNKNOWN; preserveactualRED/teststdout, not a positive/phaseclaim','test_sha256':hashlib.sha256(p.read_bytes()).hexdigest()};out=Q/'CACHE_DIAG_SOURCE_PROOF.json';out.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8',newline='\n');d=hashlib.sha256(out.read_bytes()).hexdigest()
p=W/'docs/HANDOFF.md';s=p.read_text(encoding='utf-8');now=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC');line=f'ANSWER {now} TO UID/CLAUDE/ROOT: Actualclock42 CLEAN RED14/28PASS retained. TESTONLY ONEoriginalcopycase diagnostic sourceproof{d}; actual5originalclass name/key deltas +MRO/bases bool afterrealcopy beforeoriginalassertion, no values/callback/product/oracle/cleanup change. Hoststdlibcopyadds __slotnames__ on unrelatedProbe, hypothesisonly; qualifiednativeone nextafterstatic/currentPG, sourcefixholduntilactualdelta. No blind28replay/default/phaseclaim.';assert p.read_text(encoding='utf-8')==s;p.write_text(s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+line+'\n',1),encoding='utf-8',newline='\n');print('PROOF',d)
