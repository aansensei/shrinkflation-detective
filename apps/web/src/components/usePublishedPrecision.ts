"use client";

import { useEffect, useState } from "react";
import { withBasePath } from "@/lib/basePath";
import { fetchText } from "@/lib/fetchText";
import {
  isCombinedPrecision, isPublicPrecision, type CombinedPrecision, type PublicPrecision,
} from "@/lib/packageSizePrecision";
import type { PackageSizeStudy } from "@/lib/packageSizeStudy";

/** The two wave aggregate when it validates, otherwise the first wave file, otherwise null. */
export function usePublishedPrecision(
  study: PackageSizeStudy,
): PublicPrecision | CombinedPrecision | null {
  const [artifact, setArtifact] = useState<PublicPrecision | CombinedPrecision | null>(null);
  const { zip_sha256: zip, verification_sample_size: sample } = study.provenance;
  const total = study.headline.total_reductions + study.headline.total_enlargements;
  useEffect(() => {
    const controller = new AbortController();
    const load = (name: string) =>
      fetchText(withBasePath(`/data/${name}.json`), { signal: controller.signal })
        .then((raw) => JSON.parse(raw) as unknown)
        .catch(() => null);
    void (async () => {
      let payload = await load("package-size-precision-combined");
      if (!isCombinedPrecision(payload, zip, sample, total)) {
        payload = await load("package-size-precision");
        if (!isPublicPrecision(payload, zip, sample, total)) return;
      }
      if (!controller.signal.aborted) setArtifact(payload as PublicPrecision | CombinedPrecision);
    })();
    return () => controller.abort();
  }, [zip, sample, total]);
  return artifact;
}
