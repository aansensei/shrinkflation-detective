import type { Metadata } from "next";
import { buildLocaleAlternates } from "@/i18n/routes";
import { MacroHealthView } from "@/components/MacroHealthView";
import { getMacroHealth, getMeasuredModelHealth } from "@/lib/apiClient";

export const metadata: Metadata = {
  alternates: buildLocaleAlternates("/macro-health", "en"),
  title: "Macro Health and Calibration",
  description:
    "Compares unit-adjusted shelf inflation against Food at Home CPI and Finished Goods PPI alongside Conformalized Quantile Regression coverage and drift checks.",
};

export default async function MacroHealthPage() {
  const [data, health] = await Promise.all([
    getMacroHealth().catch(() => null),
    getMeasuredModelHealth(),
  ]);
  const report = health.status === "ready" ? health.report : null;
  const measured = (
    <section id="measured-health" className="panel space-y-2 p-4" aria-labelledby="measured-health-title">
        <h2 id="measured-health-title" className="font-serif text-lg text-[var(--ink)]">
          {report?.is_synthetic ? "Synthetic model evaluation" : "Measured model health"}
        </h2>
        {report ? (
          <>
            <p className="wrap-break-word text-xs text-[var(--muted)]">
              Model {report.model_version}. {report.evaluation_count} resolved forecasts.
            </p>
            <p className="text-xs">
              Coverage {(report.empirical_coverage * 100).toFixed(1)}%. Wilson interval {" "}
              {(report.wilson_ci_low * 100).toFixed(1)}% to {(report.wilson_ci_high * 100).toFixed(1)}%.
            </p>
            {report.coverage_alert && <p className="text-xs text-[var(--alert)]">Coverage alert</p>}
            <p className="text-xs text-[var(--muted)]">
              {report.data_drift_detected === null ? "Drift has not been evaluated." :
                report.data_drift_detected ? "Drift detected." : "No drift detected."}
            </p>
          </>
        ) : (
          <p role="status" className="text-xs text-[var(--muted)]">
            No measured model health is available.
          </p>
        )}
      </section>
  );
  return data ? <MacroHealthView data={data} measured={measured} /> : measured;
}
