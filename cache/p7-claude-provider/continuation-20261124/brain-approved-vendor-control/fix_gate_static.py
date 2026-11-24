from pathlib import Path
p=Path('C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/brain-approved-vendor-control')
f=p/'candidate/scripts/linux_gate.py';s=f.read_text(encoding='utf-8')
a='''        if brain_cli_approved:
            _release_prefix_absence(self.run, brain_cli=True, approved=True)
        elif release or brain_cli:
            _release_prefix_absence(self.run, brain_cli=brain_cli)''';b='''        if release or brain_cli:
            _release_prefix_absence(self.run, brain_cli=brain_cli, approved=brain_cli_approved)''';assert a in s;s=s.replace(a,b)
a='''        large = (approved and name == "claude-cli-2.1.292-approved.tar.gz"
                 and row == {"size": 110318926,
                             "sha256": "aa1cb6e9662c6b91bf9a9ba39195f0d5905f69c61762fa4e785a3944f5a69568"})
        if type(row["size"]) is not int or row["size"] < 0 or (row["size"] > 33554432 and not large):''';b='''        large = (approved and name == "claude-cli-2.1.292-approved.tar.gz"
                 and row == {"size": 110318926,
                             "sha256": ("aa1cb6e9662c6b91bf9a9ba39195f0d5905f69c61762fa4e7"
                                        "85a3944f5a69568")})
        if (type(row["size"]) is not int or row["size"] < 0
                or (row["size"] > 33554432 and not large)):''';assert a in s;s=s.replace(a,b)
a='''    if approved and inputs.get("approved_vendor_bundle") != {
        "file": _BRAIN_APPROVED_LEAF,
        "size": _BRAIN_APPROVED_BYTES,
        "sha256": _BRAIN_APPROVED_SHA256,
    }:
        return failure
''';assert a in s;s=s.replace(a,'')
needle='''        or _release_inputs_refused(inputs)
    ):
        return failure
    pid = report.get("root_pid")'''
# Only the shared brain function receives this additional input relation.
start=s.index('def _brain_cli_native_findings');end=s.index('def brain_cli_native_findings',start)
part=s[start:end];assert needle in part
part=part.replace(needle,'''        or _release_inputs_refused(inputs)
        or (approved and inputs.get("approved_vendor_bundle") != {
            "file": _BRAIN_APPROVED_LEAF, "size": _BRAIN_APPROVED_BYTES,
            "sha256": _BRAIN_APPROVED_SHA256,
        })
    ):
        return failure
    pid = report.get("root_pid")''');s=s[:start]+part+s[end:]
f.write_text(s,encoding='utf-8',newline='\n')
f=p/'candidate/tests/unit/scaffold/test_linux_gate_router.py';s=f.read_text(encoding='utf-8')
s=s.replace('''    exec(
        compile(ast.Module(body=nodes, type_ignores=[]), "<bootstrap-pure-metadata>", "exec"), scope
    )  # noqa: S102 -- Fixed trusted definitions, no native bootstrap statements.''','''    exec(  # noqa: S102 -- Fixed trusted pure definitions, no native bootstrap statements.
        compile(ast.Module(body=nodes, type_ignores=[]), "<bootstrap-pure-metadata>", "exec"), scope
    )''')
s=s.replace('scope["rows_ok"]({"ordinary": {"size": 33554433, "sha256": "1" * 64}}, True)','scope["rows_ok"]({"ordinary": {"size": 33554433, "sha256": "1" * 64}}, approved=True)')
s=s.replace('''        allowed = scope["approved_payload_rows"](binding, json.dumps(body))
        scope["rows_ok"](binding["payload"], allowed)''','''        scope["rows_ok"](binding["payload"], approved=scope["approved_payload_rows"](binding, json.dumps(body)))''')
s=s.replace('''            / "p7-claude-provider/continuation-20261124/brain-approved-vendor-control/approved-payload"''','''            / "p7-claude-provider/continuation-20261124/brain-approved-vendor-control"
            / "approved-payload"''')
f.write_text(s,encoding='utf-8',newline='\n')
print('Fixed static issues without changing defaults or bounds')