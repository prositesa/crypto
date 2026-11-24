def remote_precondition_census(
    link: RouterLink,
    cwd: Path,
    *,
    case: str,
    declare: Callable[[], tuple[dict[str, frozenset[str]], str]],
    bind: Callable[[], dict[str, Any]],
    evidence: Path,
    target: str = ROUTER_DEFAULT_TARGET,
) -> tuple[dict[str, Any], str]:
    """S2: the read-only census of the installed-role purpose AFTER the unchanged check_target and
    the exact pack, BEFORE root_role_mkrun_command. The selected closed RouterTarget binds
    its literal Root endpoint on int port22 and the census expected hostname. RECORD_ONLY
    (Root R2): binding, declaration, transport, grammar,
    program and census-field failures are recorded and admitted. Only TARGET, FD_RETIREMENT
    (Root R1) and a reviewed enforced triple refuse, always after the record is written."""
    purpose = "role"
    host, port = link.target.host, link.target.port
    selected: RouterTarget | None
    try:
        selected = RouterTarget(host=host, port=port, name=target)
    except UsageError:
        selected = None
    if selected is not None and getattr(link.target, "name", None) != selected.name:
        selected = None
    command = None if selected is None else target_census_command(purpose, target=selected.name)
    record: dict[str, Any] = {
        "format": PRECONDITION_RECORD_FORMAT,
        "site": "before-mkrun",
        "purpose": purpose,
        "case": case,
        "mode": "RECORD_ONLY",
        "enforced": [],
        "binding": None,
        "target": {
            "host": host
            if type(host) is str and len(host) <= _PRECONDITION_HOST_LIMIT
            else "REFUSED",
            "port": port if type(port) is int and 0 < port <= MAX_PORT else "REFUSED",
        },
        "program_sha256": PRECONDITION_CENSUS_SHA256,
        "command_sha256": None
        if command is None
        else hashlib.sha256(command.encode("utf-8")).hexdigest(),
        "declaration_sha256": None,
        "declared": None,
        "census_sha256": None,
        "census": None,
        "refusals": [],
        "recorded_refusals": [],
        "verdict": "ADMITTED",
    }
    refusals: list[str] = []
    recorded: list[str] = []
    declared: dict[str, frozenset[str]] | None = None
    words: dict[str, Any] | None = None
    try:
        record["binding"] = dict(bind())
    except (OSError, ValueError, KeyError, TypeError, InfraError):
        recorded.append("BINDING")
    try:
        declared, record["declaration_sha256"] = declare()
        record["declared"] = {name: sorted(value) for name, value in sorted(declared.items())}
    except PreconditionRefusedError:
        recorded.append("DECLARATION")
    if command is None:
        refusals.append("TARGET")  # Never send a mismatched/unknown/production endpoint.
    else:
        try:
            try:
                code, output = link.remote(command, cwd=cwd)
            except (InfraError, OSError) as error:
                raise PreconditionRefusedError(("TRANSPORT",), purpose) from error
            raw, census = target_census_answer(purpose, code, output)
            record.update(census_sha256=hashlib.sha256(raw).hexdigest(), census=census)
            words = census["words"]
        except PreconditionRefusedError as refused:
            # Root R1: an unproven descriptor retirement is never a recorded-only word.
            (refusals if refused.words == ("FD_RETIREMENT",) else recorded).extend(refused.words)
    enforced, field_refusals = _precondition_judge(purpose, case, declared, words)
    record["enforced"] = sorted(
        name for (where, kind, name) in _PRECONDITION_ENFORCED if (where, kind) == (purpose, case)
    )
    record["mode"] = "ENFORCING" if record["enforced"] else "RECORD_ONLY"
    refusals += enforced
    recorded += field_refusals
    record.update(
        refusals=refusals, recorded_refusals=recorded, verdict="REFUSED" if refusals else "ADMITTED"
    )
    digest = _precondition_write(evidence, record)
    if record["refusals"]:
        raise PreconditionRefusedError(
            tuple(record["refusals"]), f"before the installed-role mkrun ({shown(evidence)})"
        )
    return record, digest
