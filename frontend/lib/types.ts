export type HealthResponse = {
  status: "healthy";
  api_version: string;
  artifact_status: "verified";
  artifact_identifier: string;
  read_only: boolean;
};

export type ModelResponse = {
  api_version: string;
  artifact_identifier: string;
  model_family: string;
  artifact_version: string;
  artifact_sha256: string;
  configuration_hash: string;
  feature_pipeline_version: string;
  target_version: string;
  target_name: string;
  horizon_observations: number;
  schema_hash: string;
  feature_count: number;
  ordered_feature_names: string[];
};

export type MetricsResponse = {
  api_version: string;
  request_count: number;
  successful_request_count: number;
  error_request_count: number;
  prediction_count: number;
  average_latency_microseconds: number;
  maximum_latency_microseconds: number;
  health: string;
};

export type LocalRuntimeStatus = {
  status: "configured" | "unconfigured" | "unavailable";
  reason?: string;
  worker?: {
    worker_status: string;
    symbol: string;
    timeframe: string;
    source: string;
    checkpoint: {
      last_finalized_candle?: string | null;
      last_successful_processing?: string | null;
      gap_status: string;
      model_artifact_status: string;
      worker_status: string;
      last_error?: string | null;
    };
    connection: {
      state: string;
      healthy: boolean;
      reconnect_count: number;
      last_message_at?: string | null;
    };
  };
};

export type ResearchStatus = {
  status: "recorded" | "unavailable";
  approval_status: "NOT_APPROVED" | string;
  model_activation: "disabled" | string;
  sealed_holdout: string;
  deployment: "none" | string;
  source: string;
  approval_report_available: boolean;
  latest_protocol?: string;
  latest_result?: {
    approval_status: string;
    protected_holdout_accessed: boolean;
    availability: {
      historical_spread?: boolean;
      historical_trades?: boolean;
      historical_order_book?: boolean;
      order_flow_used_in_results?: boolean;
      unavailable_reason?: string;
    };
    validation: Record<string, {
      trades: number | null;
      net_expectancy_r: number | null;
      profit_factor: number | null;
      max_drawdown_r: number | null;
    }>;
  };
};

export type ResourceResponse = {
  api_version: string;
  uptime_seconds: number;
  process_cpu_user_seconds: number;
  process_cpu_system_seconds: number;
  maximum_resident_set_bytes: number;
};

export type Prediction = {
  prediction_timestamp: string;
  predicted_forward_return: string;
  predicted_float_hex: string;
  evidence_hash: string;
  feature_vector_hash: string;
  inference_artifact_sha256: string;
  target_name?: string;
  target_version?: string;
  horizon_observations?: number;
};

export type TradingSignal = {
  prediction_timestamp: string;
  action: "BUY" | "HOLD" | "EXIT";
  predicted_forward_return: string;
  strategy_name: string;
  strategy_version: string;
  source_prediction_hash: string;
};

export type PortfolioSummary = {
  available: boolean;
  cash: string | null;
  portfolio_value: string | null;
  daily_pnl: string | null;
  unrealized_pnl: string | null;
  realized_pnl: string | null;
  open_position_count: number;
  closed_trade_count: number;
};

export type Order = {
  signal_timestamp: string;
  execution_timestamp: string;
  side: "BUY" | "SELL";
  reference_price: string;
  execution_price: string;
  quantity: string;
  gross_notional: string;
  transaction_cost: string;
  cash_delta: string;
  reason: string;
};

export type Trade = {
  entry_signal_timestamp: string;
  entry_timestamp: string;
  exit_signal_timestamp: string | null;
  exit_timestamp: string;
  quantity: string;
  entry_price: string;
  exit_price: string;
  gross_profit_loss: string;
  net_profit_loss: string;
  total_transaction_cost: string;
  return_fraction: string;
  holding_days: number;
  exit_reason: string;
};

export type RiskEvent = {
  timestamp: string;
  event_type: string;
  action: string;
  rule_names: string[];
  reason: string;
  requested_cash_allocation: string | null;
  approved_cash_allocation: string | null;
  reference_price: string | null;
  source: string;
  report_id: string;
};

export type PortfolioHistory = {
  timestamp: string;
  cash: string;
  position_quantity: string;
  position_market_value: string;
  portfolio_value: string;
  daily_return: string;
  open_position_count: number;
};

export type ChartPoint = {
  timestamp: string;
  value: string;
};

export type BacktestReport = {
  report_id: string;
  report_version: string;
  engine_version: string;
  generated_at: string;
  period_start: string;
  period_end: string;
  metrics: Record<string, string | number | null>;
  equity_curve: Array<{
    timestamp: string;
    portfolio_value: string;
  }>;
  trade_log: Trade[];
  signals: TradingSignal[];
  result_hash: string;
  configuration_hash: string;
};

export type DashboardSnapshot = {
  snapshot_version: string;
  generated_at: string;
  prediction: Prediction | null;
  signal: TradingSignal | null;
  confidence: {
    available: boolean;
    reason: string;
  };
  portfolio: PortfolioSummary;
  predictions: Prediction[];
  signals: TradingSignal[];
  orders: Order[];
  trades: Trade[];
  risk_events: RiskEvent[];
  portfolio_history: PortfolioHistory[];
  charts: {
    equity_curve: ChartPoint[];
    daily_returns: ChartPoint[];
    drawdown: ChartPoint[];
    prediction_history: ChartPoint[];
    trade_timeline: ChartPoint[];
    position_history: ChartPoint[];
  };
  backtest_reports: BacktestReport[];
  system: {
    api_version: string;
    database_status: string;
    model_family: string;
    model_version: string;
    artifact_identifier: string;
    artifact_sha256: string;
    artifact_configuration_hash: string;
    feature_pipeline_version: string;
    target_version: string;
    paper_engine_version: string | null;
    risk_framework_version: string | null;
    test_status: string;
  };
  settings: {
    read_only: boolean;
    session_name: string;
    asset_identifier: string;
    quote_currency: string;
    timeframe: string;
    execution_interval_seconds: number;
    market_history_observations: number;
    strategy: Record<string, unknown>;
    risk: Record<string, unknown>;
    portfolio: Record<string, unknown>;
  } | null;
  provenance: {
    paper_report_id: string | null;
    paper_result_hash: string | null;
    risk_report_id: string | null;
    risk_result_hash: string | null;
    backtest_report_ids: string[];
    inference_artifact_id: string;
  };
};

export type DashboardBundle = {
  dashboard: DashboardSnapshot;
  health: HealthResponse;
  model: ModelResponse;
  metrics: MetricsResponse;
  resources: ResourceResponse;
};

export type DashboardDataResult =
  | { ok: true; data: DashboardBundle }
  | { ok: false; error: string };

export type ApiEnvelope<T> = {
  contract_version: string;
  data: T;
  response_hash: string;
};

export type ApiResult<T> =
  | { ok: true; data: T; responseHash: string }
  | { ok: false; error: string; status?: number; errorCode?: string | null };

export type ReadinessResponse = {
  status: "ready" | "unavailable";
  checks?: Record<string, string>;
};

export type MarketScope = {
  instrument: string;
  timeframe: string;
};

export type MarketCandle = {
  candle_id: string;
  timestamp: string;
  available_at: string;
  open: string;
  high: string;
  low: string;
  close: string;
  volume: string;
};

export type LiveMarketSnapshot = {
  contract_version: string;
  snapshot_id: string;
  scope: MarketScope;
  candles: MarketCandle[];
  complete: boolean;
  audit: {
    created_at: string;
    evidence_cutoff: string;
    available_at: string;
    result_hash: string;
  };
};

export type OpportunityDashboardItem = {
  opportunity_id: string;
  opportunity_version_id: string;
  scope: MarketScope;
  stance: "BUY" | "SELL";
  lifecycle_state: string;
  evidence_cutoff: string;
  available_at: string;
  freshness_state: string;
  rank: number | null;
  reason_codes: string[];
  has_plan: boolean;
  plan?: OpportunityPlan | null;
  limitations: string[];
  detail_reference: string;
  quality_score?: string | null;
  projection_status?: "assessment_only";
  thesis_id?: string;
  related_assessment_count?: number;
  related_thesis_ids?: string[];
  review_cluster_status?: "SINGLE_THESIS" | "AMBIGUOUS_REVIEW_CLUSTER";
  model_score_status?: "unavailable_without_approved_artifact";
  notification_status?: "intent_persistence_only";
  last_observed_at?: string | null;
  age_minutes?: number | null;
  feed_view?: OpportunityView;
  classification_reason?: string;
  entry_confirmation_status?: string;
};

export type OpportunityView = "active" | "monitoring" | "history";

export type AssessmentDetailResponse = {
  projection_status: "assessment_only";
  model_score_status: "unavailable_without_approved_artifact";
  notification_status: "intent_persistence_only";
  opportunity: OpportunityDetailOpportunity;
};

export type IntegrityReference = {
  artifact_id: string;
  artifact_type: string;
  artifact_version: string;
  integrity_digest: string;
  available_at: string;
};

export type PolicyReference = {
  policy_id: string;
  policy_version: string;
  integrity_digest: string;
};

export type AuditProvenance = {
  source_references: IntegrityReference[];
  policy_references: PolicyReference[];
  code_version: string;
  configuration_hash: string;
  lineage_hash: string;
};

export type AuditMetadata = {
  created_at?: string;
  evidence_cutoff: string;
  available_at: string;
  provenance?: AuditProvenance;
  result_hash: string;
};

export type PriceRange = {
  lower: string;
  upper: string;
};

export type PlanTarget = {
  target_id: string;
  price: string;
  potential_reward: string;
  risk_reward: string;
  evidence_references: IntegrityReference[];
};

export type OpportunityPlan = {
  contract_version: string;
  plan_id: string;
  opportunity_id: string;
  assessment_id: string;
  decision_id: string;
  policy: PolicyReference;
  scope: MarketScope;
  direction: "BUY" | "SELL";
  reference_price: string;
  reference_price_source: IntegrityReference;
  entry_zone: PriceRange;
  entry_semantics: string;
  invalidation_price: string;
  invalidation_condition: string;
  targets: PlanTarget[];
  risk: string;
  risk_unit: string;
  assumptions: string[];
  limitations: string[];
  valid_until?: string | null;
  audit: AuditMetadata;
  expected_move_confidence?: string | null;
};

export type ConfidenceRecord = {
  contract_version: string;
  confidence_id: string;
  value: string;
  meaning: string;
  population_scope: string;
  calibration_reference: IntegrityReference;
  approval_reference: PolicyReference;
  audit: AuditMetadata;
};

export type EvidenceItem = {
  taxonomy_version: string;
  evidence_id: string;
  evidence_type: string;
  category: string;
  description_code: string;
  source_reference: IntegrityReference;
  source_definition: string;
  polarity: string;
  proposition: string;
  severity: string;
  observed_value: string | number | boolean;
  unit?: string | null;
  scope: MarketScope;
  time_start: string;
  time_end: string;
  available_at: string;
  price_scope?: PriceRange | null;
  limitations: string[];
  integrity_digest: string;
};

export type EvidencePackage = {
  contract_version: string;
  package_id: string;
  candidate_id: string;
  assessment_id?: string | null;
  items: EvidenceItem[];
  limitations: string[];
  audit: AuditMetadata;
};

export type ExplanationSentence = {
  sentence_id: string;
  template_id: string;
  rendered_text: string;
  evidence_references: IntegrityReference[];
  bindings?: Array<{ name: string; value: string | number | boolean }>;
};

export type ExplanationSection = {
  section_id: string;
  ordinal: number;
  sentences: ExplanationSentence[];
};

export type ExplanationArtifact = {
  contract_version: string;
  explanation_id: string;
  opportunity_version_id: string;
  language: string;
  locale: string;
  taxonomy_version: string;
  template_set_version: string;
  sections: ExplanationSection[];
  limitations: string[];
  audit: AuditMetadata;
  summary?: string;
  text?: string;
  narrative?: string;
  sentences?: string[];
};

export type OpportunityDetailOpportunity = {
  opportunity_id: string;
  opportunity_version_id: string;
  assessment_id?: string;
  decision_id?: string;
  candidate_id?: string;
  scope: MarketScope;
  stance: "BUY" | "SELL" | "WAIT";
  decision_policy?: PolicyReference;
  evidence_package_reference?: IntegrityReference;
  context_reference?: IntegrityReference;
  detected_at?: string;
  available_at?: string;
  reason_codes?: string[];
  limitations?: string[];
  qualification_reference?: IntegrityReference | null;
  score_reference?: IntegrityReference | null;
  has_plan?: boolean;
  plan?: OpportunityPlan | null;
  confidence?: ConfidenceRecord | null;
  valid_until?: string | null;
  supersedes_opportunity_version_id?: string | null;
  audit?: AuditMetadata;
};

export type OpportunityPage = {
  contract_version: string;
  as_of?: string;
  generated_at?: string;
  scope?: MarketScope;
  items: OpportunityDashboardItem[];
  applied_filters: string[];
  sort: string;
  next_cursor?: string | null;
  freshness_status?: string;
  coverage_status?: string;
  partial_failures?: string[];
  view?: OpportunityView;
  freshness_warning?: string | null;
  feed_status?: {
    state: string;
    warning: string | null;
    evaluated_at: string;
  };
};

export type OpportunityDetail = {
  contract_version: string;
  detail_id: string;
  opportunity: OpportunityDetailOpportunity;
  market_snapshot: LiveMarketSnapshot;
  indicators: Array<{
    feature_identifier: string;
    definition_version: string;
    output_name: string;
    value: string;
    unit: string;
    candle_timestamp: string;
    available_at: string;
  }>;
  evidence: {
    package_id: string;
    candidate_id?: string;
    assessment_id?: string | null;
    items?: EvidenceItem[];
    limitations?: string[];
    audit?: AuditMetadata;
  };
  explanation: ExplanationArtifact;
  lifecycle: {
    current_state?: string;
    current_event_id?: string;
    events?: unknown[];
  };
  verification_status: string;
  audit: AuditMetadata;
  quality_score?: string | null;
};

export type MvpHealth = {
  status: "ready" | "degraded";
  service: string;
  api_version: string;
  read_only: boolean;
  authentication_required: boolean;
  market_scope: {
    exchange: "binance";
    instrument: "BTCUSDT";
    timeframe: "5m";
    candle_state: "closed";
  };
  model_score_status: "unavailable_without_approved_artifact";
  notification_status: "intent_persistence_only";
  components: {
    market_snapshots: "configured" | "unavailable";
    opportunity_dashboard: "configured";
    opportunity_detail: "configured";
  };
};

export type OpportunityFilters = {
  instrument: string;
  timeframe: string;
  stance?: "BUY" | "SELL";
  search?: string;
};
