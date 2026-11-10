from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/image-build'
proof = (Q / 'SUCCESSOR_PREPARATION.json').read_bytes()
assert hashlib.sha256(proof).hexdigest() == 'ec076b441ed81bfaca774da1a56e54330f5069a07daafd2a91198e033bdc4562'
data = json.loads(proof)
assert data['all_existing_functions_AST_exact'] and data['whole_text_inverse_exact']
assert data['status'] == 'PREPARED_ONLY_NOT_EXECUTED_NOT_RELEASED_BUILD'
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
entry = f'ANSWER {stamp} TO ROOT: Current6a24 imagebuilder successor PREPAREDONLY f3feb156/proofec076b44, olddriver5909+all6functionASTexact/wholetextinverse; ONLYHEAD+uniqueupload/recordpaths+truthfulattemptmetadata. Old52a/records/context/tarstablecopy untouched. Notexecuted/notbuildreleased: normal63affectedA stillRUNNING exact6a24, currentarchitecture/inputacceptance beforebuild. ThenRootwillfreezeOWNrun-si9b-image-6a24ad4e+RAWproof, originalcontextCLI/retained4wheels/lockedbootstrap+Core3subset/offlinecensus, originalbuild-onlyarm64cachedreviewedlayer606, actualinspect/export/newtarR8; noemulatedtests. Newtar/path/SHA/R8notinvented/no blindoldpinreplacement, staticcensusandfiniteoracle/table/KITrebind stillrequired; no RouterOS/role/useract/operatorACK/release/full5/6. LatestCLAUDEinboxsuspendedperUSER preserved, source+evidencepointerpushed/ignoredmirrorUNCONFIRMEDLOCK_HELD.\n'
text = text.replace(anchor, anchor + '\n' + entry, 1)
lines = text.splitlines(keepends=True)
prefix = '| P6 Root account-operator IMAGE context |'
hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(hits) == 1
old_row = lines[hits[0]]
archive = Q / 'PREVIOUS_IMAGE_CONTEXT_BOARD_ROW.md'
assert not archive.exists()
archive.write_text(old_row, encoding='utf-8')
lines[hits[0]] = '| P6 Root account-operator IMAGE context | Root01a187fc / win-naji | CURRENTcoherent6a24 defaultPG0/all2512RAWheld;63toolaffectedA running beforecostlybuild. Existingdriver5909 successorPREPAREDONLY f3feb156/proofec076b44/all6functionASTexact, onlyHEAD/uniqueoutput/metadata; no newcontext/image/tar/R8/nativeclaims. Actualnewbuildcontext+wheel/census+image/runtime/operatoracceptance remainOPEN. Historical7b55626-filecontext40cb824d and52a8e32-payloadimage retained; previousrow archived current-coherent-6a24/image-build/PREVIOUS_IMAGE_CONTEXT_BOARD_ROW.md. Old52aNOTcurrent2COPY+3wheelmembersdiffer; no blindpin/releasepermission. |\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Prepare preserved SI9 build recipe for the coherent source'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('CURRENT_BUILD_PREPARATION_RECORDED_NOT_EXECUTED')
