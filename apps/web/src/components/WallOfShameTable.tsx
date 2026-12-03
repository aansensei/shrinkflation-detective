"use client";

import { useI18n } from "@/i18n/context";

import { useCallback, useEffect, useMemo, useState } from "react";
import { LocalizedLink as Link } from "@/i18n/LocalizedLink";
import { useRouter } from "next/navigation";
import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  useReactTable,
  type SortingState,
  type Updater,
} from "@tanstack/react-table";
import { DataStatePanel } from "@/components/DataStatePanel";
import { FreshnessChip } from "@/components/FreshnessChip";
import { GlossaryTerm } from "@/components/GlossaryTerm";
import { Icon } from "@/components/Icon";
import { LostPortionGlyph } from "@/components/LostPortionGlyph";
import { formatUnitPrice } from "@/i18n/format";
import type { WallOfShameItem, WallOfShameResponse } from "@/lib/types";

interface WallOfShameTableProps {
  initialData: WallOfShameResponse;
}

const SORTABLE_OPTIONS = [
  { id: "unit_price_inflation_pct", label: "True Unit Inflation", key: "wall.col.trueUnitInflation" },
  { id: "weight_delta_pct", label: "Lost Portion", key: "wall.col.lostPortion" },
  { id: "old_size", label: "Old to New Size", key: "wall.col.oldToNew" },
  { id: "shelf_price", label: "Shelf Price", key: "tape.col.shelfPrice" },
  { id: "name", label: "Product", key: "wall.col.product" },
  { id: "p90_anomaly", label: "P90 Anomaly", key: "wall.col.p90Anomaly" },
] as const;

type SortColumnId = (typeof SORTABLE_OPTIONS)[number]["id"];

const DEFAULT_SORT_ID: SortColumnId = "unit_price_inflation_pct";
const DEFAULT_SORT_DESC = true;

function isSortColumnId(value: string | null): value is SortColumnId {
  if (!value) return false;
  return SORTABLE_OPTIONS.some((option) => option.id === value);
}

const columnHelper = createColumnHelper<WallOfShameItem>();

export function WallOfShameTable({ initialData }: WallOfShameTableProps) {
  const { t: translate, tRich, locale, translateCategory, href: localize } = useI18n();
  const router = useRouter();
  const [search, setSearch] = useState("");
  const [filtersOpen, setFiltersOpen] = useState(false);
  const searchParams = useMemo(() => new URLSearchParams(search), [search]);

  useEffect(() => {
    function syncFromUrl() {
      setSearch(window.location.search);
    }

    syncFromUrl();
    window.addEventListener("popstate", syncFromUrl);
    return () => window.removeEventListener("popstate", syncFromUrl);
  }, []);
  const [uiState, setUiState] = useState<"ready" | "loading" | "error">("ready");

  const retailers = useMemo(
    () => Array.from(new Set(initialData.items.map((item) => item.retailer))).sort(),
    [initialData.items],
  );
  const categories = useMemo(
    () => Array.from(new Set(initialData.items.map((item) => item.category))).sort(),
    [initialData.items],
  );

  // Derive filter and sort state directly from URL search params so reload and Back stay in sync.
  const retailerFilter = useMemo(() => {
    const param = searchParams.get("retailer");
    return param && retailers.includes(param) ? param : "all";
  }, [searchParams, retailers]);

  const categoryFilter = useMemo(() => {
    const param = searchParams.get("category");
    return param && categories.includes(param) ? param : "all";
  }, [searchParams, categories]);

  const sorting = useMemo<SortingState>(() => {
    const rawSort = searchParams.get("sort");
    const rawDir = searchParams.get("dir");
    const id: SortColumnId = isSortColumnId(rawSort) ? rawSort : DEFAULT_SORT_ID;
    const desc =
      rawDir === "asc"
        ? false
        : rawDir === "desc"
          ? true
          : id === "name"
            ? false
            : DEFAULT_SORT_DESC;
    return [{ id, desc }];
  }, [searchParams]);

  const activeSort = sorting[0] ?? { id: DEFAULT_SORT_ID, desc: DEFAULT_SORT_DESC };

  const updateUrlParams = useCallback(
    (next: { retailer: string; category: string; sort: SortColumnId; dir: "asc" | "desc" }) => {
      const address = new URL(window.location.href);
      const params = address.searchParams;

      if (next.retailer === "all") {
        params.delete("retailer");
      } else {
        params.set("retailer", next.retailer);
      }

      if (next.category === "all") {
        params.delete("category");
      } else {
        params.set("category", next.category);
      }

      if (next.sort === DEFAULT_SORT_ID && next.dir === "desc") {
        params.delete("sort");
        params.delete("dir");
      } else {
        params.set("sort", next.sort);
        params.set("dir", next.dir);
      }

      window.history.replaceState(null, "", address);
      setSearch(address.search);
    },
    [],
  );

  const handleSortingChange = useCallback(
    (updater: Updater<SortingState>) => {
      const next = typeof updater === "function" ? updater(sorting) : updater;
      const primary = next[0] ?? { id: DEFAULT_SORT_ID, desc: DEFAULT_SORT_DESC };
      const sortId: SortColumnId = isSortColumnId(primary.id) ? primary.id : DEFAULT_SORT_ID;
      updateUrlParams({
        retailer: retailerFilter,
        category: categoryFilter,
        sort: sortId,
        dir: primary.desc ? "desc" : "asc",
      });
    },
    [sorting, updateUrlParams, retailerFilter, categoryFilter],
  );

  const filteredItems = useMemo(() => {
    return initialData.items.filter((item) => {
      if (retailerFilter !== "all" && item.retailer !== retailerFilter) return false;
      if (categoryFilter !== "all" && item.category !== categoryFilter) return false;
      return true;
    });
  }, [initialData.items, retailerFilter, categoryFilter]);

  const anomalyCount = useMemo(
    () => filteredItems.filter((item) => item.p90_anomaly).length,
    [filteredItems],
  );

  const hasActiveFilters =
    retailerFilter !== "all" ||
    categoryFilter !== "all" ||
    activeSort.id !== DEFAULT_SORT_ID ||
    activeSort.desc !== DEFAULT_SORT_DESC;

  const columns = useMemo(
    () => [
      columnHelper.accessor("name", {
        header: "Product",
        cell: (info) => {
          const row = info.row.original;
          return (
            <div className="min-w-[180px]">
              <Link
                href={`/products/${row.id}`}
                className="inline-flex min-h-[44px] items-center font-medium text-[var(--ink)] underline-offset-4 transition-colors duration-[var(--dur-fast)] ease-[var(--ease-ui)] hover:text-[var(--aqua-deep)] hover:underline"
              >
                {row.name}
              </Link>
              <div className="-mt-1.5 pb-1 text-xs text-[var(--muted)]">
                {row.brand} ({row.retailer}, {row.category})
              </div>
            </div>
          );
        },
      }),
      columnHelper.accessor("weight_delta_pct", {
        header: "Lost Portion",
        cell: (info) => {
          const row = info.row.original;
          return (
            <div className="flex items-center gap-2.5 whitespace-nowrap">
              <LostPortionGlyph
                weightDeltaPct={row.weight_delta_pct}
                productName={row.name}
              />
              <span className="num text-xs font-medium text-[var(--alert)]">
                {row.weight_delta_pct.toFixed(1)}%
              </span>
            </div>
          );
        },
      }),
      columnHelper.accessor((row) => row.weight_delta_pct, {
        id: "old_size",
        header: "Old to New Size",
        cell: (info) => {
          const row = info.row.original;
          return (
            <div className="num whitespace-nowrap text-xs">
              <span className="text-[var(--muted)]">{row.old_size}</span>
              <span className="mx-1.5 text-[var(--muted)]">to</span>
              <span className="font-medium text-[var(--ink)]">{row.new_size}</span>
            </div>
          );
        },
      }),
      columnHelper.accessor("shelf_price", {
        header: "Shelf & Unit",
        cell: (info) => {
          const row = info.row.original;
          return (
            <div className="num whitespace-nowrap text-right">
              <div className="font-medium text-[var(--ink)]">${row.shelf_price.toFixed(2)}</div>
              <div className="text-xs text-[var(--muted)]">
                {formatUnitPrice(row.unit_price_display, row.unit_label, locale)}
              </div>
            </div>
          );
        },
      }),
      columnHelper.accessor("unit_price_inflation_pct", {
        header: "True Unit Inflation",
        cell: (info) => (
          <div className="num whitespace-nowrap text-right font-semibold text-[var(--alert)]">
            +{info.getValue().toFixed(2)}%
          </div>
        ),
      }),
      columnHelper.accessor("p90_anomaly", {
        header: "P90 Anomaly",
        cell: (info) =>
          info.getValue() ? (
            <span className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-[2px] border border-[var(--alert)]/40 bg-[var(--surface-2)] px-2 py-1 text-xs font-medium text-[var(--alert)]">
              <Icon name="shieldAlert" size={14} />
              <span>{translate("wall.badge.p90Breach")}</span>
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-[2px] border border-[var(--hairline-strong)] bg-[var(--surface)] px-2 py-1 text-xs text-[var(--muted)]">
              <Icon name="check" size={14} />
              <span>{translate("wall.badge.withinBand")}</span>
            </span>
          ),
      }),
      columnHelper.display({
        id: "case_link",
        header: () => <span className="sr-only">{translate("shelf.caseFileLink")}</span>,
        cell: (info) => {
          const row = info.row.original;
          return (
            <div className="text-right">
              <Link
                href={`/products/${row.id}`}
                aria-label={`Inspect ${row.name} case file`}
                className="btn-flat whitespace-nowrap px-3 text-xs"
              >
                <span>{translate("wall.action.case")}</span>
                <Icon name="arrowRight" size={14} />
              </Link>
            </div>
          );
        },
      }),
    ],
    [translate, locale],
  );

  const table = useReactTable({
    data: filteredItems,
    columns,
    state: { sorting },
    onSortingChange: handleSortingChange,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  return (
    <div className="space-y-4">
      <div className="hidden flex-wrap items-center justify-between gap-3 sm:flex">
        <p className="max-w-[68ch] text-sm leading-6 text-[var(--muted)]">
          {tRich("wall.intro", {scd2: <GlossaryTerm term="SCD2" />, p90: <GlossaryTerm term="P90" />, treeShap: <GlossaryTerm term="TreeSHAP" />})}
        </p>
        <FreshnessChip freshness={initialData.freshness} />
      </div>

      {initialData.freshness.status === "stale" ? (
        <DataStatePanel
          state="stale"
          title={translate("wall.staleTitle")}
          description={translate("wall.staleDescription")}
        />
      ) : null}

      <button
        type="button"
        className="btn-flat sm:hidden"
        aria-expanded={filtersOpen}
        aria-controls="ledger-filters ledger-sort"
        onClick={() => setFiltersOpen((open) => !open)}
      >
        {locale === "vi" ? (filtersOpen ? "Ẩn bộ lọc" : "Lọc và sắp xếp") : (filtersOpen ? "Hide filters and sort" : "Filters and sort")}
      </button>

      <div id="ledger-filters" className={`${filtersOpen ? "grid" : "hidden"} grid-cols-1 gap-3 sm:grid lg:grid-cols-12`}>
        <div className="panel flex flex-wrap items-center gap-3 p-3 lg:col-span-9">
          <label className="flex min-w-0 flex-1 basis-40 items-center gap-2 text-xs font-medium text-[var(--muted)] sm:flex-initial">
            <span className="shrink-0">{translate("wall.filter.retailerLabel")}</span>
            <select
              aria-label={translate("wall.filter.retailerAria")}
              value={retailerFilter}
              onChange={(e) =>
                updateUrlParams({
                  retailer: e.target.value,
                  category: categoryFilter,
                  sort: isSortColumnId(activeSort.id) ? activeSort.id : DEFAULT_SORT_ID,
                  dir: activeSort.desc ? "desc" : "asc",
                })
              }
              className="min-h-[44px] w-full min-w-0 rounded-[2px] border border-[var(--hairline-strong)] bg-[var(--surface)] px-2.5 py-2 text-base text-[var(--ink)] transition-colors duration-[var(--dur-fast)] ease-[var(--ease-ui)] focus:border-[var(--aqua-deep)] focus:outline-none sm:w-auto"
            >
              <option value="all">{translate("wall.filter.allRetailers")}</option>
              {retailers.map((retailer) => (
                <option key={retailer} value={retailer}>
                  {retailer}
                </option>
              ))}
            </select>
          </label>

          <label className="flex min-w-0 flex-1 basis-40 items-center gap-2 text-xs font-medium text-[var(--muted)] sm:flex-initial">
            <span className="shrink-0">{translate("wall.filter.categoryLabel")}</span>
            <select
              aria-label={translate("wall.filter.categoryAria")}
              value={categoryFilter}
              onChange={(e) =>
                updateUrlParams({
                  retailer: retailerFilter,
                  category: e.target.value,
                  sort: isSortColumnId(activeSort.id) ? activeSort.id : DEFAULT_SORT_ID,
                  dir: activeSort.desc ? "desc" : "asc",
                })
              }
              className="min-h-[44px] w-full min-w-0 rounded-[2px] border border-[var(--hairline-strong)] bg-[var(--surface)] px-2.5 py-2 text-base text-[var(--ink)] transition-colors duration-[var(--dur-fast)] ease-[var(--ease-ui)] focus:border-[var(--aqua-deep)] focus:outline-none sm:w-auto"
            >
              <option value="all">{translate("wall.filter.allCategories")}</option>
              {categories.map((category) => (
                <option key={category} value={category}>
                  {translateCategory(category)}
                </option>
              ))}
            </select>
          </label>

          {hasActiveFilters ? (
            <button
              type="button"
              onClick={() =>
                updateUrlParams({
                  retailer: "all",
                  category: "all",
                  sort: DEFAULT_SORT_ID,
                  dir: "desc",
                })
              }
              className="btn-flat text-xs"
            >
              <Icon name="reset" size={14} />
              <span>{translate("wall.filter.reset")}</span>
            </button>
          ) : null}

        </div>

        <div className="panel flex items-center justify-between gap-4 px-4 py-3 text-xs lg:col-span-3">
          <div>
            <div className="text-[var(--muted)]">{translate("wall.stats.trackedSkus")}</div>
            <div className="num mt-0.5 text-base font-semibold text-[var(--aqua-deep)]">
              {filteredItems.length}
              <span className="ml-1 text-xs font-normal text-[var(--muted)]">
                of {initialData.items.length}
              </span>
            </div>
          </div>
          <div className="text-right">
            <div className="text-[var(--muted)]">{translate("wall.stats.p90Breaches")}</div>
            <div className="num mt-0.5 text-base font-semibold text-[var(--alert)]">
              {anomalyCount}
            </div>
          </div>
        </div>
      </div>

      {uiState === "loading" ? (
        <DataStatePanel
          state="loading"
          title={translate("wall.snapshotsLoadingTitle")}
          description="Querying normalized unit price series and P90 anomaly status."
        />
      ) : uiState === "error" ? (
        <DataStatePanel
          state="error"
          title={translate("wall.errorTitle")}
          description="The data feed did not respond. Try again."
          onRetry={() => setUiState("ready")}
        />
      ) : filteredItems.length === 0 ? (
        <DataStatePanel
          state="empty"
          title={translate("wall.emptyTitle")}
          description="Reset retailer or category filters to view all tracked shrinkflation events."
          onRetry={() =>
            updateUrlParams({
              retailer: "all",
              category: "all",
              sort: DEFAULT_SORT_ID,
              dir: "desc",
            })
          }
        />
      ) : (
        <>
          {/* Compact mobile ledger below 640px prevents horizontal scrolling at 320px and 375px. */}
          <div className="space-y-3 sm:hidden">
            <div id="ledger-sort" className={`${filtersOpen ? "flex" : "hidden"} panel items-center gap-2 p-2.5`}>
              <label className="flex min-w-0 flex-1 items-center gap-2 text-xs font-medium text-[var(--muted)]">
                <span className="shrink-0">{translate("wall.sort.label")}</span>
                <select
                  aria-label={translate("wall.sort.aria")}
                  value={activeSort.id}
                  onChange={(e) => {
                    const nextId = isSortColumnId(e.target.value)
                      ? e.target.value
                      : DEFAULT_SORT_ID;
                    updateUrlParams({
                      retailer: retailerFilter,
                      category: categoryFilter,
                      sort: nextId,
                      dir: nextId === "name" ? "asc" : "desc",
                    });
                  }}
                  className="min-h-[44px] w-full min-w-0 rounded-[2px] border border-[var(--hairline-strong)] bg-[var(--surface)] px-2 py-2 text-base text-[var(--ink)] focus:border-[var(--aqua-deep)] focus:outline-none"
                >
                  {SORTABLE_OPTIONS.map((option) => (
                    <option key={option.id} value={option.id}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </label>

              <button
                type="button"
                aria-label={`Sort direction: ${activeSort.desc ? "descending" : "ascending"}`}
                onClick={() =>
                  updateUrlParams({
                    retailer: retailerFilter,
                    category: categoryFilter,
                    sort: isSortColumnId(activeSort.id) ? activeSort.id : DEFAULT_SORT_ID,
                    dir: activeSort.desc ? "asc" : "desc",
                  })
                }
                className="btn-flat shrink-0 px-3 text-xs"
              >
                <Icon name={activeSort.desc ? "arrowDown" : "arrowUp"} size={14} />
                <span className="num">{activeSort.desc ? "Desc" : "Asc"}</span>
              </button>
            </div>

            <ul className="space-y-2.5" aria-label={translate("wall.mobile.ledgerAria")}>
              {table.getRowModel().rows.map((row) => {
                const item = row.original;
                return (
                  <li key={row.id} className="panel p-3.5">
                    <div className="flex items-start justify-between gap-2.5">
                      <div className="flex min-w-0 items-start gap-2.5">
                        <div className="pt-1">
                          <LostPortionGlyph
                            weightDeltaPct={item.weight_delta_pct}
                            productName={item.name}
                          />
                        </div>
                        <div className="min-w-0">
                          <Link
                            href={`/products/${item.id}`}
                            className="inline-flex min-h-[44px] -my-2 items-center py-2 text-sm font-semibold leading-5 text-[var(--ink)] underline-offset-4 hover:text-[var(--aqua-deep)] hover:underline"
                          >
                            {item.name}
                          </Link>
                          <div className="mt-0.5 text-xs text-[var(--muted)]">
                            {item.brand}, {item.retailer}
                          </div>
                        </div>
                      </div>

                      <div className="shrink-0 text-right">
                        <div className="num text-sm font-semibold text-[var(--alert)]">
                          +{item.unit_price_inflation_pct.toFixed(2)}%
                        </div>
                        <div className="num text-xs text-[var(--muted)]">
                          {translate("wall.mobile.volDelta", { pct: item.weight_delta_pct.toFixed(1) })}
                        </div>
                      </div>
                    </div>

                    <div className="mt-3 grid grid-cols-2 gap-2 border-t border-[var(--hairline)] pt-2.5 text-xs">
                      <div className="min-w-0">
                        <div className="text-[var(--muted)]">{translate("wall.col.oldToNew")}</div>
                        <div className="num mt-0.5 font-medium text-[var(--ink)]">
                          <span className="whitespace-nowrap">{item.old_size}</span> to <span className="whitespace-nowrap">{item.new_size}</span>
                        </div>
                      </div>
                      <div className="min-w-0 text-right">
                        <div className="text-[var(--muted)]">{translate("wall.col.shelfAndUnit")}</div>
                        <div className="num mt-0.5 font-medium text-[var(--ink)]">
                          ${item.shelf_price.toFixed(2)}
                        </div>
                        <div className="num text-[var(--muted)]">
                          {formatUnitPrice(item.unit_price_display, item.unit_label, locale)}
                        </div>
                      </div>
                    </div>

                    <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--hairline)] pt-2.5">
                      {item.p90_anomaly ? (
                        <span className="inline-flex items-center gap-1 rounded-[2px] border border-[var(--alert)]/40 bg-[var(--surface-2)] px-2 py-1 text-xs font-medium text-[var(--alert)]">
                          <Icon name="shieldAlert" size={14} />
                          <span>{translate("wall.badge.p90Breach")}</span>
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 rounded-[2px] border border-[var(--hairline-strong)] bg-[var(--surface)] px-2 py-1 text-xs text-[var(--muted)]">
                          <Icon name="check" size={14} />
                          <span>{translate("wall.badge.withinBand")}</span>
                        </span>
                      )}

                      <Link
                        href={`/products/${item.id}`}
                        className="btn-flat px-3 text-xs font-medium text-[var(--aqua-deep)]"
                      >
                        <span>{translate("spot.inspectCase")}</span>
                        <Icon name="arrowRight" size={14} />
                      </Link>
                    </div>
                  </li>
                );
              })}
            </ul>
          </div>

          {/* Dense sortable ledger table for 640px and above. */}
          <div className="panel hidden overflow-hidden sm:block">
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-sm">
                <thead className="border-b border-[var(--hairline-strong)] bg-[var(--surface-2)] text-xs text-[var(--muted)]">
                  {table.getHeaderGroups().map((headerGroup) => (
                    <tr key={headerGroup.id}>
                      {headerGroup.headers.map((header) => {
                        const sorted = header.column.getIsSorted();
                        const canSort = header.column.getCanSort();
                        const alignRight =
                          header.column.id === "shelf_price" ||
                          header.column.id === "unit_price_inflation_pct" ||
                          header.column.id === "case_link";

                        return (
                          <th
                            key={header.id}
                            aria-sort={
                              sorted === "asc"
                                ? "ascending"
                                : sorted === "desc"
                                  ? "descending"
                                  : canSort
                                    ? "none"
                                    : undefined
                            }
                            className={`px-3 py-1 font-medium ${alignRight ? "text-right" : "text-left"}`}
                          >
                            {header.isPlaceholder ? null : canSort ? (
                              <button
                                type="button"
                                onClick={header.column.getToggleSortingHandler()}
                                className={`inline-flex min-h-[44px] items-center gap-1.5 whitespace-nowrap transition-colors duration-[var(--dur-fast)] ease-[var(--ease-ui)] hover:text-[var(--ink)] ${
                                  sorted ? "font-semibold text-[var(--aqua-deep)]" : ""
                                }`}
                              >
                                {flexRender(header.column.columnDef.header, header.getContext())}
                                <Icon
                                  name={
                                    sorted === "asc"
                                      ? "arrowUp"
                                      : sorted === "desc"
                                        ? "arrowDown"
                                        : "arrowUpDown"
                                  }
                                  size={14}
                                />
                              </button>
                            ) : (
                              flexRender(header.column.columnDef.header, header.getContext())
                            )}
                          </th>
                        );
                      })}
                    </tr>
                  ))}
                </thead>
                <tbody>
                  {table.getRowModel().rows.map((row, rowIndex) => (
                    <tr
                      key={row.id}
                      onClick={(e) => {
                        if ((e.target as HTMLElement).closest("a, button")) return;
                        router.push(localize(`/products/${row.original.id}`));
                      }}
                      className={`cursor-pointer border-b border-[var(--hairline)] transition-colors duration-[var(--dur-fast)] ease-[var(--ease-ui)] hover:bg-[var(--surface-2)] ${
                        rowIndex % 2 === 1 ? "bg-[var(--surface-2)]/40" : "bg-[var(--surface)]"
                      }`}
                    >
                      {row.getVisibleCells().map((cell) => (
                        <td key={cell.id} className="px-3 py-2 align-middle">
                          {flexRender(cell.column.columnDef.cell, cell.getContext())}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
