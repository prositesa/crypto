/** Closed field/enum metadata generated from the original native learning models.
 * Gate decisions stay with the original producer. No financial values are recomputed. */
import { PayloadRefused, integer, object, exchangeSymbol, MAX_FRAME_BYTES } from "./json";
import type { Json, ObjectValue } from "./json";

interface Rule { ref?: string; values?: readonly Json[]; any?: readonly Rule[]; type?: string; fields?: Readonly<Record<string, Rule>>; required?: readonly string[]; items?: Rule; tuple?: readonly Rule[]; min?: number; max?: number; pattern?: string; decimal?: string; symbol?: boolean; ge?: string; gt?: string; le?: string; lt?: string }

// Native model metadata captured at dce4e15ab4fa77fe66b2e2b0d27f1e49ad4ab7a4.
// Native wire SHA256: ddc5ee85efeb7fce1ef9861bacf89de8c4c6168b622281f91601f5a81d4debc2
const RULES: Readonly<Record<string, Rule>> = {
  "AdaptationSet": {"type":"object","fields":{"schema_version":{"values":[1]},"adapt_set_id":{"type":"string","pattern":"^ads_[0-9A-HJKMNP-TV-Z]{26}$","min":1,"max":160},"release_id":{"type":"string","min":1,"max":160},"parent_ads_id":{"any":[{"type":"string","pattern":"^ads_[0-9A-HJKMNP-TV-Z]{26}$","min":1,"max":160},{"type":"null"}]},"champions":{"type":"array","items":{"ref":"ChampionBinding"}},"challengers":{"type":"array","items":{"ref":"ChallengerBinding"}},"cells":{"type":"array","items":{"ref":"CellBinding"}},"m_exec":{"type":"array","items":{"ref":"ExecBinding"}},"symbol_throttles":{"type":"array","items":{"ref":"SymbolThrottle"}},"brain_weights_ref":{"type":"string","pattern":"^ws_[0-9A-HJKMNP-TV-Z]{26}$","min":1,"max":160},"brain_calibration_ref":{"type":"string","pattern":"^cs_[0-9A-HJKMNP-TV-Z]{26}$","min":1,"max":160},"routing_ref":{"type":"string","min":1,"max":160},"cost_model_version":{"type":"string","min":1,"max":160},"created_utc_ns":{"type":"integer","ge":"0","le":"9223372036854775807"},"change_ids":{"type":"array","items":{"type":"string","pattern":"^chg_[0-9A-HJKMNP-TV-Z]{26}$","min":1,"max":160}}},"required":["schema_version","adapt_set_id","release_id","parent_ads_id","champions","challengers","cells","m_exec","symbol_throttles","brain_weights_ref","brain_calibration_ref","routing_ref","cost_model_version","created_utc_ns","change_ids"]},
  "AdmissionRefusal": {"values":["STEP_NOT_ONE_PARAMETER","STEP_CAP","FREQUENCY_INCREASE","PER_SYMBOL_LOOSEN","LOSS_HOLD","LINEAGE_RETIRED","ROLLBACK_COOLDOWN","EVIDENCE_BEFORE_ROLLBACK","SCOPE_COOLDOWN","DAILY_CAP","LINEAGE_CAP","ACTIVE_LINEAGE_SHARE","PROBATION_SHARE","IN_FLIGHT","STUDY_NOT_PASSED","NO_DISCOVERY","EPISODES_BELOW_FLOOR"]},
  "AdmissionVerdict": {"type":"object","fields":{"candidate_ref":{"type":"string","min":1,"max":160},"policy_hash":{"type":"string","pattern":"^[0-9a-f]{64}$"},"direction":{"values":["LOOSEN","TIGHTEN"]},"admitted":{"type":"boolean"},"refusals":{"type":"array","items":{"ref":"AdmissionRefusal"}},"unknown":{"type":"array","items":{"ref":"AdmissionRefusal"}},"retire_lineage":{"type":"boolean"},"setbacks_in_window":{"type":"integer","ge":"0","le":"9223372036854775807"},"episodes":{"any":[{"type":"string","decimal":"record","ge":"0"},{"type":"null"}]},"episode_floor":{"any":[{"type":"integer","ge":"1","le":"9223372036854775807"},{"type":"null"}]}},"required":["candidate_ref","policy_hash","direction","admitted","refusals","unknown","retire_lineage","setbacks_in_window","episodes","episode_floor"]},
  "CellBinding": {"type":"object","fields":{"cell":{"ref":"CellKey"},"state":{"ref":"RuleState"},"m_state":{"type":"string","decimal":"raw","ge":"0","le":"1"},"m_regime":{"type":"string","decimal":"raw","ge":"0","le":"1"}},"required":["cell","state","m_state","m_regime"]},
  "CellKey": {"type":"object","fields":{"lineage_id":{"type":"string","min":1,"max":160},"family":{"ref":"ContractFamily"},"regime_bucket":{"any":[{"ref":"RegimeBucket"},{"values":["UNKNOWN"]}]}},"required":["lineage_id","family","regime_bucket"]},
  "ChallengerBinding": {"type":"object","fields":{"lineage_id":{"type":"string","min":1,"max":160},"rule_version_ids":{"type":"array","items":{"type":"string","pattern":"^rv_[0-9A-HJKMNP-TV-Z]{26}$","min":1,"max":160},"min":1,"max":8}},"required":["lineage_id","rule_version_ids"]},
  "ChampionBinding": {"type":"object","fields":{"lineage_id":{"type":"string","min":1,"max":160},"rule_version_id":{"type":"string","pattern":"^rv_[0-9A-HJKMNP-TV-Z]{26}$","min":1,"max":160}},"required":["lineage_id","rule_version_id"]},
  "ContractFamily": {"values":["CRYPTO_PERPETUAL","QUARTERLY_DELIVERY","TRADIFI_PERPETUAL","COIN_M_PERPETUAL","COIN_M_DELIVERY","UNKNOWN"]},
  "ExecBinding": {"type":"object","fields":{"family":{"ref":"ContractFamily"},"tercile":{"type":"integer","ge":"1","le":"3"},"m":{"type":"string","decimal":"raw","ge":"0","le":"1"}},"required":["family","tercile","m"]},
  "LearningAdaptEventV2": {"type":"object","fields":{"event_id":{"type":"string","pattern":"^chg_[0-9A-HJKMNP-TV-Z]{26}$","min":1,"max":160},"sequence":{"type":"integer","gt":"0","le":"9223372036854775807"},"kind":{"any":[{"ref":"ChangeKind"},{"values":["GENESIS"]}]},"control":{"ref":"LearningAdaptControlV2"},"operation_id":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]},"manifest_hash":{"any":[{"type":"string","pattern":"^[0-9a-f]{64}$"},{"type":"null"}]},"after_config_version":{"any":[{"type":"integer","gt":"0","le":"9223372036854775807"},{"type":"null"}]},"gate":{"any":[{"ref":"LearningGateRefV2"},{"type":"null"}]},"proposal":{"any":[{"ref":"Proposal"},{"type":"null"}]},"change":{"any":[{"ref":"ChangeRecord"},{"type":"null"}]},"scope":{"any":[{"ref":"AdmissionScope"},{"type":"null"}]},"before_set_id":{"any":[{"type":"string","pattern":"^ads_[0-9A-HJKMNP-TV-Z]{26}$","min":1,"max":160},{"type":"null"}]},"after_set_id":{"any":[{"type":"string","pattern":"^ads_[0-9A-HJKMNP-TV-Z]{26}$","min":1,"max":160},{"type":"null"}]},"command":{"any":[{"ref":"LearningHumanCommandV2"},{"type":"null"}]},"authorization_audit_seq":{"any":[{"type":"integer","gt":"0","le":"9223372036854775807"},{"type":"null"}]},"human_request":{"any":[{"ref":"LearningHumanRequestV2"},{"type":"null"}]}},"required":["event_id","sequence","kind","control"]},
  "LearningAdaptSnapshotV2": {"type":"object","fields":{"manifest":{"any":[{"ref":"AdaptationSet"},{"type":"null"}]},"config_version":{"type":"integer","ge":"0","le":"9223372036854775807"},"event_sequence":{"type":"integer","ge":"0","le":"9223372036854775807"},"event_json":{"any":[{"ref":"LearningAdaptEventV2"},{"type":"null"}]},"rule_versions":{"type":"array","items":{"ref":"RuleVersion"}}},"required":["manifest","config_version","event_sequence","event_json","rule_versions"]},
  "LearningAuditRefV2": {"type":"object","fields":{"sequence":{"type":"integer","gt":"0","le":"9223372036854775807"},"row_hash":{"type":"string","pattern":"^[0-9a-f]{64}$"},"utc_ns":{"type":"integer","ge":"0","le":"9223372036854775807"},"database_name":{"values":["core.db"]}},"required":["sequence","row_hash","utc_ns","database_name"]},
  "LearningEpochBudgetV2": {"type":"object","fields":{"alpha":{"type":"string","decimal":"raw"},"tests":{"type":"integer","ge":"0","le":"9223372036854775807"},"discoveries":{"type":"integer","ge":"0","le":"9223372036854775807"}},"required":["alpha","tests","discoveries"]},
  "LearningEpochV2": {"type":"object","fields":{"lineage_id":{"type":"string","min":1,"max":160},"start_ns":{"type":"integer","ge":"0","le":"9223372036854775807"},"end_ns":{"type":"integer","ge":"0","le":"9223372036854775807"},"budget":{"ref":"LearningEpochBudgetV2"},"pending_run_id":{"any":[{"type":"string","pattern":"^[0-9a-f]{64}$"},{"type":"null"}]}},"required":["lineage_id","start_ns","end_ns","budget","pending_run_id"]},
  "LearningEvidenceRefV2": {"type":"object","fields":{"stage":{"type":"string","min":1,"max":160},"source":{"type":"string","min":1,"max":160},"evidence_sha256":{"type":"string","pattern":"^[0-9a-f]{64}$"},"verdict_sha256":{"type":"string","pattern":"^[0-9a-f]{64}$"},"reason_codes":{"type":"array","items":{"type":"string","min":1,"max":160}}},"required":["stage","source","evidence_sha256","verdict_sha256","reason_codes"]},
  "LearningInputRefV2": {"type":"object","fields":{"input_id":{"type":"string","min":1,"max":160},"source_event_id":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]},"source_sha256":{"any":[{"type":"string","pattern":"^[0-9a-f]{64}$"},{"type":"null"}]},"original_refs":{"any":[{"type":"array","items":{"type":"string","min":1,"max":160}},{"type":"null"}]},"audit":{"ref":"LearningAuditRefV2"}},"required":["input_id","source_event_id","source_sha256","original_refs","audit"]},
  "LearningPageV2": {"type":"object","fields":{"runs":{"type":"array","items":{"ref":"LearningRunV2"},"max":64},"next_cursor":{"any":[{"type":"string","pattern":"^[0-9a-f]{64}$"},{"values":[""]}]},"has_more":{"type":"boolean"},"scanned_count":{"type":"integer","ge":"0","le":"9223372036854775807"},"gate_audit_highwater":{"type":"integer","ge":"0","le":"9223372036854775807"},"captured_core_utc_ns":{"type":"integer","ge":"0","le":"9223372036854775807"},"adaptation_current":{"any":[{"ref":"LearningAdaptSnapshotV2"},{"type":"null"}]},"adaptation_current_pointer_audit":{"any":[{"ref":"LearningAuditRefV2"},{"type":"null"}]},"adaptation_current_control_event_audit":{"any":[{"ref":"LearningAuditRefV2"},{"type":"null"}]},"missing_reasons":{"type":"array","items":{"type":"string","min":1,"max":160}},"source_payload_bytes":{"type":"integer","ge":"0","le":"9223372036854775807"},"row_payload_budget_bytes":{"type":"integer","ge":"0","le":"9223372036854775807"},"page_payload_budget_bytes":{"type":"integer","ge":"0","le":"9223372036854775807"}},"required":["runs","next_cursor","has_more","scanned_count","gate_audit_highwater","captured_core_utc_ns","adaptation_current","adaptation_current_pointer_audit","adaptation_current_control_event_audit","missing_reasons","source_payload_bytes","row_payload_budget_bytes","page_payload_budget_bytes"]},
  "LearningPendingActionV2": {"type":"object","fields":{"input_id":{"type":"string","min":1,"max":160},"source_event_id":{"type":"string","min":1,"max":160},"source_sha256":{"type":"string","pattern":"^[0-9a-f]{64}$"},"recorded_ns":{"type":"integer","ge":"0","le":"9223372036854775807"},"decision":{"ref":"RollbackDecision"}},"required":["input_id","source_event_id","source_sha256","recorded_ns","decision"]},
  "LearningQueryV2": {"type":"object","fields":{"after_run_id":{"any":[{"type":"string","pattern":"^[0-9a-f]{64}$"},{"values":[""]}]},"gate_audit_highwater":{"any":[{"type":"integer","ge":"0","le":"9223372036854775807"},{"type":"null"}]},"limit":{"type":"integer","ge":"1","le":"64"}},"required":["after_run_id","gate_audit_highwater","limit"]},
  "LearningRunV2": {"type":"object","fields":{"run_id":{"type":"string","pattern":"^[0-9a-f]{64}$"},"revision":{"type":"integer","gt":"0","le":"9223372036854775807"},"proposal_id":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]},"lineage_id":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]},"variant_ref":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]},"stage":{"any":[{"ref":"Stage"},{"type":"string","min":1,"max":160},{"type":"null"}]},"status":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]},"before_sha256":{"any":[{"type":"string","pattern":"^[0-9a-f]{64}$"},{"type":"null"}]},"stage_state":{"any":[{"ref":"StageState"},{"type":"null"}]},"audit":{"ref":"LearningAuditRefV2"},"preregistration":{"any":[{"ref":"PreRegistration"},{"type":"null"}]},"prereg_sha256":{"any":[{"type":"string","pattern":"^[0-9a-f]{64}$"},{"type":"null"}]},"policy_sha256":{"any":[{"type":"string","pattern":"^[0-9a-f]{64}$"},{"type":"null"}]},"entry_sha256":{"any":[{"type":"string","pattern":"^[0-9a-f]{64}$"},{"type":"null"}]},"operation_id":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]},"result_sha256":{"any":[{"type":"string","pattern":"^[0-9a-f]{64}$"},{"type":"null"}]},"input_refs":{"type":"array","items":{"ref":"LearningInputRefV2"}},"evidence_refs":{"any":[{"type":"array","items":{"ref":"LearningEvidenceRefV2"}},{"type":"null"}]},"epoch":{"any":[{"ref":"LearningEpochV2"},{"type":"null"}]},"epoch_key":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]},"epoch_revision":{"any":[{"type":"integer","gt":"0","le":"9223372036854775807"},{"type":"null"}]},"epoch_audit":{"any":[{"ref":"LearningAuditRefV2"},{"type":"null"}]},"window_close_ns":{"any":[{"type":"integer","ge":"0","le":"9223372036854775807"},{"type":"null"}]},"pending_actions":{"any":[{"type":"array","items":{"ref":"LearningPendingActionV2"}},{"type":"null"}]},"probation":{"any":[{"ref":"ProbationVerdict"},{"type":"null"}]},"rollback":{"any":[{"ref":"RollbackDecision"},{"type":"null"}]},"admission":{"any":[{"ref":"AdmissionVerdict"},{"type":"null"}]},"original_reason_codes":{"type":"array","items":{"type":"string","min":1,"max":160}},"missing_reasons":{"type":"array","items":{"type":"string","min":1,"max":160}},"autopsy_ref":{"type":"null"},"autopsy_reason":{"values":["EXACT_AUTOPSY_JOIN_UNAVAILABLE"]}},"required":["run_id","revision","proposal_id","lineage_id","variant_ref","stage","status","before_sha256","stage_state","audit","preregistration","prereg_sha256","policy_sha256","entry_sha256","operation_id","result_sha256","input_refs","evidence_refs","epoch","epoch_key","epoch_revision","epoch_audit","window_close_ns","pending_actions","probation","rollback","admission","original_reason_codes","missing_reasons","autopsy_ref","autopsy_reason"]},
  "PairingKey": {"type":"object","fields":{"kind":{"values":["STUDY","EPISODE_SLOT"]},"ref":{"type":"string","min":1,"max":160}},"required":["kind","ref"]},
  "ParamChange": {"type":"object","fields":{"kind":{"values":["PARAM"]},"rule_version_id":{"type":"string","pattern":"^rv_[0-9A-HJKMNP-TV-Z]{26}$","min":1,"max":160},"new_rule_version_id":{"type":"string","pattern":"^rv_[0-9A-HJKMNP-TV-Z]{26}$","min":1,"max":160},"new_version_label":{"type":"string","pattern":"^v[0-9]+\\.[0-9]+(?:\\.[0-9]+)?$","min":1,"max":160},"name":{"type":"string","min":1,"max":160},"old":{"type":"string","decimal":"raw"},"new":{"type":"string","decimal":"raw"},"predicted_frequency_before":{"any":[{"type":"string","decimal":"raw","gt":"0"},{"type":"null"}]},"predicted_frequency_after":{"any":[{"type":"string","decimal":"raw","ge":"0"},{"type":"null"}]}},"required":["kind","rule_version_id","new_rule_version_id","new_version_label","name","old","new","predicted_frequency_before","predicted_frequency_after"]},
  "ParamValue": {"type":"object","fields":{"name":{"type":"string","min":1,"max":160},"value":{"type":"string","decimal":"raw"}},"required":["name","value"]},
  "PreRegistration": {"type":"object","fields":{"schema_version":{"values":[1]},"lineage_id":{"type":"string","min":1,"max":160},"scope":{"any":[{"ref":"ParamChange"},{"ref":"CellKey"}]},"before":{"type":"string","decimal":"raw"},"after":{"type":"string","decimal":"raw"},"policy_hash":{"type":"string","pattern":"^[0-9a-f]{64}$"},"proposer":{"ref":"Proposer"},"variants":{"type":"array","items":{"type":"string","min":1,"max":160},"min":1,"max":4},"pairing_key":{"ref":"PairingKey"},"book":{"values":["PAPER","LIVE"]},"registered_ns":{"type":"integer","ge":"0","le":"9223372036854775807"},"window_open_ns":{"type":"integer","ge":"0","le":"9223372036854775807"}},"required":["schema_version","lineage_id","scope","before","after","policy_hash","proposer","variants","pairing_key","book","registered_ns","window_open_ns"]},
  "ProbationRefusal": {"values":["TRADES_BELOW_FLOOR","DAYS_BELOW_FLOOR","ALARM_RAISED"]},
  "ProbationVerdict": {"type":"object","fields":{"stage":{"values":["S3"]},"prereg_hash":{"type":"string","pattern":"^[0-9a-f]{64}$"},"variant_ref":{"type":"string","min":1,"max":160},"policy_hash":{"type":"string","pattern":"^[0-9a-f]{64}$"},"passed":{"type":"boolean"},"refusals":{"type":"array","items":{"ref":"ProbationRefusal"}},"m_state":{"type":"string","decimal":"raw","ge":"0","le":"1"},"book_trades":{"type":"integer","ge":"0","le":"9223372036854775807"},"elapsed_ns":{"type":"integer","ge":"0","le":"9223372036854775807"},"alarms":{"any":[{"type":"integer","ge":"0","le":"9223372036854775807"},{"type":"null"}]},"start_ns":{"type":"integer","ge":"0","le":"9223372036854775807"},"end_ns":{"type":"integer","ge":"0","le":"9223372036854775807"}},"required":["stage","prereg_hash","variant_ref","policy_hash","passed","refusals","m_state","book_trades","elapsed_ns","alarms","start_ns","end_ns"]},
  "Proposer": {"type":"object","fields":{"kind":{"values":["CODE","AI","HUMAN"]},"provider":{"any":[{"ref":"ProviderId"},{"type":"null"}]},"model":{"any":[{"type":"string","pattern":"^[\\x21-\\x7e]{1,128}$"},{"type":"null"}]},"cli_version":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]},"episode_ref":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]},"actor_ref":{"type":"string","min":1,"max":160}},"required":["kind","provider","model","cli_version","episode_ref","actor_ref"]},
  "ProviderId": {"values":["claude_cli","codex_cli","agy_cli","ollama","anthropic_api","openai_api","gemini_api","grok_cli","copilot_cli","kimi_cli","vibe_cli"]},
  "ReasonCode": {"values":["DECAY_THROTTLE","DECAY_OFF","FAST_BREAK_OFF","RECOVERY_PROBATION","PROBATION_PASSED","PARAM_STEP_PROMOTED","ROLLBACK_PAIRED","ROLLBACK_CUSUM","ROLLBACK_INCIDENT","ROLLBACK_TRIP","ROLLBACK_RUNAWAY","REGIME_DOWN","REGIME_UP","EXEC_THROTTLE","SYMBOL_THROTTLE","COST_MODEL_RAISE","COST_MODEL_LOWER","WEIGHT_SNAPSHOT","WEIGHT_SKILL_ALARM","CALIBRATION_MAP","ROUTING_REORDER","DEBATE_LOWERED","STRATEGY_PROMOTED","STRATEGY_DEMOTED","STRATEGY_RETIRED","USER_FREEZE","USER_UNFREEZE","USER_UNDO","USER_RESTORE","USER_PIN","SAFE_HOLD"]},
  "RegimeBucket": {"values":["UP_HIGH","UP_NORMAL","RANGE_HIGH","RANGE_NORMAL","DOWN_HIGH","DOWN_NORMAL"]},
  "RollbackAction": {"values":["NONE","PAUSE_CLOCK","THROTTLE","ROLLBACK","OFF","REVERT"]},
  "RollbackDecision": {"type":"object","fields":{"change_ref":{"type":"string"},"policy_hash":{"type":"string"},"rows":{"type":"array","items":{"ref":"TriggerRow"}},"component_action":{"ref":"RollbackAction"},"rollback_refs":{"type":"array","items":{"type":"string"}},"revert_refs":{"type":"array","items":{"type":"string"}},"pause_clock":{"type":"boolean"},"raise_cost_model":{"type":"boolean"},"missing":{"type":"array","items":{"ref":"RollbackTrigger"}},"suspended":{"type":"array","items":{"ref":"RollbackTrigger"}}},"required":["change_ref","policy_hash","rows","component_action","rollback_refs","revert_refs","pause_clock","raise_cost_model","missing","suspended"]},
  "RollbackScope": {"values":["NONE","COMPONENT","EXECUTION_CHANGES","SCOPE_PROBATION_LOOSENS","ALL_PROBATION_LOOSENS","PROBATION_CLOCK"]},
  "RollbackTrigger": {"values":["RB1","RB2","RB3","RB4","RB5","RB6","RB7","RB8","RB9","RB10"]},
  "RuleState": {"values":["ACTIVE","THROTTLED","OFF","PROBATION","RETIRED"]},
  "RuleVersion": {"type":"object","fields":{"rule_version_id":{"type":"string","pattern":"^rv_[0-9A-HJKMNP-TV-Z]{26}$","min":1,"max":160},"version_label":{"type":"string","pattern":"^v[0-9]+\\.[0-9]+(?:\\.[0-9]+)?$","min":1,"max":160},"release_id":{"type":"string","min":1,"max":160},"lineage_id":{"type":"string","min":1,"max":160},"parent_rule_version_id":{"any":[{"type":"string","pattern":"^rv_[0-9A-HJKMNP-TV-Z]{26}$","min":1,"max":160},{"type":"null"}]},"change_class":{"values":["MAJOR","MINOR"]},"params":{"type":"array","items":{"ref":"ParamValue"}},"spec_hash":{"type":"string","pattern":"^[0-9a-f]{64}$"},"objective_ref":{"type":"string","min":1,"max":160},"setup_ref":{"type":"string","min":1,"max":160},"universe_ref":{"type":"string","min":1,"max":160},"hypothesis_ref":{"type":"string","min":1,"max":160},"risk_plan_ref":{"type":"string","min":1,"max":160},"invalidation_ref":{"type":"string","min":1,"max":160},"created_utc_ns":{"type":"integer","ge":"0","le":"9223372036854775807"},"evidence_refs":{"type":"array","items":{"type":"string","min":1,"max":160}},"change_reason":{"ref":"ReasonCode"},"change_refs":{"type":"array","items":{"type":"string","min":1,"max":160}},"created_by_ref":{"type":"string","min":1,"max":160},"results":{"ref":"VersionResults"},"risk_characteristics_ref":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]},"supported_regimes":{"type":"array","items":{"ref":"RegimeBucket"}},"known_weakness_refs":{"type":"array","items":{"type":"string","min":1,"max":160}},"stage_record_refs":{"type":"array","items":{"type":"string","min":1,"max":160}}},"required":["rule_version_id","version_label","release_id","lineage_id","parent_rule_version_id","change_class","params","spec_hash","objective_ref","setup_ref","universe_ref","hypothesis_ref","risk_plan_ref","invalidation_ref","created_utc_ns","evidence_refs","change_reason","change_refs","created_by_ref","results","risk_characteristics_ref","supported_regimes","known_weakness_refs","stage_record_refs"]},
  "Stage": {"values":["S0","S1","S2","S3","S4"]},
  "StageState": {"type":"object","fields":{"prereg_hash":{"type":"string","pattern":"^[0-9a-f]{64}$"},"policy_hash":{"type":"string","pattern":"^[0-9a-f]{64}$"},"variant_ref":{"type":"string","min":1,"max":160},"stage":{"ref":"Stage"},"m_state":{"any":[{"type":"string","decimal":"raw","ge":"0","le":"1"},{"type":"null"}]},"entered_ns":{"type":"integer","ge":"0","le":"9223372036854775807"},"window_end_ns":{"any":[{"type":"integer","ge":"0","le":"9223372036854775807"},{"type":"null"}]},"evidence_digests":{"type":"array","items":{"type":"string","pattern":"^[0-9a-f]{64}$"}}},"required":["prereg_hash","policy_hash","variant_ref","stage","m_state","entered_ns","window_end_ns","evidence_digests"]},
  "SymbolThrottle": {"type":"object","fields":{"symbol":{"type":"string","symbol":true},"m":{"type":"string","decimal":"raw","ge":"0","le":"1"},"until_ns":{"type":"integer","ge":"0","le":"9223372036854775807"}},"required":["symbol","m","until_ns"]},
  "TriggerRow": {"type":"object","fields":{"trigger":{"ref":"RollbackTrigger"},"status":{"ref":"TriggerStatus"},"action":{"ref":"RollbackAction"},"scope":{"ref":"RollbackScope"},"measured":{"type":"array","items":{"type":"array","tuple":[{"type":"string"},{"any":[{"type":"string","decimal":"plain"},{"type":"null"}]}],"min":2,"max":2}}},"required":["trigger","status","action","scope","measured"]},
  "TriggerStatus": {"values":["FIRED","CLEAR","MISSING","NOT_APPLICABLE","SUSPENDED"]},
  "VersionResults": {"type":"object","fields":{"backtest_result_ref":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]},"out_of_sample_result_ref":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]},"paper_result_ref":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]},"shadow_result_ref":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]},"live_result_ref":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]}},"required":["backtest_result_ref","out_of_sample_result_ref","paper_result_ref","shadow_result_ref","live_result_ref"]},
  "AdmissionScope": {"type":"object","fields":{"lineage_id":{"type":"string","min":1,"max":160},"family":{"any":[{"ref":"ContractFamily"},{"type":"null"}]},"regime_bucket":{"any":[{"ref":"RegimeBucket"},{"type":"null"}]}},"required":["lineage_id","family","regime_bucket"]},
  "CellChange": {"type":"object","fields":{"kind":{"values":["CELL"]},"cell":{"ref":"CellKey"},"field":{"values":["STATE","REGIME"]},"old":{"type":"string","decimal":"raw","ge":"0","le":"1"},"new":{"type":"string","decimal":"raw","ge":"0","le":"1"},"old_state":{"any":[{"ref":"RuleState"},{"type":"null"}]},"new_state":{"any":[{"ref":"RuleState"},{"type":"null"}]}},"required":["kind","cell","field","old","new","old_state","new_state"]},
  "ChangeKind": {"values":["PROPOSE","STAGE_ENTER","STAGE_PASS","STAGE_FAIL","EFFECT","THROTTLE","OFF","RECOVER","ROLLBACK","DEMOTE","RETIRE","UNDO","RESTORE","FREEZE","UNFREEZE","SAFE_HOLD","SAFE_CLEAR","PIN","UNPIN","EXPIRE"]},
  "ChangePayload": {"any":[{"ref":"ParamChange"},{"ref":"CellChange"},{"ref":"ExecChange"},{"ref":"SymbolChange"},{"ref":"RefChange"}]},
  "ChangeRecord": {"type":"object","fields":{"change_id":{"type":"string","pattern":"^chg_[0-9A-HJKMNP-TV-Z]{26}$","min":1,"max":160},"release_id":{"type":"string","min":1,"max":160},"proposal_id":{"type":"string","pattern":"^prp_[0-9A-HJKMNP-TV-Z]{26}$","min":1,"max":160},"kind":{"ref":"ChangeKind"},"layer":{"ref":"LearnLayer"},"scope":{"ref":"ChangePayload"},"direction":{"ref":"Direction"},"before_hash":{"type":"string","pattern":"^[0-9a-f]{64}$"},"after_hash":{"type":"string","pattern":"^[0-9a-f]{64}$"},"reason_code":{"ref":"ReasonCode"},"evidence":{"ref":"EvidenceSnapshot"},"stage":{"values":["CANDIDATE"]},"proposer":{"ref":"Proposer"},"approver_ref":{"type":"string","min":1,"max":160},"effect_ns":{"type":"integer","ge":"0","le":"9223372036854775807"},"cooldown_until_ns":{"type":"integer","ge":"0","le":"9223372036854775807"},"probation_until_ns":{"type":"integer","ge":"0","le":"9223372036854775807"},"armed_trigger_refs":{"type":"array","items":{"type":"string","min":1,"max":160}},"freeze":{"ref":"FreezeMode"},"policy_hash":{"type":"string","pattern":"^[0-9a-f]{64}$"},"gate_verdict_ref":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]},"human_confirmation_ref":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]}},"required":["change_id","release_id","proposal_id","kind","layer","scope","direction","before_hash","after_hash","reason_code","evidence","stage","proposer","approver_ref","effect_ns","cooldown_until_ns","probation_until_ns","armed_trigger_refs","freeze","policy_hash","gate_verdict_ref","human_confirmation_ref"]},
  "Direction": {"values":["TIGHTEN","LOOSEN","NEUTRAL","MIXED"]},
  "EvidenceSnapshot": {"type":"object","fields":{"snapshot_id":{"type":"string","pattern":"^evs_[0-9A-HJKMNP-TV-Z]{26}$","min":1,"max":160},"release_id":{"type":"string","min":1,"max":160},"n":{"type":"integer","ge":"0","le":"9223372036854775807"},"n_eff":{"any":[{"type":"string","decimal":"record","ge":"0"},{"type":"null"}]},"statistic":{"any":[{"type":"string","decimal":"record"},{"type":"null"}]},"threshold":{"any":[{"type":"string","decimal":"record"},{"type":"null"}]},"e_value":{"any":[{"type":"string","decimal":"record","ge":"0"},{"type":"null"}]},"alpha_j":{"any":[{"type":"string","decimal":"raw","ge":"0","le":"1"},{"type":"null"}]},"j":{"any":[{"type":"integer","ge":"0","le":"9223372036854775807"},{"type":"null"}]},"cs_lower":{"any":[{"type":"string","decimal":"record"},{"type":"null"}]},"cs_upper":{"any":[{"type":"string","decimal":"record"},{"type":"null"}]},"concentration_report_ref":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]},"excluded_counts":{"type":"array","items":{"type":"array","tuple":[{"type":"string","min":1,"max":160},{"type":"integer","ge":"0","le":"9223372036854775807"}],"min":2,"max":2}},"window_start_ns":{"type":"integer","ge":"0","le":"9223372036854775807"},"window_end_ns":{"type":"integer","ge":"0","le":"9223372036854775807"}},"required":["snapshot_id","release_id","n","n_eff","statistic","threshold","e_value","alpha_j","j","cs_lower","cs_upper","concentration_report_ref","excluded_counts","window_start_ns","window_end_ns"]},
  "ExecChange": {"type":"object","fields":{"kind":{"values":["EXEC"]},"family":{"ref":"ContractFamily"},"tercile":{"type":"integer","ge":"1","le":"3"},"old":{"type":"string","decimal":"raw","ge":"0","le":"1"},"new":{"type":"string","decimal":"raw","ge":"0","le":"1"}},"required":["kind","family","tercile","old","new"]},
  "FreezeMode": {"values":["OFF","HOLD","FULL","REVERT_TO_BASELINE"]},
  "LearnLayer": {"values":["BRAIN_WEIGHT","BRAIN_CALIBRATION","ROUTING","RULE_PARAM","RULE_STATE","REGIME_PREFERENCE","SYMBOL_THROTTLE","COST_MODEL","STRATEGY_VERSION","WORKING_LIMITS","CHARTER_ADDITIONS","STRATEGY_AUTHORING"]},
  "LearningAdaptControlV2": {"type":"object","fields":{"freeze":{"any":[{"ref":"FreezeMode"},{"type":"null"}]},"baseline_set_id":{"any":[{"type":"string","pattern":"^ads_[0-9A-HJKMNP-TV-Z]{26}$","min":1,"max":160},{"type":"null"}]},"safe_holds":{"type":"array","items":{"type":"string","min":1,"max":160}},"pins":{"type":"array","items":{"ref":"LearningHumanPinV2"}}},"required":["freeze","baseline_set_id","safe_holds","pins"]},
  "LearningAdaptEventBodyV2": {"type":"object","fields":{"event_id":{"type":"string","pattern":"^chg_[0-9A-HJKMNP-TV-Z]{26}$","min":1,"max":160},"sequence":{"type":"integer","gt":"0","le":"9223372036854775807"},"kind":{"any":[{"ref":"ChangeKind"},{"values":["GENESIS"]}]},"control":{"ref":"LearningAdaptControlV2"},"operation_id":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]},"manifest_hash":{"any":[{"type":"string","pattern":"^[0-9a-f]{64}$"},{"type":"null"}]},"after_config_version":{"any":[{"type":"integer","gt":"0","le":"9223372036854775807"},{"type":"null"}]},"gate":{"any":[{"ref":"LearningGateRefV2"},{"type":"null"}]},"proposal":{"any":[{"ref":"Proposal"},{"type":"null"}]},"change":{"any":[{"ref":"ChangeRecord"},{"type":"null"}]},"scope":{"any":[{"ref":"AdmissionScope"},{"type":"null"}]},"before_set_id":{"any":[{"type":"string","pattern":"^ads_[0-9A-HJKMNP-TV-Z]{26}$","min":1,"max":160},{"type":"null"}]},"after_set_id":{"any":[{"type":"string","pattern":"^ads_[0-9A-HJKMNP-TV-Z]{26}$","min":1,"max":160},{"type":"null"}]},"command":{"any":[{"ref":"LearningHumanCommandV2"},{"type":"null"}]}},"required":["event_id","sequence","kind","control"]},
  "LearningGateRefV2": {"type":"object","fields":{"run_id":{"type":"string","pattern":"^[0-9a-f]{64}$"},"revision":{"type":"integer","gt":"0","le":"9223372036854775807"},"state_hash":{"type":"string","pattern":"^[0-9a-f]{64}$"}},"required":["run_id","revision","state_hash"]},
  "LearningHumanCommandV2": {"type":"object","fields":{"command_id":{"type":"string","min":1,"max":160},"rationale":{"type":"string","min":1},"target_set_id":{"any":[{"type":"string","pattern":"^ads_[0-9A-HJKMNP-TV-Z]{26}$","min":1,"max":160},{"type":"null"}]},"confirmation_ref":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]},"change_ref":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]}},"required":["command_id","rationale","target_set_id","confirmation_ref","change_ref"]},
  "LearningHumanPinV2": {"type":"object","fields":{"scope":{"ref":"AdmissionScope"},"until_ns":{"type":"integer","ge":"0","le":"9223372036854775807"}},"required":["scope","until_ns"]},
  "LearningHumanRequestV2": {"type":"object","fields":{"event":{"ref":"LearningAdaptEventBodyV2"},"target_set_id":{"any":[{"type":"string","pattern":"^ads_[0-9A-HJKMNP-TV-Z]{26}$","min":1,"max":160},{"type":"null"}]}},"required":["event","target_set_id"]},
  "Proposal": {"type":"object","fields":{"proposal_id":{"type":"string","pattern":"^prp_[0-9A-HJKMNP-TV-Z]{26}$","min":1,"max":160},"release_id":{"type":"string","min":1,"max":160},"before_hash":{"type":"string","pattern":"^[0-9a-f]{64}$"},"layer":{"ref":"LearnLayer"},"payload":{"ref":"ChangePayload"},"declared_direction":{"ref":"Direction"},"kind":{"ref":"ChangeKind"},"reason_code":{"ref":"ReasonCode"},"evidence":{"ref":"EvidenceSnapshot"},"proposer":{"ref":"Proposer"},"gate_verdict_ref":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]},"human_confirmation_ref":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]},"approver_ref":{"type":"string","min":1,"max":160},"effect_ns":{"type":"integer","ge":"0","le":"9223372036854775807"},"cooldown_until_ns":{"type":"integer","ge":"0","le":"9223372036854775807"},"probation_until_ns":{"type":"integer","ge":"0","le":"9223372036854775807"},"armed_trigger_refs":{"type":"array","items":{"type":"string","min":1,"max":160}},"freeze":{"any":[{"ref":"FreezeMode"},{"type":"null"}]},"policy_hash":{"type":"string","pattern":"^[0-9a-f]{64}$"}},"required":["proposal_id","release_id","before_hash","layer","payload","declared_direction","kind","reason_code","evidence","proposer","gate_verdict_ref","human_confirmation_ref","approver_ref","effect_ns","cooldown_until_ns","probation_until_ns","armed_trigger_refs","freeze","policy_hash"]},
  "RefChange": {"type":"object","fields":{"kind":{"values":["REF"]},"slot":{"values":["WEIGHTS","CALIBRATION","ROUTING","COST","CHAMPION"]},"lineage_id":{"any":[{"type":"string","min":1,"max":160},{"type":"null"}]},"old":{"type":"string","min":1,"max":160},"new":{"type":"string","min":1,"max":160}},"required":["kind","slot","lineage_id","old","new"]},
  "SymbolChange": {"type":"object","fields":{"kind":{"values":["SYMBOL"]},"symbol":{"type":"string","symbol":true},"old":{"type":"string","decimal":"raw","ge":"0","le":"1"},"new":{"type":"string","decimal":"raw","ge":"0","le":"1"},"until_ns":{"type":"integer","ge":"0","le":"9223372036854775807"}},"required":["kind","symbol","old","new","until_ns"]},
  "LearningReadReplyV2": {"type":"object","fields":{"v":{"values":[2]},"request_id":{"type":"string","pattern":"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$"},"verb":{"values":["learn.status"]},"query":{"ref":"LearningQueryV2"},"page":{"ref":"LearningPageV2"}},"required":["v","request_id","verb","query","page"]},
};

const fail = (): never => { throw new PayloadRefused(); };
const record = (value: Json | undefined): ObjectValue => {
  if (value === null || typeof value !== "object" || Array.isArray(value)) return fail();
  return value;
};
const rows = (value: Json | undefined): Json[] => Array.isArray(value) ? value : fail();
const string = (value: Json | undefined): string => typeof value === "string" ? value : fail();
const matches = (value: string, pattern: string): boolean => new RegExp(pattern).exec(value)?.[0] === value;
const same = (a: Json | undefined, b: Json | undefined): boolean => {
  if (a === b) return true;
  if (Array.isArray(a) && Array.isArray(b)) return a.length === b.length && a.every((v, i) => same(v, b[i]));
  if (a !== null && b !== null && typeof a === "object" && typeof b === "object" && !Array.isArray(a) && !Array.isArray(b)) {
    const keys = Object.keys(a);
    return keys.length === Object.keys(b).length && keys.every(k => Object.hasOwn(b, k) && same(a[k], b[k]));
  }
  return false;
};

interface DecimalParts { readonly negative: boolean; readonly digits: string; readonly exponent: bigint }
/** Symbolic coefficient/exponent only: never allocate expanded decimal text or powers. */
function parts(value: string): DecimalParts {
  const match = /^([+-]?)(?:(\d+)(?:\.(\d*))?|\.(\d+))(?:[eE]([+-]?\d+))?$/.exec(value);
  if (match === null || value.length > MAX_FRAME_BYTES) return fail();
  const fraction = match[3] ?? match[4] ?? "";
  const digits = ((match[2] ?? "") + fraction).replace(/^0+/, "") || "0";
  return { negative: match[1] === "-" && digits !== "0", digits, exponent: BigInt(match[5] ?? "0") - BigInt(fraction.length) };
}
function compareDecimal(left: string, right: string): number {
  const a = parts(left), b = parts(right);
  if (a.digits === "0" && b.digits === "0") return 0;
  if (a.negative !== b.negative) return a.negative ? -1 : 1;
  let result = 0;
  if (a.digits === "0" || b.digits === "0") result = a.digits === "0" ? -1 : 1;
  else {
    const aw = a.exponent + BigInt(a.digits.length), bw = b.exponent + BigInt(b.digits.length);
    if (aw !== bw) result = aw < bw ? -1 : 1;
    else for (let i = 0; i < Math.max(a.digits.length, b.digits.length); i += 1) {
      const x = a.digits[i] ?? "0", y = b.digits[i] ?? "0";
      if (x !== y) { result = x < y ? -1 : 1; break; }
    }
  }
  return a.negative ? -result : result;
}
function decimalRule(value: string, rule: Rule): void {
  const p = parts(value);
  if (rule.decimal === "raw") {
    const adjusted = p.exponent + BigInt(p.digits.length - 1);
    if (p.digits.length > 40 || adjusted < -30n || adjusted > 30n) fail();
  }
  if (rule.decimal === "record" && p.digits !== "0") {
    const sign = value.startsWith("-") ? 1n : 0n, length = BigInt(p.digits.length);
    const expandedSize = p.exponent >= 0n ? sign + length + p.exponent : length + p.exponent > 0n ? sign + length + 1n : sign + 2n - p.exponent;
    if (expandedSize > 4096n) fail();
  }
  for (const key of ["ge", "gt", "le", "lt"] as const) {
    const bound = rule[key];
    if (bound === undefined) continue;
    const order = compareDecimal(value, bound);
    if ((key === "ge" && order < 0) || (key === "gt" && order <= 0) || (key === "le" && order > 0) || (key === "lt" && order >= 0)) fail();
  }
}
function validate(value: Json | undefined, rule: Rule): void {
  if (rule.ref !== undefined) {
    const target = RULES[rule.ref];
    if (target === undefined) return fail();
    validate(value, target); if (target.type === "object") relations(rule.ref, value); return;
  }
  if (rule.values !== undefined) { if (!rule.values.includes(value as Json)) fail(); return; }
  if (rule.any !== undefined) {
    for (const choice of rule.any) {
      try { validate(value, choice); return; } catch (error) { if (!(error instanceof PayloadRefused)) throw error; }
    }
    return fail();
  }
  switch (rule.type) {
    case "null": if (value !== null) fail(); break;
    case "boolean": if (typeof value !== "boolean") fail(); break;
    case "integer": {
      const number = integer(value);
      if ((rule.ge !== undefined && number < BigInt(rule.ge)) || (rule.gt !== undefined && number <= BigInt(rule.gt)) || (rule.le !== undefined && number > BigInt(rule.le)) || (rule.lt !== undefined && number >= BigInt(rule.lt))) fail();
      break;
    }
    case "string": {
      const result = string(value), length = [...result].length;
      if ((rule.min !== undefined && length < rule.min) || (rule.max !== undefined && length > rule.max) || (rule.pattern !== undefined && !matches(result, rule.pattern))) fail();
      if (rule.symbol) exchangeSymbol(result);
      if (rule.decimal !== undefined) decimalRule(result, rule);
      break;
    }
    case "array": {
      const result = rows(value);
      if ((rule.min !== undefined && result.length < rule.min) || (rule.max !== undefined && result.length > rule.max)) fail();
      if (rule.tuple !== undefined) {
        if (result.length !== rule.tuple.length) fail();
        result.forEach((item, index) => validate(item, rule.tuple![index]!));
      } else { if (rule.items === undefined) fail(); result.forEach(item => validate(item, rule.items!)); }
      break;
    }
    case "object": {
      const fields = rule.fields ?? {}, required = rule.required ?? [];
      const result = object(value, required, Object.keys(fields).filter(k => !required.includes(k)));
      for (const [key, item] of Object.entries(result)) validate(item, fields[key]!);
      break;
    }
    default: fail();
  }
}
/** Python's codepoint order, including non-BMP source refs; no spelling normalization. */
function compareText(a: string, b: string): number {
  const x = [...a], y = [...b];
  for (let i = 0; i < Math.min(x.length, y.length); i += 1) {
    const ac = x[i]!.codePointAt(0)!, bc = y[i]!.codePointAt(0)!;
    if (ac !== bc) return ac < bc ? -1 : 1;
  }
  return x.length - y.length;
}
function compareKey(a: readonly (string | number)[], b: readonly (string | number)[]): number {
  for (let i = 0; i < a.length; i += 1) {
    const order = typeof a[i] === "number" ? (a[i] as number) - (b[i] as number) : compareText(a[i] as string, b[i] as string);
    if (order !== 0) return order;
  }
  return 0;
}
const unique = (values: Json[]) => { if (new Set(values).size !== values.length) fail(); };
const ordered = (values: Json[]) => {
  for (let i = 1; i < values.length; i += 1) if (compareText(string(values[i - 1]), string(values[i])) >= 0) fail();
};
const catalogue = (values: Json[], name: string) => {
  const choices = RULES[name]!.values!;
  if (!same(values, choices.filter(v => values.includes(v)) as Json[])) fail();
};
const factor = (value: Json | undefined, expected: string) => { if (compareDecimal(string(value), expected) !== 0) fail(); };
const STATE_FACTOR: Readonly<Record<string, string>> = { ACTIVE: "1", THROTTLED: "0.5", OFF: "0", PROBATION: "0.5", RETIRED: "0" };

/** Mirrors original model consistency checks, never evaluates or grants a learning action. */
function relations(name: string, value: Json | undefined): void {
  const o = record(value), array = (key: string) => rows(o[key]);
  if (name === "LearningAdaptEventV2" || name === "LearningAdaptEventBodyV2") {
    const base = ["event_id", "sequence", "kind", "control"], human = ["FREEZE", "RESTORE", "UNDO"].includes(string(o.kind));
    let required = [...base];
    if (o.change !== undefined && o.change !== null) {
      required.push("gate", "proposal", "change", "scope", "before_set_id", "after_set_id", "after_config_version");
      if (o.kind !== record(o.change).kind) fail();
    } else if (o.kind === "GENESIS") {
      required.push("manifest_hash", "after_config_version"); if (Object.hasOwn(o, "operation_id")) required.push("operation_id");
    } else if (human) { required.push("command"); if (o.kind !== "FREEZE") required.push("after_config_version"); }
    else if (o.kind !== "SAFE_HOLD") fail();
    if (name === "LearningAdaptEventV2" && human) required.push("authorization_audit_seq", "human_request");
    object(o, required); if (required.some(k => o[k] === null)) fail();
    if (name === "LearningAdaptEventV2" && human) {
      const original = Object.fromEntries(Object.entries(o).filter(([k]) => !["authorization_audit_seq", "human_request"].includes(k)));
      if (!same(record(o.human_request).event, original)) fail();
    }
  } else if (name === "LearningAdaptControlV2") ordered(array("safe_holds"));
  else if (name === "LearningAdaptSnapshotV2") {
    if (o.event_json === null ? integer(o.event_sequence) !== 0n : integer(record(o.event_json).sequence) !== integer(o.event_sequence)) fail();
  } else if (name === "Proposer") {
    const refs = [o.provider, o.model, o.cli_version, o.episode_ref];
    if (o.kind === "AI" ? refs.some(v => v === null) : refs.some(v => v !== null)) fail();
  } else if (name === "PreRegistration") {
    ordered(array("variants"));
    if (integer(o.registered_ns) >= integer(o.window_open_ns) || compareDecimal(string(o.before), string(o.after)) === 0) fail();
    const scope = record(o.scope);
    if (scope.kind === "PARAM") {
      if (compareDecimal(string(scope.old), string(o.before)) !== 0 || compareDecimal(string(scope.new), string(o.after)) !== 0 || !array("variants").includes(scope.new_rule_version_id!)) fail();
    } else if (scope.lineage_id !== o.lineage_id) fail();
  } else if (name === "StageState") {
    const stage = ["S0", "S1", "S2", "S3", "S4"].indexOf(string(o.stage));
    if (array("evidence_digests").length !== stage) fail();
    if (stage < 3) { if (o.m_state !== null) fail(); } else factor(o.m_state, stage === 3 ? "0.5" : "1");
  } else if (name === "ProbationVerdict") {
    catalogue(array("refusals"), "ProbationRefusal"); factor(o.m_state, "0.5");
    if (o.passed !== (array("refusals").length === 0) || integer(o.elapsed_ns) !== integer(o.end_ns) - integer(o.start_ns)) fail();
  } else if (name === "AdmissionVerdict") {
    catalogue(array("refusals"), "AdmissionRefusal"); catalogue(array("unknown"), "AdmissionRefusal");
    if (o.admitted !== (array("refusals").length === 0) || array("unknown").some(v => !array("refusals").includes(v))) fail();
  } else if (name === "TriggerRow") {
    const fired = o.status === "FIRED";
    if (fired === (o.action === "NONE") || fired === (o.scope === "NONE") || array("measured").some(v => string(rows(v)[0]).length === 0)) fail();
  } else if (name === "RollbackDecision") {
    const all = array("rows").map(record);
    if (!same(all.map(v => v.trigger!), RULES.RollbackTrigger!.values as Json[])) fail();
    for (const [status, key] of [["MISSING", "missing"], ["SUSPENDED", "suspended"]] as const) if (!same(array(key), all.filter(v => v.status === status).map(v => v.trigger!))) fail();
    for (const key of ["rollback_refs", "revert_refs"]) {
      const refs = array(key); ordered(refs);
      if (refs.some(v => { const s = string(v); return !s || [...s].length > 160 || /^[\p{White_Space}\u001c-\u001f]|[\p{White_Space}\u001c-\u001f]$/u.test(s); })) fail();
    }
  } else if (name === "RuleVersion") {
    ordered(array("params").map(v => record(v).name!)); unique(array("supported_regimes"));
    if (o.parent_rule_version_id === o.rule_version_id || (o.change_class === "MINOR" && o.parent_rule_version_id === null)) fail();
  } else if (name === "ChallengerBinding") ordered(array("rule_version_ids"));
  else if (name === "CellBinding") {
    factor(o.m_state, STATE_FACTOR[string(o.state)]!);
    if (!["0", "0.5", "1"].some(v => compareDecimal(string(o.m_regime), v) === 0)) fail();
  } else if (name === "ExecBinding" || name === "SymbolThrottle") {
    if (!(name === "ExecBinding" ? ["0.5", "1"] : ["0", "0.5", "1"]).some(v => compareDecimal(string(o.m), v) === 0)) fail();
  } else if (name === "CellChange") {
    if ((o.field === "STATE") !== (o.old_state !== null) || (o.field === "STATE") !== (o.new_state !== null)) fail();
    if (o.old_state !== null) { factor(o.old, STATE_FACTOR[string(o.old_state)]!); factor(o.new, STATE_FACTOR[string(o.new_state)]!); }
  } else if (name === "RefChange") { if ((o.slot === "CHAMPION") !== (o.lineage_id !== null)) fail(); }
  else if (name === "EvidenceSnapshot") {
    ordered(array("excluded_counts").map(v => rows(v)[0]!));
    if (integer(o.window_end_ns) < integer(o.window_start_ns) || (o.cs_lower !== null && o.cs_upper !== null && compareDecimal(string(o.cs_lower), string(o.cs_upper)) > 0)) fail();
  } else if (name === "AdaptationSet") {
    const cellKey = (v: ObjectValue): (string | number)[] => [string(v.lineage_id), string(v.family), string(v.regime_bucket)];
    const sets = [array("champions").map(v => [string(record(v).lineage_id)]), array("challengers").map(v => [string(record(v).lineage_id)]), array("cells").map(v => cellKey(record(record(v).cell))), array("m_exec").map(v => [string(record(v).family), Number(integer(record(v).tercile))]), array("symbol_throttles").map(v => [string(record(v).symbol)])];
    for (const keys of sets) for (let i = 1; i < keys.length; i += 1) if (compareKey(keys[i - 1]!, keys[i]!) >= 0) fail();
    unique(array("change_ids")); if (o.parent_ads_id === o.adapt_set_id) fail();
    const incumbents = new Map(array("champions").map(v => { const c = record(v); return [c.lineage_id, c.rule_version_id]; }));
    if (array("challengers").some(v => { const c = record(v); return rows(c.rule_version_ids).includes(incumbents.get(c.lineage_id)!); })) fail();
  }
}

export interface LearningQuery { readonly afterRunId: string; readonly gateAuditHighwater: bigint | null; readonly limit: number }
export type LearningRun = ObjectValue & { run_id: string; stage: string | null; status: string | null; original_reason_codes: Json[]; missing_reasons: Json[]; audit: ObjectValue };
export interface LearningPage {
  readonly kind: "page"; readonly requestId: string; readonly query: LearningQuery;
  readonly source: ObjectValue; readonly runs: readonly LearningRun[];
  readonly nextCursor: string; readonly hasMore: boolean; readonly gateAuditHighwater: bigint; readonly capturedCoreUtcNs: bigint;
  readonly adaptationCurrent: ObjectValue | null;
}
export interface LearningRefused { readonly kind: "refused"; readonly code: string; readonly detail: string }
export function learningQuery(afterRunId = "", gateAuditHighwater: bigint | null = null, limit = 64): LearningQuery {
  const query = { after_run_id: afterRunId, gate_audit_highwater: gateAuditHighwater, limit };
  validate(query, RULES.LearningQueryV2!);
  if (afterRunId && gateAuditHighwater === null) fail();
  return { afterRunId, gateAuditHighwater: gateAuditHighwater === null ? null : integer(gateAuditHighwater), limit };
}
export function learningPath(query: LearningQuery): string {
  learningQuery(query.afterRunId, query.gateAuditHighwater, query.limit);
  const params = new URLSearchParams({ limit: query.limit.toString() });
  if (query.afterRunId) params.set("after_run_id", query.afterRunId);
  if (query.gateAuditHighwater !== null) params.set("gate_audit_highwater", query.gateAuditHighwater.toString());
  return `/api/v2/learning/status?${params}`;
}
export function decodeLearning(value: Json, expected: LearningQuery): LearningPage | LearningRefused {
  learningQuery(expected.afterRunId, expected.gateAuditHighwater, expected.limit);
  const envelope = object(value, ["projection", "data"]); if (envelope.projection !== "private-learning/v2") fail();
  const data = record(envelope.data);
  if (data.verb === "refused") {
    object(data, ["v", "request_id", "verb", "code", "detail"]);
    if (data.v !== 2 || (data.request_id !== null && (typeof data.request_id !== "string" || !matches(data.request_id, "^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$"))) || !["BAD_REQUEST", "PEER_REFUSED", "UNAVAILABLE", "LIMIT", "EDIT_ON_SAFE_BOX_PAGE", "CONDITION_HOLDS", "AUDIT_FAILED", "REFUSED", "RATE_CAPPED"].includes(string(data.code)) || !["PEER_REFUSED", "SOURCE_UNAVAILABLE", "LIMIT", "BAD_REQUEST"].includes(string(data.detail))) fail();
    return { kind: "refused", code: string(data.code), detail: string(data.detail) };
  }
  validate(data, RULES.LearningReadReplyV2!);
  const query = record(data.query), page = record(data.page), runs = rows(page.runs) as LearningRun[];
  if (query.after_run_id !== expected.afterRunId || (query.gate_audit_highwater === null ? null : integer(query.gate_audit_highwater)) !== expected.gateAuditHighwater || integer(query.limit) !== BigInt(expected.limit)) fail();
  const highwater = integer(page.gate_audit_highwater), next = string(page.next_cursor);
  if (runs.length > expected.limit || integer(page.scanned_count) !== BigInt(runs.length) || (expected.gateAuditHighwater !== null && highwater !== expected.gateAuditHighwater) || integer(page.source_payload_bytes) > integer(page.page_payload_budget_bytes)) fail();
  let previous = expected.afterRunId;
  for (const run of runs) {
    if (run.run_id <= previous) fail(); previous = run.run_id;
    for (const audit of [run.audit, run.epoch_audit, ...rows(run.input_refs).map(v => record(v).audit)]) if (audit !== null && integer(record(audit).sequence) > highwater) fail();
  }
  if (next !== previous || (page.has_more === true && next <= expected.afterRunId)) fail();
  return { kind: "page", requestId: string(data.request_id), query: expected, source: page, runs, nextCursor: next, hasMore: page.has_more as boolean, gateAuditHighwater: highwater, capturedCoreUtcNs: integer(page.captured_core_utc_ns), adaptationCurrent: page.adaptation_current === null ? null : record(page.adaptation_current) };
}
