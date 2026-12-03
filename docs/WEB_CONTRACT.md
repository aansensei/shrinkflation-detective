# Web artifact contract

Generated with `python -m scripts.render_web_contract`.

Both endpoints return HTTP 200 for application readiness states. Use reason_code
for localization. The message field is a human-readable fallback. All numbers
below are invented contract examples. A false sample flag illustrates the
production response shape and does not assert a production artifact exists.

| Reason code | Meaning |
| --- | --- |
| artifact_available | A validated artifact can be displayed. |
| synthetic_artifact | A validated fictional artifact needs a visible sample label. |
| artifact_missing | No artifact was supplied. |
| artifact_invalid | An artifact failed validation. |
| artifact_not_yet_available | The artifact issue time is after the current time. |
| artifact_expired | The artifact is past its validity window. |

## GET /api/v1/forecasts/{product_id}

### Schema

```json
{
  "$defs": {
    "ConformalInterval": {
      "additionalProperties": false,
      "description": "Conformal interval endpoints and the underlying model's median forecast.\n\nEndpoint names retain the model interface; calibration controls joint interval\ncoverage, not the individual tail probabilities or a complete predictive CDF.",
      "properties": {
        "p10": {
          "title": "P10",
          "type": "number"
        },
        "p50": {
          "title": "P50",
          "type": "number"
        },
        "p90": {
          "title": "P90",
          "type": "number"
        },
        "conformity_adjustment": {
          "title": "Conformity Adjustment",
          "type": "number"
        },
        "target_coverage": {
          "title": "Target Coverage",
          "type": "number"
        }
      },
      "required": [
        "p10",
        "p50",
        "p90",
        "conformity_adjustment",
        "target_coverage"
      ],
      "title": "ConformalInterval",
      "type": "object"
    },
    "ForecastArtifact": {
      "additionalProperties": false,
      "properties": {
        "product_id": {
          "minLength": 1,
          "title": "Product Id",
          "type": "string"
        },
        "model_version": {
          "minLength": 1,
          "title": "Model Version",
          "type": "string"
        },
        "forecast_at": {
          "format": "date-time",
          "title": "Forecast At",
          "type": "string"
        },
        "target_at": {
          "format": "date-time",
          "title": "Target At",
          "type": "string"
        },
        "currency": {
          "pattern": "^[A-Z]{3}$",
          "title": "Currency",
          "type": "string"
        },
        "base_unit": {
          "enum": [
            "g",
            "ml",
            "ct"
          ],
          "title": "Base Unit",
          "type": "string"
        },
        "is_sample": {
          "title": "Is Sample",
          "type": "boolean"
        },
        "interval": {
          "$ref": "#/$defs/ConformalInterval"
        }
      },
      "required": [
        "product_id",
        "model_version",
        "forecast_at",
        "target_at",
        "currency",
        "base_unit",
        "is_sample",
        "interval"
      ],
      "title": "ForecastArtifact",
      "type": "object"
    }
  },
  "properties": {
    "status": {
      "enum": [
        "ready",
        "not_ready"
      ],
      "title": "Status",
      "type": "string"
    },
    "reason_code": {
      "enum": [
        "artifact_available",
        "synthetic_artifact",
        "artifact_missing",
        "artifact_invalid",
        "artifact_not_yet_available",
        "artifact_expired"
      ],
      "title": "Reason Code",
      "type": "string"
    },
    "product_id": {
      "title": "Product Id",
      "type": "string"
    },
    "forecast": {
      "anyOf": [
        {
          "$ref": "#/$defs/ForecastArtifact"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "message": {
      "title": "Message",
      "type": "string"
    }
  },
  "required": [
    "status",
    "reason_code",
    "product_id",
    "message"
  ],
  "title": "ForecastResponse",
  "type": "object"
}
```

### Ready

```json
{
  "status": "ready",
  "reason_code": "artifact_available",
  "product_id": "fixture-001",
  "forecast": {
    "product_id": "fixture-001",
    "model_version": "example-v1",
    "forecast_at": "2026-01-01T00:00:00Z",
    "target_at": "2026-01-15T00:00:00Z",
    "currency": "USD",
    "base_unit": "g",
    "is_sample": false,
    "interval": {
      "p10": 0.02,
      "p50": 0.03,
      "p90": 0.04,
      "conformity_adjustment": 0.001,
      "target_coverage": 0.8
    }
  },
  "message": "Artifact available."
}
```

### Synthetic

```json
{
  "status": "ready",
  "reason_code": "synthetic_artifact",
  "product_id": "fixture-001",
  "forecast": {
    "product_id": "fixture-001",
    "model_version": "example-v1",
    "forecast_at": "2026-01-01T00:00:00Z",
    "target_at": "2026-01-15T00:00:00Z",
    "currency": "USD",
    "base_unit": "g",
    "is_sample": true,
    "interval": {
      "p10": 0.02,
      "p50": 0.03,
      "p90": 0.04,
      "conformity_adjustment": 0.001,
      "target_coverage": 0.8
    }
  },
  "message": "Artifact available."
}
```

### Not ready

```json
{
  "status": "not_ready",
  "reason_code": "artifact_missing",
  "product_id": "fixture-001",
  "forecast": null,
  "message": "Artifact unavailable."
}
```

## GET /api/v1/model/health

### Schema

```json
{
  "$defs": {
    "ModelHealthReport": {
      "description": "Rolling coverage and drift diagnostics surfaced on the MLOps Health screen.",
      "properties": {
        "model_version": {
          "title": "Model Version",
          "type": "string"
        },
        "evaluated_at_utc": {
          "format": "date-time",
          "title": "Evaluated At Utc",
          "type": "string"
        },
        "pinball_loss_mean": {
          "title": "Pinball Loss Mean",
          "type": "number"
        },
        "empirical_coverage": {
          "title": "Empirical Coverage",
          "type": "number"
        },
        "wilson_ci_low": {
          "title": "Wilson Ci Low",
          "type": "number"
        },
        "wilson_ci_high": {
          "title": "Wilson Ci High",
          "type": "number"
        },
        "coverage_alert": {
          "title": "Coverage Alert",
          "type": "boolean"
        },
        "data_drift_detected": {
          "anyOf": [
            {
              "type": "boolean"
            },
            {
              "type": "null"
            }
          ],
          "title": "Data Drift Detected"
        },
        "drifted_features": {
          "items": {
            "type": "string"
          },
          "title": "Drifted Features",
          "type": "array"
        },
        "evaluation_count": {
          "title": "Evaluation Count",
          "type": "integer"
        },
        "is_synthetic": {
          "title": "Is Synthetic",
          "type": "boolean"
        }
      },
      "required": [
        "model_version",
        "evaluated_at_utc",
        "pinball_loss_mean",
        "empirical_coverage",
        "wilson_ci_low",
        "wilson_ci_high",
        "coverage_alert",
        "data_drift_detected",
        "drifted_features",
        "evaluation_count",
        "is_synthetic"
      ],
      "title": "ModelHealthReport",
      "type": "object"
    }
  },
  "properties": {
    "status": {
      "enum": [
        "ready",
        "not_ready"
      ],
      "title": "Status",
      "type": "string"
    },
    "reason_code": {
      "enum": [
        "artifact_available",
        "synthetic_artifact",
        "artifact_missing",
        "artifact_invalid",
        "artifact_not_yet_available",
        "artifact_expired"
      ],
      "title": "Reason Code",
      "type": "string"
    },
    "report": {
      "anyOf": [
        {
          "$ref": "#/$defs/ModelHealthReport"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "message": {
      "title": "Message",
      "type": "string"
    }
  },
  "required": [
    "status",
    "reason_code",
    "message"
  ],
  "title": "ModelHealthResponse",
  "type": "object"
}
```

### Ready

```json
{
  "status": "ready",
  "reason_code": "artifact_available",
  "report": {
    "model_version": "example-v1",
    "evaluated_at_utc": "2026-01-01T00:00:00Z",
    "pinball_loss_mean": 0.003,
    "empirical_coverage": 0.8,
    "wilson_ci_low": 0.7,
    "wilson_ci_high": 0.88,
    "coverage_alert": false,
    "data_drift_detected": null,
    "drifted_features": [],
    "evaluation_count": 100,
    "is_synthetic": false
  },
  "message": "Artifact available."
}
```

### Synthetic

```json
{
  "status": "ready",
  "reason_code": "synthetic_artifact",
  "report": {
    "model_version": "example-v1",
    "evaluated_at_utc": "2026-01-01T00:00:00Z",
    "pinball_loss_mean": 0.003,
    "empirical_coverage": 0.8,
    "wilson_ci_low": 0.7,
    "wilson_ci_high": 0.88,
    "coverage_alert": false,
    "data_drift_detected": null,
    "drifted_features": [],
    "evaluation_count": 100,
    "is_synthetic": true
  },
  "message": "Artifact available."
}
```

### Not ready

```json
{
  "status": "not_ready",
  "reason_code": "artifact_missing",
  "report": null,
  "message": "Artifact unavailable."
}
```
