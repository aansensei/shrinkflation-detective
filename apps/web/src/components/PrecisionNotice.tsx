"use client";

import { usePublishedPrecision } from "@/components/usePublishedPrecision";
import { useI18n } from "@/i18n/context";
import type { PackageSizeStudy } from "@/lib/packageSizeStudy";

export function PrecisionNotice({ study, method = false }: {
  study: PackageSizeStudy; method?: boolean;
}) {
  const { t, formatNumber } = useI18n();
  const artifact = usePublishedPrecision(study);

  if (!artifact) {
    const sampleSize = formatNumber(study.provenance.verification_sample_size);
    return <span data-precision-status="unmeasured">{t(
      method ? "methodStudy.limit4Body" : "study.headline.precisionNotice", { sampleSize },
    )}</span>;
  }
  const { unsure_wrong: wrong, unsure_correct: correct } = artifact.scenarios;
  const pct = (value: number) => formatNumber(value, { maximumFractionDigits: 2 });
  return <span data-precision-status="measured">{t(
    method ? "methodStudy.precisionMeasured" : "study.headline.precisionMeasured", {
      sampleSize: formatNumber(artifact.sample_size), wrong: pct(wrong.precision_pct),
      wrongLow: pct(wrong.ci_low), wrongHigh: pct(wrong.ci_high),
      correct: pct(correct.precision_pct), correctLow: pct(correct.ci_low),
      correctHigh: pct(correct.ci_high),
    },
  )}{"waves" in artifact ? " " + t("study.precision.waves", {
    firstUnsure: formatNumber(artifact.waves.first.unsure),
    firstSize: formatNumber(artifact.waves.first.sample_size),
    secondUnsure: formatNumber(artifact.waves.second.unsure),
    secondSize: formatNumber(artifact.waves.second.sample_size),
    opened: formatNumber(artifact.waves.second.records_opened),
    regraded: formatNumber(artifact.waves.second.regraded),
  }) : null}</span>;
}
