"""Connect IMAGE/build inputs only; Kernel path remains exclusively with Root."""
from pathlib import Path

W = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-default-portal-ca-01a20b61")


def replace(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError("exact Root IMAGE anchor refused: " + old[:90])
    return text.replace(old, new, 1)


p = W / "deploy/router/supervisor_image.py"
text = p.read_text()
text = replace(text, "    from deploy.router import supervisor as kernel_types\n", "    from deploy.router import portal_tls as portal_tls_types\n    from deploy.router import supervisor as kernel_types\n")
start = text.index("def ensure_tls(k: Kernel) -> str:\n")
end = text.index("\n\n@dataclass(frozen=True, slots=True)\nclass ActiveRelease:", start)
text = text[:start] + '''def ensure_tls(k: Kernel) -> str:
    """The old synchronous self-signed bootstrap is retired; native owner is required."""
    del k
    raise ImageError("IMAGE Portal TLS requires its native Root owner")
''' + text[end:]
start = text.index("        tls_ready = False\n", text.index("def run_services("))
end = text.index('        portal = next((spec for spec in specs if spec.name == "portal"), None)\n', start)
text = text[:start] + text[end:]
text = replace(text, '''                if not tls_ready:
                    raise ImageError("IMAGE portal TLS unavailable")
''', "")
text = replace(text, '''        _bind_source(k, instance, source_directory, specs, maintenance=maintenance)
''', '''        if not maintenance and any(spec.name == "portal" for spec in specs):
            try:
                module = cast("PortalTlsModule", _image_module(LIB / "portal_tls.py", "_trader_portal_tls"))
                owner = module.Owner(cast("portal_tls_types.NativeKernel", k), instance)
                instance.bind_portal_tls(owner)
            except (OSError, ValueError):
                # Portal alone remains HELD; the original SSH/Core graph continues.
                sys.stdout.write('{"event":"image","state":"TLS_UNAVAILABLE"}\\n')
        _bind_source(k, instance, source_directory, specs, maintenance=maintenance)
''')
point = "def run_services(  # noqa: C901, PLR0912, PLR0915 -- One native constructor, SSH fallback and independent lifetime retirement.\n"
text = replace(text, point, '''class PortalTlsModule(Protocol):
    Owner: type[portal_tls_types.Owner]


''' + point)
p.write_text(text, newline="\n")
p = W / "deploy/router/Dockerfile"
text = p.read_text()
text = replace(text, "COPY --chmod=0644 safebox_state.py safebox_tls.py safebox_web.py sbox_release.py sbox_tls_control.py /usr/local/lib/trader-vps/", "COPY --chmod=0644 portal_tls.py safebox_state.py safebox_tls.py safebox_web.py sbox_release.py sbox_tls_control.py /usr/local/lib/trader-vps/")
p.write_text(text, newline="\n")
p = W / "scripts/deploy/build_image_context.py"
text = replace(p.read_text(), '    "profile.sh",\n', '    "portal_tls.py",\n    "profile.sh",\n')
p.write_text(text, newline="\n")
print("Root IMAGE/build paths connected; Kernel hook pending temporary owner return")
