// Mirrors services/api/schemas.py 1-to-1 so live FastAPI can replace mocks with zero UI changes.

export type FreshnessState = "ok" | "stale" | "error" | "sample";

export interface FreshnessStatus {
  source: string;
  status: FreshnessState;
  as_of_utc: string;
  message: string;
}

export interface WallOfShameItem {
  id: string;
  name: string;
  brand: string;
  retailer: string;
  category: string;
  old_size: string;
  new_size: string;
  weight_delta_pct: number;
  shelf_price: number;
  unit_price_display: number;
  unit_label: string;
  unit_price_inflation_pct: number;
  p90_anomaly: boolean;
  observed_at: string;
}

export interface WallOfShameResponse {
  is_sample: boolean;
  freshness: FreshnessStatus;
  items: WallOfShameItem[];
}

export interface HistoryPoint {
  date: string;
  unit_price: number;
  shelf_price: number;
  size_label: string;
}

export interface ForecastPoint {
  date: string;
  p10: number;
  p50: number;
  p90: number;
}

export interface ShapBreakdown {
  base_value: number;
  macro_cost_push: number;
  package_shrinkage: number;
  retailer_repricing: number;
  predicted_unit_price: number;
}

export interface ProductInspectorResponse {
  is_sample: boolean;
  freshness: FreshnessStatus;
  product: WallOfShameItem;
  verdict: "BUY" | "WAIT";
  drop_probability: number;
  expected_savings_pct: number;
  history: HistoryPoint[];
  forecast_14d: ForecastPoint[];
  shap: ShapBreakdown;
}

export interface MacroComparisonPoint {
  month: string;
  cpi_food_yoy: number;
  ppi_finished_yoy: number;
  real_shelf_inflation_yoy: number;
}

export interface MlopsHealthMetrics {
  model_version: string;
  pinball_loss_mean: number;
  cqr_coverage_pct: number;
  wilson_ci_low_pct: number;
  wilson_ci_high_pct: number;
  target_coverage_pct: number;
  drift_status: "stable" | "watch" | "drift_detected";
  last_trained_utc: string;
}

export interface MacroHealthResponse {
  is_sample: boolean;
  freshness: FreshnessStatus;
  series: MacroComparisonPoint[];
  mlops: MlopsHealthMetrics;
}

export interface ValidatedForecastResponse {
  status: "ready" | "not_ready";
  product_id: string;
  forecast: {
    product_id: string;
    model_version: string;
    forecast_at: string;
    target_at: string;
    currency: string;
    base_unit: "g" | "ml" | "ct";
    is_sample: boolean;
    interval: {
      p10: number;
      p50: number;
      p90: number;
      conformity_adjustment: number;
      target_coverage: number;
    };
  } | null;
  message: string;
}

export interface MeasuredModelHealthResponse {
  status: "ready" | "not_ready";
  report: {
    model_version: string;
    evaluated_at_utc: string;
    pinball_loss_mean: number;
    empirical_coverage: number;
    wilson_ci_low: number;
    wilson_ci_high: number;
    coverage_alert: boolean;
    data_drift_detected: boolean | null;
    drifted_features: string[];
    evaluation_count: number;
    is_synthetic: boolean;
  } | null;
  message: string;
}
