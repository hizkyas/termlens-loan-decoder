export interface User {
  id: string;
  email: string;
  full_name: string;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface Terms {
  principal_amount: number;
  nominal_apr_pct: number;
  stated_apr_pct: number | null;
  effective_apr_pct: number;
  apr_discrepancy_pct: number;
  term_months: number;
  monthly_payment_stated: number | null;
  monthly_payment_computed: number;
  total_interest_computed: number;
  total_fees_computed: number;
  total_cost_computed: number;
  origination_fee_amount: number;
  origination_fee_pct: number;
  other_upfront_fees: number;
  annual_fee: number;
  late_fee_amount: number;
  late_fee_pct: number;
  grace_period_days: number | null;
  prepayment_penalty_present: boolean;
  prepayment_penalty_pct: number;
  prepayment_penalty_summary: string;
  rate_type: string;
  intro_rate_pct: number | null;
  intro_period_months: number | null;
  max_rate_cap_pct: number | null;
  balloon_payment_amount: number;
  compounding_frequency: string;
  has_arbitration_clause: boolean;
  has_cross_collateralization: boolean;
  has_rate_reset_clause: boolean;
  confidence_json: Record<string, number>;
  source_quotes_json: Record<string, { quote: string; page_number: number | null; verified: boolean }>;
}

export interface RiskFlag {
  id: string;
  rule_code: string;
  category: string;
  severity: "high" | "medium" | "low";
  title: string;
  explanation: string;
  estimated_cost_impact: number | null;
  page_number: number | null;
  exact_quote: string;
  quote_verified: boolean;
  status: "open" | "acknowledged" | "dismissed";
}

export interface DocumentChunk {
  id: string;
  page_number: number;
  chunk_index: number;
  heading: string;
  text: string;
}

export interface AuditLog {
  id: string;
  action: string;
  actor_email: string;
  details_json: Record<string, unknown>;
  created_at: string;
}

export interface Scenario {
  id: string;
  name: string;
  extra_monthly_payment: number;
  lump_sum_amount: number;
  lump_sum_month: number;
  refinance_apr_pct: number | null;
  refinance_closing_cost: number;
  months_saved: number;
  interest_saved: number;
  break_even_month: number | null;
  created_at: string;
}

export interface Citation {
  page_number: number;
  chunk_index: number;
  heading: string;
  quote: string;
  verified: boolean;
  score: number;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations_json: Citation[];
  provider_used: string;
  created_at: string;
}

export interface AgreementSummary {
  id: string;
  title: string;
  lender_name: string;
  loan_type: string;
  currency: string;
  filename: string;
  page_count: number;
  extraction_method: string;
  risk_score: number;
  risk_grade: string;
  is_sample: boolean;
  created_at: string;
  terms: Terms | null;
  open_high_risks: number;
  open_medium_risks: number;
}

export interface AgreementDetail {
  id: string;
  title: string;
  lender_name: string;
  loan_type: string;
  currency: string;
  filename: string;
  file_sha256: string;
  page_count: number;
  status: string;
  extraction_method: string;
  model_version: string;
  prompt_version: string;
  risk_score: number;
  risk_grade: string;
  summary: string;
  is_sample: boolean;
  created_at: string;
  updated_at: string;
  terms: Terms | null;
  risk_flags: RiskFlag[];
  chunks: DocumentChunk[];
  scenarios: Scenario[];
  chat_messages: ChatMessage[];
  audit_logs: AuditLog[];
}

export interface AmortizationRow {
  month: number;
  payment: number;
  principal_paid: number;
  interest_paid: number;
  extra_paid: number;
  remaining_balance: number;
  cumulative_interest: number;
}

export interface SimulationResponse {
  baseline_months: number;
  baseline_monthly_payment: number;
  baseline_total_interest: number;
  baseline_total_cost: number;
  accelerated_months: number;
  accelerated_total_interest: number;
  accelerated_total_cost: number;
  months_saved: number;
  interest_saved: number;
  prepayment_penalty_estimate: number;
  net_savings_after_penalty: number;
  refinance_monthly_payment: number | null;
  refinance_interest_saved: number | null;
  refinance_break_even_month: number | null;
  baseline_schedule: AmortizationRow[];
  accelerated_schedule: AmortizationRow[];
  saved_scenario: Scenario | null;
}

export interface CompareItem {
  agreement_id: string;
  title: string;
  lender_name: string;
  loan_type: string;
  principal_amount: number;
  nominal_apr_pct: number;
  effective_apr_pct: number;
  apr_discrepancy_pct: number;
  term_months: number;
  monthly_payment: number;
  total_fees: number;
  total_interest: number;
  total_cost: number;
  risk_score: number;
  risk_grade: string;
  high_risk_count: number;
  prepayment_penalty_present: boolean;
  rate_type: string;
}

export interface CompareResponse {
  items: CompareItem[];
  lowest_total_cost_id: string;
  lowest_effective_apr_id: string;
  lowest_monthly_payment_id: string;
  lowest_risk_score_id: string;
  max_total_cost_savings: number;
  recommendation: string;
}

export interface SampleInfo {
  sample_id: "auto_loan_trap" | "arm_mortgage" | "fair_personal_loan";
  title: string;
  lender_name: string;
  loan_type: string;
  filename: string;
}

export interface MLInsights {
  model_version: string;
  trained_at: string;
  fair_apr_regression: {
    predicted_apr_pct: number;
    uncertainty_mae: number;
    actual_effective_apr_pct: number;
    spread_vs_market_pct: number;
    verdict: string;
    model_r2: number;
    model_name: string;
    shap_breakdown?: {
      base_apr_pct: number;
      predicted_apr_pct: number;
      contributions: {
        feature: string;
        label: string;
        feature_value: number;
        apr_contribution: number;
      }[];
    };
  };
  anomaly_detection: {
    is_anomaly: boolean;
    isolation_score: number;
    outlier_percentile: number;
    peer_group: string;
    peer_sample_size: number;
    feature_percentiles: Record<string, number>;
  };
  market_clustering: {
    cluster_id: number;
    cluster_name: string;
    agreement_point: { x: number; y: number };
    peer_points: {
      x: number;
      y: number;
      cluster_id: number;
      cluster_name: string;
      loan_type: string;
      effective_apr: number;
      origination_pct: number;
    }[];
    silhouette_score: number;
    clusters: {
      cluster_id: number;
      name: string;
      count: number;
      avg_effective_apr: number;
      avg_origination_pct: number;
      avg_term_months: number;
    }[];
  };
  clause_classification: {
    model_name: string;
    cv_f1_macro: number;
    risky_clauses_found: number;
    predictions: {
      page_number: number;
      heading: string;
      sentence: string;
      predicted_label: string;
      confidence: number;
      top_terms: string[];
    }[];
  };
}

export interface ModelCard {
  model_version: string;
  trained_at: string;
  artifact_sha256: string;
  disclaimer: string;
  clause_classifier: {
    task: string;
    dataset_size: number;
    num_classes: number;
    classes: string[];
    selected_model: string;
    cv_strategy: string;
    model_comparison: {
      model: string;
      cv_accuracy: number;
      cv_precision_macro: number;
      cv_recall_macro: number;
      cv_f1_macro: number;
      cv_roc_auc_macro: number;
    }[];
    best_metrics: { accuracy: number; f1_macro: number; roc_auc_macro: number };
    confusion_matrix: number[][];
    top_terms_per_class: Record<string, string[]>;
  };
  apr_regressor: {
    task: string;
    data_source: string;
    selected_model: string;
    cv_strategy: string;
    model_comparison: { model: string; cv_mae: number; cv_rmse: number; cv_r2: number }[];
    best_metrics: { mae: number; rmse: number; r2: number };
    feature_importance: { feature: string; importance: number }[];
  };
  anomaly_detector: {
    task: string;
    contamination: number;
    roc_auc_vs_injected_outliers: number;
    pr_auc_vs_injected_outliers: number;
    f1_vs_injected_outliers: number;
    baseline_samples: number;
  };
  market_clustering: {
    task: string;
    selected_k: number;
    silhouette_score: number;
    davies_bouldin_index: number;
    pca_explained_variance_ratio: number[];
    k_sweep: { k: number; silhouette: number; davies_bouldin: number }[];
    clusters: {
      cluster_id: number;
      name: string;
      count: number;
      avg_effective_apr: number;
      avg_origination_pct: number;
      avg_term_months: number;
    }[];
  };
}

export interface DriftReport {
  status: "insufficient_data" | "stable" | "watch" | "drift_detected";
  submitted_count: number;
  min_required?: number;
  max_psi?: number;
  message?: string;
  features: {
    feature: string;
    psi: number;
    severity: "stable" | "moderate" | "high";
    observed_mean: number;
    baseline_median: number;
  }[];
}

export interface MonteCarloResult {
  paths: number;
  initial_payment: number;
  p50_peak_payment: number;
  p90_peak_payment: number;
  p99_peak_payment: number;
  p90_payment_shock_pct: number;
  rate_cap_pct: number;
  trajectory: {
    year: number;
    p10_payment: number;
    p50_payment: number;
    p90_payment: number;
    p99_payment: number;
    p50_rate_pct: number;
    p90_rate_pct: number;
  }[];
}

export interface TilaComplianceResult {
  overall_status: "compliant" | "review" | "non_compliant";
  apr_tolerance_pct: number;
  is_irregular_transaction: boolean;
  checks: {
    rule: string;
    status: "pass" | "warn" | "fail";
    expected: string;
    actual: string;
  }[];
}
