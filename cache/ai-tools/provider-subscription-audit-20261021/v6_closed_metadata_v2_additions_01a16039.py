"""Builder input only; shared closed metadata for successful and failed receipts."""

DIAGNOSTIC_ERRORS = frozenset(("TimeoutExpired", "DeadlineExpired", "InstallError", "OSError", "ValueError", "TypeError", "FileNotFoundError", "PermissionError", "BlockingIOError", "RuntimeError", "OtherError", "InvalidReceipt"))
DIAGNOSTIC_PHASES = frozenset(("start", "recovery-preconditions", "platform", "wheel-acquire", "wheel-extract", "vendor-version", "verify-preserved-predecessors-and-absence", "diagnostic", "diagnostic-verification", "terminal-validation"))


def _metadata_number(value, maximum, integer=False):
    return type(value) in ((int,) if integer else (int, float)) and 0 <= value <= maximum and math.isfinite(value)


def _metadata_sha(value):
    return type(value) is str and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _metadata_usage_valid(value):
    if type(value) is not dict or type(value.get("available")) is not bool:
        return False
    if not value["available"]:
        return set(value) == {"available", "error"} and value["error"] in ("CountersUnavailable", "InvalidCounters")
    counters=value.get("counters")
    return set(value)=={"available","counters"} and type(counters) is dict and set(counters)=={"self","children"} and all(type(row) is dict and set(row)=={"ru_utime","ru_stime","ru_maxrss","ru_minflt","ru_majflt","ru_inblock","ru_oublock","ru_nvcsw","ru_nivcsw"} and all(_metadata_number(item,2**64-1) for item in row.values()) for row in counters.values())


def _metadata_child_valid(value):
    if type(value) is not dict:
        return False
    stage=value.get("stage")
    if stage=="unavailable":
        return set(value)=={"stage"}
    if stage not in ("spawn","drain","wait","cleanup") or not set(value)<={"stage","elapsed_seconds","timeout_seconds","stdout_bytes","stderr_bytes","stdout_sha256","stderr_sha256","primary_error","cleanup_error","returncode","reaped"}:
        return False
    return (
        all(_metadata_number(value[k],10000) for k in ("elapsed_seconds","timeout_seconds") if k in value)
        and all(_metadata_number(value[k],16385,True) for k in ("stdout_bytes","stderr_bytes") if k in value)
        and all(_metadata_sha(value[k]) for k in ("stdout_sha256","stderr_sha256") if k in value)
        and all(value[k] is None or value[k] in DIAGNOSTIC_ERRORS for k in ("primary_error","cleanup_error") if k in value)
        and ("returncode" not in value or value["returncode"] is None or (type(value["returncode"]) is int and -2**31<=value["returncode"]<=2**31-1))
        and ("reaped" not in value or type(value["reaped"]) is bool)
    )


def diagnostic_failure_metadata_valid(probes):
    """Accept zero/one closed partial probe, including interrupted construction."""
    try:
        if type(probes) is not list or len(probes)>1:
            return False
        for probe in probes:
            if type(probe) is not dict:
                return False
            status=probe.get("status")
            if status=="passed":
                if not diagnostic_metadata_valid([probe]):
                    return False
                continue
            common={"check","cap_seconds","effective_timeout_seconds","samples","resources_before","status"}
            after={"elapsed_seconds","resources_after"}
            fields=set(probe)
            if fields & after:
                if not after<=fields or not _metadata_number(probe["elapsed_seconds"],900) or not _metadata_usage_valid(probe["resources_after"]):
                    return False
                fields=fields-after
            if (
                probe.get("check")!="version" or type(probe.get("cap_seconds")) is not int or probe["cap_seconds"]!=15
                or not _metadata_number(probe.get("effective_timeout_seconds"),15) or probe["effective_timeout_seconds"]==0
                or not diagnostic_samples_valid(probe.get("samples")) or not _metadata_usage_valid(probe.get("resources_before"))
            ):
                return False
            if status=="started":
                if fields!=common:
                    return False
            elif status=="failed":
                if fields!=common|{"error","child"} or probe["error"] not in DIAGNOSTIC_ERRORS or not _metadata_child_valid(probe["child"]):
                    return False
            elif status=="returned":
                if fields!=common|{"exit","stdout_bytes","stderr_bytes","stdout_sha256","stderr_sha256"} or type(probe["exit"]) is not int or not -2**31<=probe["exit"]<=2**31-1 or not all(_metadata_number(probe[k],16384,True) for k in ("stdout_bytes","stderr_bytes")) or not all(_metadata_sha(probe[k]) for k in ("stdout_sha256","stderr_sha256")):
                    return False
            else:
                return False
        return True
    except (ValueError,TypeError,OverflowError,KeyError):
        return False


def _metadata_phases_valid(phases):
    return type(phases) is list and len(phases)<=10 and all(type(row) is dict and set(row)=={"phase","elapsed_seconds"} and row["phase"] in DIAGNOSTIC_PHASES and _metadata_number(row["elapsed_seconds"],900) for row in phases)


def _diagnostic_result_valid(value, augmented):
    if type(value) is not dict:
        return False
    base={"status","purpose","installed","binary_sha256","wheel_sha256","account_files_read","model_calls"}
    extra={"probe_diagnostics","phases","elapsed_seconds"}
    allowed=(base|extra,) if augmented else (base,base|extra)
    if set(value) not in allowed:
        return False
    if value["status"]!="version-passed" or value["purpose"]!=PURPOSE_DIAGNOSTIC or value["installed"] is not False or value["binary_sha256"]!=FILES[BINARY][1] or value["wheel_sha256"]!=WHEEL_SHA or value["account_files_read"] is not False or type(value["model_calls"]) is not int or value["model_calls"]!=0:
        return False
    return not (set(value)&extra) or (diagnostic_metadata_valid(value["probe_diagnostics"]) and _metadata_phases_valid(value["phases"]) and _metadata_number(value["elapsed_seconds"],900))


def _verification_result_valid(value):
    return type(value) is dict and set(value)=={"status","purpose","installed"} and value["status"]=="diagnostic-verified" and value["purpose"]==PURPOSE_DIAGNOSTIC and value["installed"] is False


def _terminal_metadata_valid(result,owner):
    common={"owner","job_id","source_sha256","wheel_sha256","purpose","installed","install","status"}
    budgets={"install_budget_seconds","verification_budget_seconds"}
    outputs={"diagnostic","verification"}
    if type(result) is not dict or result.get("owner")!=JOB_OWNER or result.get("job_id")!=owner["job_id"] or result.get("source_sha256")!=owner["source_sha256"] or result.get("wheel_sha256")!=WHEEL_SHA or result.get("purpose")!=PURPOSE_DIAGNOSTIC or result.get("installed") is not False or result.get("install") is not None:
        return False
    if len((json.dumps(result,sort_keys=True,allow_nan=False)+"\n").encode())>JOB_LIMIT:
        return False
    status=result["status"]
    if status=="JOB_START_FAILED":
        return set(result)==common|{"phase","error","verification"} and result["phase"]=="worker-launch-or-identity" and result["error"] in DIAGNOSTIC_ERRORS and result["verification"] is None
    if not all(_metadata_number(result.get(k),cap) and result[k]>0 for k,cap in (("install_budget_seconds",900),("verification_budget_seconds",90))):
        return False
    if status=="JOB_SUCCEEDED":
        return set(result)==common|budgets|outputs and _diagnostic_result_valid(result["diagnostic"],True) and _verification_result_valid(result["verification"])
    if status!="JOB_FAILED" or set(result)!=common|budgets|outputs|{"error","operation","probe_diagnostics","phase","phases"}:
        return False
    return result["error"] in DIAGNOSTIC_ERRORS and result["operation"] in ("diagnostic","diagnostic-verification","terminal-validation") and result["phase"] in DIAGNOSTIC_PHASES and _metadata_phases_valid(result["phases"]) and diagnostic_failure_metadata_valid(result["probe_diagnostics"]) and (result["diagnostic"] is None or _diagnostic_result_valid(result["diagnostic"],False)) and (result["verification"] is None or _verification_result_valid(result["verification"]))
