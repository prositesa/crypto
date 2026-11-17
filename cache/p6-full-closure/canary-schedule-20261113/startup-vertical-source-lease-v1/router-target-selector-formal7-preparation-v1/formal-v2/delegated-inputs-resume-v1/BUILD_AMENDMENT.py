from pathlib import Path
import difflib
import hashlib

D = Path(__file__).parent
A = D / 'amendment-v1'
A.mkdir(exist_ok=False)
raw = (D / 'PROPOSED_DELEGATED_INPUTS.py').read_bytes()
assert hashlib.sha256(raw).hexdigest() == '5857b29714057a35957eba5b70a12e122d80e6e859e217d0e30ca2c2dbfe7d64'
text = raw.decode('utf-8')
text = text.replace('        stage = "BYTECODE_EXECUTION_CLASSIFICATION"\n', '''        stage = "BYTECODE_EXECUTION_CLASSIFICATION"
        selected_cache_paths = {path for path in deferred
                                if classify_bytecode(path, owners, selected_infos, namespace_dirs, module_names)[0] == "EXECUTED_NAMESPACE"}
        selected_cache_metadata_before = input_metadata_stamp(selected_cache_paths)
''')
text = text.replace('        require(input_metadata_stamp(owners) == before_metadata, "installed metadata drift during resume/capture")', '''        require(input_metadata_stamp(owners) == before_metadata, "installed metadata drift during resume/capture")
        require(input_metadata_stamp(selected_cache_paths) == selected_cache_metadata_before,
                "selected cached bytecode metadata drift during resume/capture")''')
text = text.replace('    if not args.execute or args.worktree is None or args.output is None or args.resume_contract is None or args.resume_contract_sha256 is None:\n        raise SystemExit("PREPARATION ONLY: explicit frozen worktree and evidence output required")\n    resume = load_resume(args.resume_contract, args.resume_contract_sha256, args.worktree)\n    capture(args.worktree, args.output, resume=resume)', '''    if not args.execute or args.worktree is None or args.output is None:
        raise SystemExit("PREPARATION ONLY: explicit frozen worktree and evidence output required")
    if (args.resume_contract is None) != (args.resume_contract_sha256 is None):
        raise SystemExit("resume contract and SHA256 must be supplied together")
    resume = None
    if args.resume_contract is not None:
        resume = load_resume(args.resume_contract, args.resume_contract_sha256, args.worktree)
    capture(args.worktree, args.output, resume=resume)''')
assert text != raw.decode('utf-8')
(A / 'PROPOSED_DELEGATED_INPUTS.py').write_bytes(text.encode('utf-8'))
(A / 'DIFF_FROM_5857.patch').write_text(''.join(difflib.unified_diff(raw.decode('utf-8').splitlines(True), text.splitlines(True), fromfile='PROPOSED.5857.py', tofile='PROPOSED.amendment.py')), encoding='utf-8')
print(hashlib.sha256(text.encode('utf-8')).hexdigest())
