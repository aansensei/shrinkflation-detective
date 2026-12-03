import type {
  ForecastPoint,
  FreshnessStatus,
  HistoryPoint,
  MacroHealthResponse,
  ProductInspectorResponse,
  WallOfShameItem,
  WallOfShameResponse,
} from "@/lib/types";

// Deterministic Mulberry32 PRNG so sample values remain identical across builds and reloads.
function mulberry32(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state += 0x6d2b79f5;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t ^= t + Math.imul(t ^ (t >>> 7), 61 | t);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export const SAMPLE_FRESHNESS: FreshnessStatus = {
  source: "fictional_seed_v1",
  status: "sample",
  as_of_utc: "2026-12-01T14:00:00Z",
  message: "Deterministic fictional sample data. Connect FastAPI to stream live retail feeds.",
};

// Strictly fictional brands and retailers. Real retail brands are never paired with synthetic numbers.
export const FICTIONAL_PRODUCTS: WallOfShameItem[] = [
  {
    id: "sku-nv-001",
    name: "Northvale Kettle Corn Sea Salt",
    brand: "Northvale Pantry",
    retailer: "Pinecrest Market",
    category: "snacks",
    old_size: "10.0 oz",
    new_size: "8.5 oz",
    weight_delta_pct: -15.0,
    shelf_price: 4.99,
    unit_price_display: 0.5871,
    unit_label: "$/oz",
    unit_price_inflation_pct: 17.65,
    p90_anomaly: true,
    observed_at: "2026-11-28",
  },
  {
    id: "sku-hl-002",
    name: "Harborlight Whole Oat Beverage",
    brand: "Harborlight Dairy",
    retailer: "Lakeview Mart",
    category: "dairy",
    old_size: "64.0 fl oz",
    new_size: "52.0 fl oz",
    weight_delta_pct: -18.75,
    shelf_price: 4.49,
    unit_price_display: 0.0029,
    unit_label: "$/ml",
    unit_price_inflation_pct: 23.08,
    p90_anomaly: true,
    observed_at: "2026-11-29",
  },
  {
    id: "sku-cf-003",
    name: "Copperfield Ultra Quilted Bath Tissue",
    brand: "Copperfield Goods",
    retailer: "Pinecrest Market",
    category: "household",
    old_size: "244 sheets",
    new_size: "208 sheets",
    weight_delta_pct: -14.75,
    shelf_price: 12.49,
    unit_price_display: 0.06,
    unit_label: "$/count",
    unit_price_inflation_pct: 17.31,
    p90_anomaly: true,
    observed_at: "2026-11-27",
  },
  {
    id: "sku-br-004",
    name: "Briarwood Cold Brew Concentrate",
    brand: "Briarwood Roasters",
    retailer: "Cedarline Grocers",
    category: "beverages",
    old_size: "32.0 fl oz",
    new_size: "28.0 fl oz",
    weight_delta_pct: -12.5,
    shelf_price: 6.79,
    unit_price_display: 0.0082,
    unit_label: "$/ml",
    unit_price_inflation_pct: 14.29,
    p90_anomaly: true,
    observed_at: "2026-11-30",
  },
  {
    id: "sku-md-005",
    name: "Meadowlark Botanical Dish Liquid",
    brand: "Meadowlark Home",
    retailer: "Lakeview Mart",
    category: "household",
    old_size: "19.4 fl oz",
    new_size: "18.0 fl oz",
    weight_delta_pct: -7.22,
    shelf_price: 3.99,
    unit_price_display: 0.0075,
    unit_label: "$/ml",
    unit_price_inflation_pct: 7.78,
    p90_anomaly: false,
    observed_at: "2026-11-26",
  },
  {
    id: "sku-sr-006",
    name: "Sunridge Mint Fluoride Toothpaste",
    brand: "Sunridge Care",
    retailer: "Cedarline Grocers",
    category: "personal care",
    old_size: "6.0 oz",
    new_size: "5.4 oz",
    weight_delta_pct: -10.0,
    shelf_price: 4.29,
    unit_price_display: 0.7944,
    unit_label: "$/oz",
    unit_price_inflation_pct: 11.11,
    p90_anomaly: true,
    observed_at: "2026-11-25",
  },
  {
    id: "sku-al-007",
    name: "Alderbrook Crisp Pretzel Twists",
    brand: "Alderbrook Bakery",
    retailer: "Pinecrest Market",
    category: "snacks",
    old_size: "16.0 oz",
    new_size: "14.2 oz",
    weight_delta_pct: -11.25,
    shelf_price: 3.79,
    unit_price_display: 0.2669,
    unit_label: "$/oz",
    unit_price_inflation_pct: 12.68,
    p90_anomaly: false,
    observed_at: "2026-11-24",
  },
  {
    id: "sku-cr-008",
    name: "Cresthaven Greek Strained Yogurt",
    brand: "Cresthaven Creamery",
    retailer: "Lakeview Mart",
    category: "dairy",
    old_size: "32.0 oz",
    new_size: "28.0 oz",
    weight_delta_pct: -12.5,
    shelf_price: 5.99,
    unit_price_display: 0.2139,
    unit_label: "$/oz",
    unit_price_inflation_pct: 14.29,
    p90_anomaly: true,
    observed_at: "2026-11-29",
  },
];

export const DEFAULT_CASE_ORDER = [...FICTIONAL_PRODUCTS].sort(
  (left, right) => right.unit_price_inflation_pct - left.unit_price_inflation_pct,
);

export function getAllProductIds(): string[] {
  return FICTIONAL_PRODUCTS.map((product) => product.id);
}

export function buildMockWallOfShame(): WallOfShameResponse {
  return {
    is_sample: true,
    freshness: SAMPLE_FRESHNESS,
    items: FICTIONAL_PRODUCTS,
  };
}

export function buildMockInspector(productId: string): ProductInspectorResponse | null {
  const product = FICTIONAL_PRODUCTS.find((p) => p.id === productId);
  if (!product) return null;

  const seed = Array.from(productId).reduce((acc, ch) => acc + ch.charCodeAt(0) * 31, 42);
  const rand = mulberry32(seed);
  const current = product.unit_price_display;

  const historyDays = ["2026-10-18", "2026-10-25", "2026-11-01", "2026-11-08", "2026-11-15", "2026-11-22", "2026-11-29"];
  const history: HistoryPoint[] = historyDays.map((day, idx) => {
    const shrunk = idx >= 4;
    const isLatest = idx === historyDays.length - 1;
    const noise = isLatest ? 0 : (rand() - 0.5) * 0.02;
    const factor = shrunk ? 1.0 + noise : 1.0 / (1 + product.unit_price_inflation_pct / 100) + noise;
    return {
      date: day,
      unit_price: isLatest ? Number(current.toFixed(4)) : Number((current * factor).toFixed(4)),
      shelf_price: product.shelf_price,
      size_label: shrunk ? product.new_size : product.old_size,
    };
  });

  const forecastDates = [
    "2026-12-03",
    "2026-12-05",
    "2026-12-07",
    "2026-12-09",
    "2026-12-11",
    "2026-12-13",
    "2026-12-16",
  ];
  const forecast_14d: ForecastPoint[] = forecastDates.map((day, idx) => {
    const drift = idx * 0.004;
    const p50 = Number((current * (product.p90_anomaly ? 0.94 - drift : 1.01 + drift * 0.3)).toFixed(4));
    const spread = current * (0.045 + idx * 0.004);
    return {
      date: day,
      p10: Number(Math.max(0.0005, p50 - spread).toFixed(4)),
      p50,
      p90: Number((p50 + spread).toFixed(4)),
    };
  });

  const baseValue = Number((current * 0.83).toFixed(4));
  const macroPush = Number((current * 0.035).toFixed(4));
  const shrinkPush = Number((current * 0.105).toFixed(4));
  const repricing = Number((Number(current.toFixed(4)) - baseValue - macroPush - shrinkPush).toFixed(4));
  const predictedUnitPrice = Number((baseValue + macroPush + shrinkPush + repricing).toFixed(4));

  return {
    is_sample: true,
    freshness: SAMPLE_FRESHNESS,
    product,
    verdict: product.p90_anomaly ? "WAIT" : "BUY",
    drop_probability: product.p90_anomaly ? 0.74 : 0.24,
    expected_savings_pct: product.p90_anomaly ? 8.4 : 1.9,
    history,
    forecast_14d,
    shap: {
      base_value: baseValue,
      macro_cost_push: macroPush,
      package_shrinkage: shrinkPush,
      retailer_repricing: repricing,
      predicted_unit_price: predictedUnitPrice,
    },
  };
}

export function buildMockMacroHealth(): MacroHealthResponse {
  return {
    is_sample: true,
    freshness: SAMPLE_FRESHNESS,
    series: [
      { month: "2026-05", cpi_food_yoy: 2.4, ppi_finished_yoy: 3.1, real_shelf_inflation_yoy: 5.2 },
      { month: "2026-06", cpi_food_yoy: 2.5, ppi_finished_yoy: 3.6, real_shelf_inflation_yoy: 5.8 },
      { month: "2026-07", cpi_food_yoy: 2.6, ppi_finished_yoy: 4.0, real_shelf_inflation_yoy: 6.4 },
      { month: "2026-08", cpi_food_yoy: 2.7, ppi_finished_yoy: 4.2, real_shelf_inflation_yoy: 7.1 },
      { month: "2026-09", cpi_food_yoy: 2.8, ppi_finished_yoy: 4.5, real_shelf_inflation_yoy: 7.9 },
      { month: "2026-10", cpi_food_yoy: 2.9, ppi_finished_yoy: 4.1, real_shelf_inflation_yoy: 8.3 },
    ],
    mlops: {
      model_version: "lgbm-cqr-sample-v0",
      pinball_loss_mean: 0.0184,
      cqr_coverage_pct: 82.5,
      wilson_ci_low_pct: 78.1,
      wilson_ci_high_pct: 86.2,
      target_coverage_pct: 80.0,
      drift_status: "stable",
      last_trained_utc: "2026-11-30T06:00:00Z",
    },
  };
}
