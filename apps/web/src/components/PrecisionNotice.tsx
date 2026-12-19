"use client";

import { useEffect, useState } from "react";
import { useI18n } from "@/i18n/context";
import { withBasePath } from "@/lib/basePath";
import { fetchText } from "@/lib/fetchText";
import { isPublicPrecision, type PublicPrecision } from "@/lib/packageSizePrecision";
import type { PackageSizeStudy } from "@/lib/packageSizeStudy";

export function PrecisionNotice({ study, method = false }: {
  study: PackageSizeStudy; method?: boolean;
}) {
  const { t, formatNumber } = useI18n();
  const [artifact, setArtifact] = useState<PublicPrecision | null>(null);
  const { zip_sha256: zip, verification_sample_size: sample } = study.provenance;
  const total = study.headline.total_reductions + study.headline.total_enlargements;
  useEffect(() => {
    const controller = new AbortController();
    fetchText(withBasePath("/data/package-size-precision.json"), { signal: controller.signal })
      .then((raw) => JSON.parse(raw) as unknown)
      .then((payload) => {
        if (!controller.signal.aborted && isPublicPrecision(payload, zip, sample, total)) {
          setArtifact(payload);
        }
      })
      .catch(() => { /* Failed artifact validation leaves precision unavailable in this view. */ });
    return () => controller.abort();
  }, [zip, sample, total]);

  const sampleSize = formatNumber(sample);
  if (!artifact || !isPublicPrecision(artifact, zip, sample, total)) {
    return <span data-precision-status="unmeasured">{t(
      method ? "methodStudy.limit4Body" : "study.headline.precisionNotice", { sampleSize },
    )}</span>;
  }
  const { unsure_wrong: wrong, unsure_correct: correct } = artifact.scenarios;
  const pct = (value: number) => formatNumber(value, { maximumFractionDigits: 2 });
  return <span data-precision-status="measured">{t(
    method ? "methodStudy.precisionMeasured" : "study.headline.precisionMeasured", {
      sampleSize, wrong: pct(wrong.precision_pct), wrongLow: pct(wrong.ci_low),
      wrongHigh: pct(wrong.ci_high), correct: pct(correct.precision_pct),
      correctLow: pct(correct.ci_low), correctHigh: pct(correct.ci_high),
    },
  )}</span>;
}
