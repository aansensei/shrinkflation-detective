"use client";

import { useI18n } from "@/i18n/context";

import { useCallback, useEffect, useState } from "react";
import { LocalizedLink as Link } from "@/i18n/LocalizedLink";
import { DataStatePanel } from "@/components/DataStatePanel";
import { Icon } from "@/components/Icon";

type HistoryStatus = {
  status: "connected" | "unavailable" | "not_configured";
  catalog_products?: number | null;
  saved_observations?: number | null;
  scrape_days?: number | null;
  latest_scrape_date?: string | null;
  bronze_payloads?: number | null;
  message: string;
};

const EXPLICIT_API_BASE = (
  process.env.NEXT_PUBLIC_API_BASE_URL ||
  process.env.NEXT_PUBLIC_API_URL ||
  ""
).replace(/\/$/, "");

const IS_STATIC_EXPORT = Boolean(process.env.NEXT_PUBLIC_BASE_PATH);
const USE_MOCK = process.env.NEXT_PUBLIC_USE_MOCK_DATA !== "false";

function resolveHistoryEndpoint(): string | null {
  if (EXPLICIT_API_BASE) {
    if (EXPLICIT_API_BASE.endsWith("/api/v1")) {
      return `${EXPLICIT_API_BASE}/history/status`;
    }
    return `${EXPLICIT_API_BASE}/api/v1/history/status`;
  }
  if (!IS_STATIC_EXPORT && !USE_MOCK) {
    return "http://127.0.0.1:8000/api/v1/history/status";
  }
  return null;
}

const STATIC_PREVIEW_STATUS: HistoryStatus = {
  status: "not_configured",
  message:
    "No live API address is configured for this static preview. Public price histories remain available under History, and fictional sample cases remain in the secondary lab.",
};

export function PriceHistoryStatus() {
  const { t: translate, locale, formatNumber } = useI18n();
  const endpoint = resolveHistoryEndpoint();
  const [status, setStatus] = useState<HistoryStatus | null>(
    endpoint === null ? STATIC_PREVIEW_STATUS : null,
  );
  const [loading, setLoading] = useState(endpoint !== null);

  const loadStatus = useCallback(async (signal?: AbortSignal) => {
    if (!endpoint) {
      setStatus(STATIC_PREVIEW_STATUS);
      setLoading(false);
      return;
    }

    setLoading(true);
    try {
      const response = await fetch(endpoint, { cache: "no-store", signal });
      if (!response.ok) {
        setStatus({
          status: "unavailable",
          message: `The history status endpoint returned HTTP ${response.status}.`,
        });
        return;
      }
      const value = (await response.json()) as HistoryStatus;
      setStatus(value);
    } catch {
      if (!signal?.aborted) {
        setStatus({
          status: "unavailable",
          message: "The saved price history could not be reached from this browser.",
        });
      }
    } finally {
      if (!signal?.aborted) {
        setLoading(false);
      }
    }
  }, [endpoint]);

  useEffect(() => {
    if (!endpoint) return;
    const controller = new AbortController();
    void loadStatus(controller.signal);
    return () => controller.abort();
  }, [endpoint, loadStatus]);

  if (loading && !status) {
    return (
      <DataStatePanel
        state="loading"
        title={translate("history.loadingTitle")}
        description={translate("history.loadingDesc")}
      />
    );
  }

  if (!status || status.status === "not_configured") {
    return (
      <div className="space-y-4">
        <DataStatePanel
          state="empty"
          title={translate("history.notConfiguredTitle")}
          description={locale === "vi" ? translate("history.notConfiguredDesc") : (status?.message ?? STATIC_PREVIEW_STATUS.message)}
        />
        <div className="panel-tint p-4 text-xs leading-5 text-[var(--muted)] sm:p-5">
          <p className="font-medium text-[var(--ink)]">{translate("history.connectedExplainHeading")}</p>
          <p className="mt-1 max-w-[68ch]">
            {translate("history.connectedExplainBody")}
          </p>
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <Link href="/wall" className="btn-flat">
              <span>{translate("history.ctaWall")}</span>
              <Icon name="arrowRight" size={16} />
            </Link>
          </div>
        </div>
      </div>
    );
  }

  if (status.status !== "connected") {
    return (
      <DataStatePanel
        state="stale"
        title={translate("history.unavailableTitle")}
        description={status.message}
        onRetry={() => void loadStatus()}
      />
    );
  }

  const metrics = [
    { label: translate("history.metric.catalogProducts"), value: status.catalog_products },
    { label: translate("history.metric.savedObservations"), value: status.saved_observations },
    { label: translate("history.metric.scrapeDays"), value: status.scrape_days },
    { label: translate("history.metric.rawBatches"), value: status.bronze_payloads },
  ];

  return (
    <div className="space-y-4">
      <div className="panel flex flex-wrap items-center justify-between gap-3 px-4 py-3">
        <div className="flex flex-wrap items-center gap-2.5 text-xs">
          <span className="inline-flex items-center gap-1.5 rounded-[2px] border border-[var(--hairline-strong)] bg-[var(--surface-2)] px-2.5 py-1 font-medium text-[var(--aqua-deep)]">
            <Icon name="check" size={14} />
            <span>{translate("history.connectedBadge")}</span>
          </span>
          <span className="text-[var(--muted)]">
            {translate("history.latestScrape", {date: status.latest_scrape_date ?? translate("history.notAvailable")})}
          </span>
        </div>
        <button
          type="button"
          onClick={() => void loadStatus()}
          disabled={loading}
          className="btn-flat"
        >
          <Icon name="reset" size={16} />
          <span>{translate(loading ? "history.refreshing" : "history.refresh")}</span>
        </button>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {metrics.map(({ label, value }) => (
          <div className="panel min-w-0 p-5" key={label}>
            <p className="text-xs font-medium text-[var(--muted)]">{label}</p>
            <p className="num mt-2 text-2xl font-medium text-[var(--aqua-deep)]">
              {value == null ? translate("history.notInitialized") : formatNumber(value)}
            </p>
          </div>
        ))}
      </div>

      <p className="text-xs text-[var(--muted)]">
        {translate("history.liveFootnote")}
      </p>
    </div>
  );
}
