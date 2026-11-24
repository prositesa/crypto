def root_role_start_command(run: str, binding_sha256: str, dev: int, ino: int) -> str:
    """Only pinned courier bytes and the actual native creation identity reach Root."""
    if re.fullmatch(r"[0-9a-f]{64}", binding_sha256) is None:
        raise UsageError("invalid installed-role binding hash")
    if type(dev) is not int or type(ino) is not int or dev < 0 or ino <= 0:
        raise UsageError("invalid installed-role creation identity")
    return shlex.join(
        (
            "exec",
            ROUTER_PYTHON,
            "-I",
            "-S",
            "-B",
            "-c",
            _ROOT_ROLE_START,
            validate_root_role_run(run),
            binding_sha256,
            str(dev),
            str(ino),
        )
    )
