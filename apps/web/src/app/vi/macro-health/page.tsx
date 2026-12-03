import type { Metadata } from "next";
import { MacroHealthView } from "@/components/MacroHealthView";
import { buildLocaleAlternates } from "@/i18n/routes";
import { getMacroHealth, getMeasuredModelHealth } from "@/lib/apiClient";

export const metadata: Metadata = {
  title: "Dữ liệu vĩ mô và đánh giá mô hình",
  description: "So sánh dữ liệu giá mẫu với CPI và PPI, cùng các chỉ số đánh giá mô hình.",
  alternates: buildLocaleAlternates("/macro-health", "vi"),
};

export default async function VietnameseMacro() {
  const [data, health] = await Promise.all([getMacroHealth().catch(() => null), getMeasuredModelHealth()]);
  const report = health.status === "ready" ? health.report : null;
  const percent = (value: number) => new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 1 }).format(value * 100);
  const measured = <section id="measured-health" className="panel space-y-2 p-4" aria-labelledby="measured-health-title">
    <h2 id="measured-health-title" className="font-serif text-lg">{report?.is_synthetic ? "Đánh giá mô hình trên dữ liệu tổng hợp" : "Kết quả đánh giá mô hình"}</h2>
    {report ? <>
      <p className="text-xs text-[var(--muted)]">Mô hình {report.model_version}. {report.evaluation_count} dự báo đã có kết quả.</p>
      <p className="text-xs">Độ bao phủ {percent(report.empirical_coverage)}%. Khoảng Wilson từ {percent(report.wilson_ci_low)}% đến {percent(report.wilson_ci_high)}%.</p>
      {report.coverage_alert ? <p className="text-xs text-[var(--alert)]">Cảnh báo độ bao phủ</p> : null}
      <p className="text-xs text-[var(--muted)]">{report.data_drift_detected === null ? "Chưa đánh giá thay đổi dữ liệu." : report.data_drift_detected ? "Phát hiện thay đổi dữ liệu." : "Chưa phát hiện thay đổi dữ liệu."}</p>
    </> : <p role="status" className="text-xs text-[var(--muted)]">Chưa có kết quả đánh giá mô hình.</p>}
  </section>;
  return data ? <MacroHealthView data={data} measured={measured} /> : measured;
}
