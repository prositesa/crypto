"""Exact R12 consumer edits; keep original functions/classes and lexical sites."""

import ast
import hashlib
import json
import textwrap
from pathlib import Path


HERE = Path(__file__).parent
edits = {}


def metadata(error, *, model=False, level=4):
    result = '''segment_role = _NATIVE_SEGMENT_SUPPLIER
segment_size = 7
if type(segment_role) is not tuple or len(segment_role) != segment_size:
    raise ERROR("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
segment_current = segment_role[0]
if (
    type(segment_current) is not FunctionType
    or _native_segment_operations is not segment_current
    or segment_current.__code__ is not segment_role[1]
    or segment_current.__globals__ is not segment_role[2]
    or segment_current.__closure__ is not segment_role[3]
    or segment_current.__defaults__ is not segment_role[5]
    or segment_current.__kwdefaults__ is not segment_role[6]
    or len(segment_current.__closure__ or ()) != len(segment_role[4])
    or any(cell.cell_contents is not value for cell, value in zip(segment_current.__closure__ or (), segment_role[4], strict=True))
):
    raise ERROR("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
try:
    BINDING = segment_current()
except ValueError as refusal:
    raise ERROR("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED") from refusal
'''
    result = result.replace("ERROR", error).replace("BINDING", "_, margin_model_of" if model else "require_binance_segment, _")
    return textwrap.indent(result, " " * level)


def guard(error, code, operand, *, level=4):
    return textwrap.indent(f'''try:
    require_binance_segment({operand})
except ValueError:
    raise {error}({code!r}) from None
''', " " * level)


def apply(logical, changes):
    original = (HERE / "original" / logical).read_text(encoding="utf-8")
    result = original
    rows = []
    for old, new in changes:
        assert result.count(old) == 1, (logical, old[:100], result.count(old))
        result = result.replace(old, new, 1)
        rows.append({"old": old, "new": new})
    module = ast.parse(result)
    if not any(isinstance(node, ast.ImportFrom) and node.module == "types" and any(name.name == "FunctionType" and name.asname is None for name in node.names) for node in module.body):
        first = next(node for node in module.body if isinstance(node, (ast.Import, ast.ImportFrom)) and not isinstance(node, ast.ImportFrom) or isinstance(node, ast.ImportFrom) and node.module != "__future__")
        lines = result.splitlines(keepends=True)
        lines.insert(first.lineno - 1, "from types import FunctionType\n")
        result = "".join(lines)
    addition = "from trader_domain.venues import _NATIVE_SEGMENT_SUPPLIER, _native_segment_operations\n"
    lines = result.splitlines(keepends=True)
    module = ast.parse(result)
    anchors = [node for node in module.body if isinstance(node, ast.ImportFrom) and node.module == "trader_domain.venues"]
    if not anchors:
        anchors = [node for node in module.body if isinstance(node, ast.ImportFrom) and node.module == "trader_domain.contract_family"]
    venue_import = anchors[0]
    lines.insert(venue_import.end_lineno, addition)
    result = "".join(lines)
    ast.parse(result)
    destination = HERE / "candidate" / logical
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(result, encoding="utf-8", newline="")
    edits[logical] = {"original_sha256": hashlib.sha256(original.encode("utf-8")).hexdigest(), "candidate_sha256": hashlib.sha256(destination.read_bytes()).hexdigest(), "replacements": rows, "added_imports": ["types.FunctionType only if absent", "defining segment metadata/getter only"]}


p = "src/trader/sys/service/"
apply(p + "binance_capabilities.py", [(
    "        rows = tuple(row for row in WRITE_TABLE if row.segment is key.segment)\n",
    metadata("ValueError", level=8) + "        require_binance_segment(key.segment)\n        rows = tuple(row for row in WRITE_TABLE if row.segment is key.segment)\n",
)])
apply(p + "execution_bootstrap.py", [(
    '    if type(listing) is not Listing or listing.venue is not ContractVenue.USD_M:\n        raise RuntimeInputsUnavailableError("PAPER_CURRENT_USDM_LISTING_REQUIRED")\n',
    '    if type(listing) is not Listing:\n        raise RuntimeInputsUnavailableError("PAPER_CURRENT_USDM_LISTING_REQUIRED")\n' + metadata("RuntimeInputsUnavailableError") + guard("RuntimeInputsUnavailableError", "PAPER_CURRENT_USDM_LISTING_REQUIRED", "listing.venue") + '    if listing.venue is not ContractVenue.USD_M:\n        raise RuntimeInputsUnavailableError("PAPER_CURRENT_USDM_LISTING_REQUIRED")\n',
)])
apply(p + "paper_financial_source.py", [(
    '            or any(key.segment is not ContractVenue.USD_M for key in keys)\n        ):\n            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_INPUTS_REQUIRED")\n',
    '        ):\n            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_INPUTS_REQUIRED")\n' + metadata("NativePaperFinancialUnavailableError", level=8) + '        try:\n            _ = (*(require_binance_segment(key.segment) for key in keys),)\n        except ValueError:\n            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_INPUTS_REQUIRED") from None\n        if any(key.segment is not ContractVenue.USD_M for key in keys):\n            raise NativePaperFinancialUnavailableError("PAPER_FINANCIAL_ORIGINAL_INPUTS_REQUIRED")\n',
)])
apply(p + "paper_funding.py", [(
    '        or snapshot.record.venue is not ContractVenue.USD_M\n',
    '    ):\n        raise PaperFundingUnavailableError("PAPER_FUNDING_NATIVE_STREAM_ESTIMATE_REQUIRED")\n' + metadata("PaperFundingUnavailableError") + guard("PaperFundingUnavailableError", "PAPER_FUNDING_NATIVE_STREAM_ESTIMATE_REQUIRED", "snapshot.record.venue") + '    if (\n        snapshot.record.venue is not ContractVenue.USD_M\n',
), (
    '            or any(k.segment is not ContractVenue.USD_M for k in keys)\n        ):\n            raise PaperFundingUnavailableError("PAPER_FUNDING_EXACT_SELECTED_KEY_REQUIRED")\n',
    '        ):\n            raise PaperFundingUnavailableError("PAPER_FUNDING_EXACT_SELECTED_KEY_REQUIRED")\n' + metadata("PaperFundingUnavailableError", level=8) + '        try:\n            _ = (*(require_binance_segment(k.segment) for k in keys),)\n        except ValueError:\n            raise PaperFundingUnavailableError("PAPER_FUNDING_EXACT_SELECTED_KEY_REQUIRED") from None\n        if any(k.segment is not ContractVenue.USD_M for k in keys):\n            raise PaperFundingUnavailableError("PAPER_FUNDING_EXACT_SELECTED_KEY_REQUIRED")\n',
)])
apply(p + "paper_plans.py", [(
    '            or scope.segment is not ContractVenue.USD_M\n        ):\n            raise NativePaperPlanUnavailableError("PAPER_PLAN_SUPPORTED_SCOPE_REQUIRED")\n',
    '        ):\n            raise NativePaperPlanUnavailableError("PAPER_PLAN_SUPPORTED_SCOPE_REQUIRED")\n' + metadata("NativePaperPlanUnavailableError", level=8) + guard("NativePaperPlanUnavailableError", "PAPER_PLAN_SUPPORTED_SCOPE_REQUIRED", "scope.segment", level=8) + '        if scope.segment is not ContractVenue.USD_M:\n            raise NativePaperPlanUnavailableError("PAPER_PLAN_SUPPORTED_SCOPE_REQUIRED")\n',
)])
apply(p + "paper_profiles.py", [(
    '        or key.segment is not ContractVenue.USD_M\n',
    '    ):\n        raise PaperConfigurationUnavailable("PAPER_PROFILE_SUPPORTED_NATIVE_SOURCE_REQUIRED")\n' + metadata("PaperConfigurationUnavailable") + guard("PaperConfigurationUnavailable", "PAPER_PROFILE_SUPPORTED_NATIVE_SOURCE_REQUIRED", "key.segment") + '    if (\n        key.segment is not ContractVenue.USD_M\n',
)])
apply(p + "paper_recovery.py", [(
    '    if any(pool.segment is not ContractVenue.USD_M or pool.asset != "USDT" for pool in cut.pools):\n',
    metadata("NativePaperRecoveryUnavailableError") + '    try:\n        _ = (*(require_binance_segment(pool.segment) for pool in cut.pools),)\n    except ValueError:\n        raise NativePaperRecoveryUnavailableError("PAPER_RECOVERY_SUPPORTED_ACCOUNTING_SCOPE_REQUIRED") from None\n    if any(pool.segment is not ContractVenue.USD_M or pool.asset != "USDT" for pool in cut.pools):\n',
)])
apply(p + "paper_service.py", [(
    '            or any(key.segment is not ContractVenue.USD_M for key in keys)\n        ):\n            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_INPUTS_REQUIRED")\n',
    '        ):\n            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_INPUTS_REQUIRED")\n' + metadata("NativePaperServiceUnavailableError", level=8) + '        try:\n            _ = (*(require_binance_segment(key.segment) for key in keys),)\n        except ValueError:\n            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_INPUTS_REQUIRED") from None\n        if any(key.segment is not ContractVenue.USD_M for key in keys):\n            raise NativePaperServiceUnavailableError("PAPER_SERVICE_ORIGINAL_INPUTS_REQUIRED")\n',
)])
apply("src/trader_domain/paper_native_flat.py", [(
    '            or self.profile.key.segment is not ContractVenue.USD_M\n',
    '        ):\n            raise ValueError("native flat initialization supports funded Binance USD-M/USDT only")\n' + metadata("ValueError", level=8) + guard("ValueError", "native flat initialization supports funded Binance USD-M/USDT only", "self.profile.key.segment", level=8) + '        if (\n            self.profile.key.segment is not ContractVenue.USD_M\n',
)])
apply("src/trader_domain/usdm_funding_history.py", [(
    '    if type(venue) is not ContractVenue or venue is not ContractVenue.USD_M:\n        raise ValueError("USD-M funding history requires its exact segment")\n',
    '    if type(venue) is not ContractVenue:\n        raise ValueError("USD-M funding history requires its exact segment")\n' + metadata("ValueError") + guard("ValueError", "USD-M funding history requires its exact segment", "venue") + '    if venue is not ContractVenue.USD_M:\n        raise ValueError("USD-M funding history requires its exact segment")\n',
)])
apply("src/trader_domain/recon_model.py", [(
    '        or row.scope.segment is not ContractVenue.USD_M\n    ):\n        raise ValueError("RECON_POSITION_FACT_MISMATCH")\n',
    '    ):\n        raise ValueError("RECON_POSITION_FACT_MISMATCH")\n' + metadata("ValueError", model=True) + '    if margin_model_of(row.scope.segment) is not MarginModel.BINANCE_USDM:\n        raise ValueError("RECON_POSITION_FACT_MISMATCH")\n',
), (
    '    if (\n        margin is MarginType.UNKNOWN\n        and scope.venue_id is VenueId.BINANCE\n        and scope.segment is ContractVenue.USD_M\n    ):\n        margin, leverage = same_read_position_config(c.read, row)\n',
    '    if margin is MarginType.UNKNOWN and scope.venue_id is VenueId.BINANCE:\n' + metadata("ValueError", model=True, level=8) + '        if margin_model_of(scope.segment) is MarginModel.BINANCE_USDM:\n            margin, leverage = same_read_position_config(c.read, row)\n',
)])
recon_path = HERE / "candidate/src/trader_domain/recon_model.py"
recon_raw = recon_path.read_text(encoding="utf-8")
recon_raw = recon_raw.replace("from trader_domain.venues import _NATIVE_SEGMENT_SUPPLIER, _native_segment_operations", "from trader_domain.venues import MarginModel, _NATIVE_SEGMENT_SUPPLIER, _native_segment_operations", 1)
assert "MarginModel," in recon_raw or ", MarginModel" in recon_raw
recon_path.write_text(recon_raw, encoding="utf-8", newline="")
edits["src/trader_domain/recon_model.py"]["candidate_sha256"] = hashlib.sha256(recon_path.read_bytes()).hexdigest()
for row in edits.values():
    row["status"] = "WIP_STATIC_CLOSED_SUPPLIER_CONTROLS_PENDING"
(HERE / "CONSUMER_EDITS_WIP.json").write_text(json.dumps(edits, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"files": len(edits), "status": "CONCRETE_CACHE_SOURCE_WIP", "public_function_and_class_lexical_sites_retained": True, "runtime": "UNRUN"}, ensure_ascii=True))
