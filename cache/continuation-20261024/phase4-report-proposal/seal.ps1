$ErrorActionPreference = 'Stop'
$taskRoot = 'C:/Users/NSDAA/CRYPTO'
$proposalRoot = "$taskRoot/.cache/continuation-20261024/phase4-report-proposal"
$sourceReport = "$taskRoot/.claude/worktrees/codex-phase4-integration/docs/evidence/phase-4/report.md"
$defaultsPath = "$taskRoot/.claude/worktrees/codex-phase4-integration/config/settings/defaults.export.toml"
function Get-Pin([string] $relative) {
    $absolute = Join-Path $taskRoot $relative
    if (-not (Test-Path -LiteralPath $absolute -PathType Leaf)) { throw "Missing exact evidence: $relative" }
    return @{ path = $relative; sha256 = (Get-FileHash -LiteralPath $absolute -Algorithm SHA256).Hash.ToLowerInvariant() }
}
function Read-Section([string] $path) {
    $text = (Get-Content -Raw -LiteralPath $path).Replace("`r`n", "`n")
    $found = [regex]::Match($text, '(?ms)^## Limit label and shipped values\n.*?(?=^## )')
    if (-not $found.Success) { throw 'Missing original limit section' }
    return $found.Value.TrimEnd()
}
$draft = "$proposalRoot/report.md"
if ((Read-Section $sourceReport) -cne (Read-Section $draft)) { throw 'Existing limit label/table/family paragraph changed' }
$evidence = @{
    first991 = Get-Pin '.cache/continuation-20261024/h4-execution/acceptance/first991.json'
    indep02_pack = Get-Pin '.cache/continuation-20261024/h4-execution/bundles/INDEP02-NATIVE-MAPPING-V2/bundle.json'
    guard174 = Get-Pin '.cache/continuation-20261024/linux-archives/P4-GUARD-REPAIRED-V2/source/.cache/linux-gate/P4-GUARD-REPAIRED-NATIVE/run-0001/summary.json'
    kr12_native84 = Get-Pin '.cache/continuation-20261024/linux-archives/KR12-FOCUSED-0691ca070/source/.cache/linux-gate/KR12-FOCUSED-NATIVE/run-0001/summary.json'
    kr12_source = Get-Pin '.cache/continuation-20261024/linux-archives/KR12-FOCUSED-0691ca070/manifest.json'
    kr12_14 = Get-Pin '.cache/continuation-20261024/h4-execution/packs/kr12-14-0691/root-frozen-review-proposal.json'
    kr12_review = Get-Pin '.cache/continuation-20261024/h4-execution/packs/kr12-14-0691/mv14-source-review.json'
    r12_repair = Get-Pin '.cache/continuation-20261024/r12-public-repair/final/verification.json'
    r12_source = Get-Pin '.cache/continuation-20261024/linux-archives/P4-R12-PUBLIC-REPAIRED/manifest.json'
    public_limits = Get-Pin '.cache/continuation-20261024/r12-public-smoke/runs/limits/result.json'
    public_check_original = Get-Pin '.cache/continuation-20261024/r12-public-smoke/runs/check/result.json'
    public_diagnostic = Get-Pin '.cache/continuation-20261024/r12-public-smoke/diagnostic/actual/result.json'
    historical_thorough3 = Get-Pin '.cache/continuation-20261024/linux-archives/R14-PROPERTY-DOMAINS/source/.cache/linux-gate/R14-PROPERTY-DOMAINS-THOROUGH3/run-0001/summary.json'
    historical_thorough3_statistics = Get-Pin '.cache/continuation-20261024/linux-archives/R14-PROPERTY-DOMAINS/source/.cache/linux-gate/R14-PROPERTY-DOMAINS-THOROUGH3/run-0001/pytest-B.log'
    phase4_plan = Get-Pin '.cache/p4-design/PLAN.md'
    kr12_plan = Get-Pin '.cache/kr-design/PLAN.md'
}
$claims = @(
    @{ id='phase4_formal_closure'; state='OPEN'; value=$false; result=$null; required='Final integrated source, exit evidence and closure record; scoped counts do not imply phase acceptance' },
    @{ id='limit_label_table'; state='PRESERVED_EXACT'; value=$true; evidence='Existing full section is identical after newline normalization; defaults file pinned'; current_source_binding=$true },
    @{ id='guard174'; state='VERIFIED_BOUNDED'; passed=174; failures=0; skips=0; evidence='guard174'; final_integrated_tree_applicability='PENDING_IMPACT_REVIEW'; future_live_publisher_claim=$false },
    @{ id='indep02_actual'; state='VERIFIED_BOUNDED'; evidence=@('first991','indep02_pack'); claim='Two HUMAN ceiling omissions emit q15; unchanged FakeGuard catches designated per-trade assertion; baseline/restored positive'; extra_own20_credit=0; current_integrated_tree_applicability='PENDING_IMPACT_REVIEW' },
    @{ id='h4_first991'; state='ACCEPTED_ON_NAMED_SNAPSHOTS'; distinct_payloads=991; evidence='first991'; final_h4_acceptance=$false; blanket_current_tree_reuse=$false },
    @{ id='kr12_native84'; state='VERIFIED_FOCUSED'; passed=84; failures=0; skips=0; deselected=0; files_unchanged=1260; head='0691ca07073a2114187176a2ccfba76153e4f2e1'; evidence=@('kr12_native84','kr12_source'); full_gate=$false },
    @{ id='kr12_original14'; state='SOURCE_REVIEW_CLOSED_NATIVE_PENDING'; obligations=14; fresh_native_kill_credit=0; evidence=@('kr12_14','kr12_review'); native_result=$null; root_acceptance=$null },
    @{ id='r12_original299'; state='RETAINED_HISTORICAL_UNION'; distinct_passes=299; replaces_new_repair_proof=$false; evidence='Existing report/r12-check source-indexed union; never added again as fresh cases' },
    @{ id='r12_boundary_baseline'; state='ACTUAL_RED_RETAINED'; passed=2; assertion_failures=7; infrastructure_credit=0; head='4e6a59ac6'; evidence='r12_repair' },
    @{ id='r12_boundary_repair13'; state='PENDING_NATIVE'; expected_selected=13; actual_passed=$null; actual_failed=$null; actual_skipped=$null; head='709822d407da57fb85cb2c743109b6d99e068f94'; evidence=@('r12_source','r12_repair'); acceptance=$null },
    @{ id='public_limits_actual'; state='ACTUAL_EXIT0'; evidence='public_limits'; network_weight_inferred=$null; network_budget_instantiated=$false; weight_zero_claim=$false; comment='Local limits route has no native network budget; not a check-weight measurement' },
    @{ id='public_check_original'; state='ACTUAL_EXIT4_NO_VERDICT'; evidence='public_check_original'; cause='ValueError remains original observation'; weight='UNKNOWN'; accepted_smoke=$false },
    @{ id='public_diagnostic'; state='SEPARATE_ACTUAL_MARKET_REST_ERROR'; evidence='public_diagnostic'; explains_original_value_error=$false; accepted_smoke=$false },
    @{ id='public_check_current'; state='PENDING_POST_REPAIR'; source_head=$null; actual_exit=$null; verdict=$null; native_budget_metric=$null; metric_scope=$null; cumulative_weight_lt40=$null; accepted_result=$null },
    @{ id='production_observations'; state='OPEN_GAPS'; missing=@('rolling 24h quote volume','last trade price','independent predicted/last-settled funding pair'); positive_fixtures_prove_production=$false },
    @{ id='historical_property_evidence'; state='RETAINED_SOURCE_BOUNDED'; evidence=@('historical_thorough3','historical_thorough3_statistics'); current_all_property_10000_claim=$false; final_tree_impact='PENDING'; includes_new_kr12_properties=$false },
    @{ id='final_v_gate1'; state='PENDING'; source_head=$null; result=$null; raw_sha256=$null },
    @{ id='final_v_gate2_same_tree'; state='PENDING'; source_head=$null; same_tree_as_gate1=$null; result=$null; raw_sha256=$null },
    @{ id='final_v_arm64'; state='PENDING_CURRENT_TREE'; source_head=$null; result=$null; evidence=$null },
    @{ id='final_thorough_all_properties'; state='PENDING_CURRENT_TREE'; source_head=$null; examples_per_property=$null; required=10000; includes_kr12_four_appends=$null; raw_statistics_sha256=$null },
    @{ id='final_invariants'; state='PENDING_CURRENT_EVIDENCE'; required=@('INV-02','INV-05','INV-06','INV-17','GUARD-FENCE'); result=$null },
    @{ id='scope_and_report'; state='PENDING_FINAL_SOURCE'; required=@('No order/cancel/leverage/margin write path added by public diagnostic','No undocumented signed endpoint or trade grant','Account for authorized MV/KR grant amendments','Report/source consistency and clean status'); result=$null },
    @{ id='property_cases_exit_api'; state='BOOLEAN_EVIDENCE_CONTRACT'; numeric_requirement=10000; result_type='bool'; integer_10000_is_accepted_result=$false; actual_result=$null },
    @{ id='phase5_handoff'; state='DESCRIBED_NOT_ACCEPTED'; interfaces=@('H5-01','H5-02','H5-03','H5-04','H5-05','H5-06','H5-07','H5-08','H5-09','H5-10','H5-11 fallback only','H5-12'); phase5_entry_claim=$false; new_router_deployment_claim=$false; live_acceptance_claim=$false }
)
$record = @{
    schema='phase4-report-claims-v1'; status='CACHE_ONLY_REPLACEMENT_PROPOSAL_NOT_ADOPTED'; checkpoint_utc=(Get-Date).ToUniversalTime().ToString('o')
    target='docs/evidence/phase-4/report.md'; report_sha256=(Get-FileHash -LiteralPath $draft -Algorithm SHA256).Hash.ToLowerInvariant()
    existing_report_sha256=(Get-FileHash -LiteralPath $sourceReport -Algorithm SHA256).Hash.ToLowerInvariant()
    defaults_export_sha256=(Get-FileHash -LiteralPath $defaultsPath -Algorithm SHA256).Hash.ToLowerInvariant()
    limits_section_exact_after_newline_normalization=$true; word_count=[regex]::Matches((Get-Content -Raw -LiteralPath $draft), '\S+').Count
    evidence=$evidence; claims=$claims
    update_rules=@('Fill pending fields only from actual terminal raw evidence and exact source/manifest pins','No truthy numeric property_cases conversion','No addition of aliases/rechecks to unique kill counts','No historical source result relabeled as current whole-gate GREEN','Keep original RED/INFRA and unrelated diagnostics unchanged','Lead must claim/adopt tracked report; this script writes only cache')
    tracked_files_written=0; tests_run=0; project_imports=0
}
$record | ConvertTo-Json -Depth 18 | Set-Content -LiteralPath "$proposalRoot/claims.json" -Encoding utf8NoBOM
@{status=$record.status; report_sha256=$record.report_sha256; claims_sha256=(Get-FileHash -LiteralPath "$proposalRoot/claims.json" -Algorithm SHA256).Hash.ToLowerInvariant(); words=$record.word_count; limit_section_preserved=$true} | ConvertTo-Json -Compress
