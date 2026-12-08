"use client";

import { useEffect, useMemo, useState } from "react";
import { Icon } from "@/components/Icon";
import { BlindReviewStudy } from "@/components/matching/BlindReviewStudy";
import { ReviewWorkbench } from "@/components/matching/ReviewWorkbench";
import { useI18n } from "@/i18n/context";
import { withBasePath } from "@/lib/basePath";
import {
  isMatchingQueueArtifact,
  matchingQueueLoadState,
  type MatchingDecisionState,
  type MatchingQueueArtifact,
} from "@/lib/matchingQueue";

const fieldClass =
  "min-h-[44px] w-full min-w-0 rounded-xl border border-[var(--hairline-strong)] bg-[var(--surface)] px-3 py-2 text-base text-[var(--ink)]";

async function sha256HexFromText(text: string): Promise<string | null> {
  if (typeof crypto === "undefined" || !crypto.subtle) return null;
  try {
    const bytes = new TextEncoder().encode(text);
    const digest = await crypto.subtle.digest("SHA-256", bytes);
    return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
  } catch {
    return null;
  }
}

export function MatchingQueueLab() {
  const { t, formatNumber, formatDate } = useI18n();
  const [artifact, setArtifact] = useState<MatchingQueueArtifact | null>(null);
  const [artifactSha256, setArtifactSha256] = useState<string | null>(null);
  const [loadState, setLoadState] = useState<"loading" | "ready" | "expired" | "unavailable">("loading");
  const [filterState, setFilterState] = useState<"all" | MatchingDecisionState>("all");
  const [visible, setVisible] = useState(12);

  useEffect(() => {
    const controller = new AbortController();
    fetch(withBasePath("/matching-queue.json"), { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error("Queue unavailable");
        const rawText = await response.text();
        const value = JSON.parse(rawText) as unknown;
        if (!isMatchingQueueArtifact(value)) {
          throw new Error("Invalid queue artifact");
        }
        const state = matchingQueueLoadState(value);
        const hash = state === "ready" ? await sha256HexFromText(rawText) : null;
        if (controller.signal.aborted) return;
        setArtifact(state === "ready" ? value : null);
        setArtifactSha256(state === "ready" ? hash : null);
        setLoadState(state);
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setArtifact(null);
          setArtifactSha256(null);
          setLoadState("unavailable");
        }
      });
    return () => controller.abort();
  }, []);

  const filteredItems = useMemo(() => {
    if (!artifact) return [];
    if (filterState === "all") return artifact.items;
    return artifact.items.filter((item) => item.decision_state === filterState);
  }, [artifact, filterState]);

  return (
    <>
      <section
        id="matching-queue-lab"
        className="space-y-4 rounded-2xl border border-[var(--hairline-strong)] bg-[var(--surface)] p-4 sm:p-6"
        aria-labelledby="matching-queue-title"
      >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <h2 id="matching-queue-title" className="font-serif text-2xl font-semibold">
              {t("matchingLab.title")}
            </h2>
            <span className="rounded-full border border-[var(--warn)]/60 bg-[var(--surface-2)] px-2.5 py-0.5 text-xs font-semibold text-[var(--ink)]">
              {t("matchingLab.experimentalBadge")}
            </span>
          </div>
          <p className="max-w-[74ch] text-sm leading-6 text-[var(--muted)]">
            {t("matchingLab.intro")}
          </p>
        </div>
      </div>

      <p className="rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] px-3.5 py-2.5 text-xs leading-5 text-[var(--muted)]">
        {t("matchingLab.safetyBoundary")}
      </p>

      {loadState === "loading" && (
        <p role="status" className="text-sm text-[var(--muted)]">
          {t("matchingLab.loading")}
        </p>
      )}

      {(loadState === "unavailable" || loadState === "expired") && (
        <div
          role="status"
          className="rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-4 space-y-2"
        >
          <p className="text-sm font-semibold text-[var(--ink)]">
            {t(loadState === "expired" ? "matchingLab.expiredTitle" : "matchingLab.unavailableTitle")}
          </p>
          <p className="text-xs leading-5 text-[var(--muted)]">
            {t("matchingLab.unavailableBody")}
          </p>
        </div>
      )}

      {loadState === "ready" && artifact && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3">
              <p className="text-xs text-[var(--muted)]">{t("matchingLab.cohortLabel")}</p>
              <p className="num mt-1 text-sm font-semibold text-[var(--ink)]">{artifact.cohort}</p>
              <p className="mt-1 text-[11px] text-[var(--muted)]">
                {artifact.model_version} / {artifact.label_version}
              </p>
            </div>
            <div className="rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3">
              <p className="text-xs text-[var(--muted)]">{t("matchingLab.gateLabel")}</p>
              <p className="mt-1 text-sm font-semibold text-[var(--ink)]">
                {t(`matchingLab.gate.${artifact.gate_status}` as Parameters<typeof t>[0])}
              </p>
              <p className="mt-1 text-[11px] text-[var(--muted)]">
                {t("matchingLab.generatedOn", { date: formatDate(artifact.generated_at) })}
              </p>
            </div>
            <div className="rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3">
              <p className="text-xs text-[var(--muted)]">{t("matchingLab.apLabel")}</p>
              <p className="num mt-1 text-sm font-semibold text-[var(--aqua-deep)]">
                {artifact.evaluation_summary.model_average_precision === null
                  ? "n/a"
                  : formatNumber(artifact.evaluation_summary.model_average_precision, {
                      maximumFractionDigits: 3,
                    })}
              </p>
              <p className="num mt-1 text-[11px] text-[var(--muted)]">
                {t("matchingLab.baselineApLabel", {
                  value:
                    artifact.evaluation_summary.baseline_average_precision === null
                      ? "n/a"
                      : formatNumber(artifact.evaluation_summary.baseline_average_precision, {
                          maximumFractionDigits: 3,
                        }),
                })}
              </p>
            </div>
            <div className="rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3">
              <p className="text-xs text-[var(--muted)]">{t("matchingLab.holdoutSupportLabel")}</p>
              <p className="num mt-1 text-sm font-semibold text-[var(--ink)]">
                {formatNumber(artifact.evaluation_summary.test_pairs)} /{" "}
                {formatNumber(artifact.evaluation_summary.test_families)}
              </p>
              <p className="mt-1 text-[11px] text-[var(--muted)]">
                {t("matchingLab.holdoutSupportNote")}
              </p>
            </div>
          </div>

          {artifact.bundle_id && artifact.capture_id && (
            <div className="rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3 text-xs text-[var(--muted)]">
              <p className="font-semibold text-[var(--ink)]">{t("matchingLab.provenanceLabel")}</p>
              <p className="num mt-1 break-words">
                {t("matchingLab.provenanceDetail", {
                  capture: artifact.capture_id,
                  fetched: artifact.source_fetched_at ? formatDate(artifact.source_fetched_at) : "n/a",
                  bundle: artifact.bundle_id,
                  bundleSha: artifact.bundle_sha256 ? artifact.bundle_sha256.slice(0, 12) : "n/a",
                  scoreKind: artifact.score_kind ?? "uncalibrated_logistic_score",
                })}
              </p>
            </div>
          )}

          {artifact.gate_reasons.length > 0 && (
            <div className="rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3 text-xs text-[var(--muted)]">
              <p className="font-semibold text-[var(--ink)]">{t("matchingLab.gateReasonsTitle")}</p>
              <ul className="mt-1 list-disc space-y-1 pl-5">
                {artifact.gate_reasons.map((reason) => (
                  <li key={reason} className="num">{reason}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="flex flex-wrap items-end justify-between gap-3">
            <label className="min-w-[220px] text-sm">
              {t("matchingLab.filterLabel")}
              <select
                className={fieldClass}
                value={filterState}
                onChange={(e) => {
                  setFilterState(e.target.value as "all" | MatchingDecisionState);
                  setVisible(12);
                }}
              >
                <option value="all">{t("matchingLab.state.all")}</option>
                <option value="priority_review">{t("matchingLab.state.priority_review")}</option>
                <option value="review_needed">{t("matchingLab.state.review_needed")}</option>
                <option value="abstain_unresolved">{t("matchingLab.state.abstain_unresolved")}</option>
                <option value="low_priority">{t("matchingLab.state.low_priority")}</option>
              </select>
            </label>
            <p role="status" className="text-xs text-[var(--muted)]">
              {t("matchingLab.queueCount", { count: formatNumber(filteredItems.length) })}
            </p>
          </div>

          <div className="grid gap-3 md:grid-cols-2">
            {filteredItems.slice(0, visible).map((item) => (
              <article
                key={item.pair_id}
                className="flex min-w-0 flex-col gap-2.5 rounded-xl border border-[var(--hairline)] bg-[var(--surface-2)] p-3.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="rounded-full border border-[var(--hairline-strong)] bg-[var(--surface)] px-2.5 py-0.5 font-semibold text-[var(--ink)]">
                      #{formatNumber(item.rank)} {t(`matchingLab.state.${item.decision_state}` as Parameters<typeof t>[0])}
                    </span>
                    {item.pilot_pair_status && (
                      <span className="rounded-full border border-[var(--hairline)] bg-[var(--surface)] px-2 py-0.5 text-[11px] text-[var(--muted)]">
                        {t(`matchingLab.pilotStatus.${item.pilot_pair_status}` as Parameters<typeof t>[0])}
                      </span>
                    )}
                  </div>
                  <span className="num text-[var(--muted)]">
                    {artifact.probability_calibrated && item.calibrated_probability !== null
                      ? t("matchingLab.calibratedProb", {
                          pct: formatNumber(item.calibrated_probability * 100, {
                            maximumFractionDigits: 1,
                          }),
                        })
                      : t("matchingLab.uncalibratedScore", {
                          score: formatNumber(item.model_score, { maximumFractionDigits: 3 }),
                          base: formatNumber(item.baseline_score, { maximumFractionDigits: 3 }),
                        })}
                  </span>
                </div>

                <div className="grid gap-2 text-xs sm:grid-cols-2">
                  {[item.left, item.right].map((prod) => (
                    <div
                      key={prod.product_id}
                      className="min-w-0 rounded-lg border border-[var(--hairline)] bg-[var(--surface)] p-2.5"
                    >
                      <p className="break-words font-semibold text-[var(--ink)]">{prod.name}</p>
                      <p className="break-words text-[var(--muted)]">
                        {prod.brand ?? t("shop.unknownStore")}
                        {prod.quantity ? ` (${prod.quantity})` : ""}
                      </p>
                      <a
                        className="num mt-1 inline-flex items-center gap-1 text-[var(--aqua-deep)] underline"
                        href={prod.source_url}
                        target="_blank"
                        rel="noreferrer"
                      >
                        <span>{prod.code}</span>
                        <Icon name="externalLink" size={14} />
                      </a>
                    </div>
                  ))}
                </div>

                <p className="text-xs text-[var(--muted)]">
                  <span className="font-semibold text-[var(--ink)]">{t("matchingLab.reasonsLabel")}: </span>
                  {item.reasons.join(", ")}
                </p>

                {item.unresolved_reason && (
                  <p className="text-xs text-[var(--warn)]">
                    {t("matchingLab.unresolvedLabel")}: {item.unresolved_reason}
                  </p>
                )}

                {item.reviewed_label && (
                  <p className="text-xs text-[var(--muted)]">
                    {t("matchingLab.reviewedLabelPrefix")}: {item.reviewed_label}
                  </p>
                )}
              </article>
            ))}
          </div>

          {filteredItems.length > visible && (
            <button
              type="button"
              className="btn-flat"
              onClick={() => setVisible((n) => n + 12)}
            >
              {t("shop.more")}
            </button>
          )}
        </div>
      )}
      </section>

      <ReviewWorkbench
        queueItems={artifact?.items ?? []}
        artifactSha256={artifactSha256}
        sourceStateSha256={artifact?.source_state_sha256 ?? null}
        cohort={artifact?.cohort ?? "US:en:beverages"}
        scoreKind={artifact?.score_kind ?? null}
        unavailableReason={
          loadState === "ready"
            ? null
            : loadState === "loading"
              ? t("matchingLab.loading")
              : t(loadState === "expired" ? "matchingLab.expiredTitle" : "matchingLab.unavailableTitle")
        }
      />

      <BlindReviewStudy />
    </>
  );
}
