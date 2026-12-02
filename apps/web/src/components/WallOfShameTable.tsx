"use client";

import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  useReactTable,
  type SortingState,
} from "@tanstack/react-table";
import { DataStatePanel } from "@/components/DataStatePanel";
import { FreshnessChip } from "@/components/FreshnessChip";
import { GlossaryTerm } from "@/components/GlossaryTerm";
import { Icon } from "@/components/Icon";
import type { WallOfShameItem, WallOfShameResponse } from "@/lib/types";

interface WallOfShameTableProps {
  initialData: WallOfShameResponse;
}

const columnHelper = createColumnHelper<WallOfShameItem>();

export function WallOfShameTable({ initialData }: WallOfShameTableProps) {
  const router = useRouter();
  const [retailerFilter, setRetailerFilter] = useState<string>("all");
  const [categoryFilter, setCategoryFilter] = useState<string>("all");
  const [sorting, setSorting] = useState<SortingState>([
    { id: "unit_price_inflation_pct", desc: true },
  ]);
  const [uiState, setUiState] = useState<"ready" | "loading" | "error">("ready");

  const retailers = useMemo(
    () => Array.from(new Set(initialData.items.map((i) => i.retailer))).sort(),
    [initialData.items],
  );
  const categories = useMemo(
    () => Array.from(new Set(initialData.items.map((i) => i.category))).sort(),
    [initialData.items],
  );

  const filteredItems = useMemo(() => {
    return initialData.items.filter((item) => {
      if (retailerFilter !== "all" && item.retailer !== retailerFilter) return false;
      if (categoryFilter !== "all" && item.category !== categoryFilter) return false;
      return true;
    });
  }, [initialData.items, retailerFilter, categoryFilter]);

  const columns = useMemo(
    () => [
      columnHelper.accessor("name", {
        header: "Product",
        cell: (info) => {
          const row = info.row.original;
          return (
            <div className="min-w-[180px]">
              <div className="font-medium text-[var(--text)]">{row.name}</div>
              <div className="text-[11px] text-[var(--text-muted)]">
                {row.brand} ({row.retailer}, {row.category})
              </div>
            </div>
          );
        },
      }),
      columnHelper.accessor("weight_delta_pct", {
        header: "Old to New Size",
        cell: (info) => {
          const row = info.row.original;
          return (
            <div className="num whitespace-nowrap">
              <span>{row.old_size}</span>
              <span className="mx-1.5 text-[var(--text-muted)]">to</span>
              <span className="text-[var(--alert)]">{row.new_size}</span>
              <div className="text-[11px] text-[var(--text-muted)]">
                {row.weight_delta_pct.toFixed(2)}%
              </div>
            </div>
          );
        },
      }),
      columnHelper.accessor("shelf_price", {
        header: "Shelf Price",
        cell: (info) => {
          const row = info.row.original;
          return (
            <div className="num text-right whitespace-nowrap">
              <div>${row.shelf_price.toFixed(2)}</div>
              <div className="text-[11px] text-[var(--text-muted)]">
                ${row.unit_price_display.toFixed(4)} {row.unit_label}
              </div>
            </div>
          );
        },
      }),
      columnHelper.accessor("unit_price_inflation_pct", {
        header: "True Unit Inflation",
        cell: (info) => (
          <div className="num text-right font-semibold text-[var(--alert)]">
            +{info.getValue().toFixed(2)}%
          </div>
        ),
      }),
      columnHelper.accessor("p90_anomaly", {
        header: "P90 Anomaly",
        cell: (info) =>
          info.getValue() ? (
            <span className="inline-flex items-center gap-1 rounded-[2px] border border-[var(--alert)]/40 bg-[var(--bg)] px-2 py-0.5 text-[11px] font-medium text-[var(--alert)]">
              <Icon name="shieldAlert" size={16} />
              <span>P90 Breach</span>
            </span>
          ) : (
            <span className="inline-flex items-center gap-1 rounded-[2px] border border-[var(--border)] bg-[var(--bg)] px-2 py-0.5 text-[11px] text-[var(--text-muted)]">
              <Icon name="check" size={16} />
              <span>Within Band</span>
            </span>
          ),
      }),
    ],
    [],
  );

  const table = useReactTable({
    data: filteredItems,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold tracking-tight text-[var(--text)]">
            Shrinkflation Wall of Shame
          </h1>
          <p className="mt-1 text-xs text-[var(--text-muted)]">
            Package size reductions tracked via <GlossaryTerm term="SCD2" /> and flagged against calibrated{" "}
            <GlossaryTerm term="P90" /> upper bounds. Select any row to inspect its 14-day fan chart and{" "}
            <GlossaryTerm term="TreeSHAP" /> drivers.
          </p>
        </div>
        <FreshnessChip freshness={initialData.freshness} />
      </div>

      {initialData.freshness.status === "stale" ? (
        <DataStatePanel
          state="stale"
          title="Feed is stale"
          description="Showing the latest available snapshot while ingestion catches up."
        />
      ) : null}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-12">
        <div className="panel flex flex-wrap items-center gap-3 p-3 sm:col-span-9">
          <label className="flex items-center gap-2 text-xs text-[var(--text-muted)]">
            <span>Retailer</span>
            <select
              value={retailerFilter}
              onChange={(e) => setRetailerFilter(e.target.value)}
              className="rounded-[2px] border border-[var(--border)] bg-[var(--bg)] px-2 py-1 text-xs text-[var(--text)]"
            >
              <option value="all">All retailers</option>
              {retailers.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>
          </label>

          <label className="flex items-center gap-2 text-xs text-[var(--text-muted)]">
            <span>Category</span>
            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="rounded-[2px] border border-[var(--border)] bg-[var(--bg)] px-2 py-1 text-xs text-[var(--text)]"
            >
              <option value="all">All categories</option>
              {categories.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="panel flex items-center justify-between px-3 py-2 text-xs sm:col-span-3">
          <span className="text-[var(--text-muted)]">Flagged SKUs</span>
          <span className="num text-base font-semibold text-[var(--accent)]">
            {filteredItems.length}
          </span>
        </div>
      </div>

      {uiState === "loading" ? (
        <DataStatePanel
          state="loading"
          title="Loading retail snapshots"
          description="Querying normalized unit-price series and P90 anomaly status."
        />
      ) : uiState === "error" ? (
        <DataStatePanel
          state="error"
          title="Could not load Wall of Shame"
          description="The API returned an unexpected error. Retry or verify NEXT_PUBLIC_API_URL."
          onRetry={() => setUiState("ready")}
        />
      ) : filteredItems.length === 0 ? (
        <DataStatePanel
          state="empty"
          title="No SKUs match these filters"
          description="Reset retailer or category filters to view all tracked shrinkflation events."
          onRetry={() => {
            setRetailerFilter("all");
            setCategoryFilter("all");
          }}
        />
      ) : (
        <div className="panel overflow-hidden">
          <div className="max-h-[560px] overflow-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead className="sticky top-0 z-10 border-b border-[var(--border-strong)] bg-[var(--bg)] text-[var(--text-muted)]">
                {table.getHeaderGroups().map((headerGroup) => (
                  <tr key={headerGroup.id}>
                    {headerGroup.headers.map((header) => {
                      const sorted = header.column.getIsSorted();
                      return (
                        <th key={header.id} className="px-3 py-2.5 font-medium">
                          <button
                            type="button"
                            onClick={header.column.getToggleSortingHandler()}
                            className="inline-flex items-center gap-1 hover:text-[var(--text)]"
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
                              size={16}
                            />
                          </button>
                        </th>
                      );
                    })}
                  </tr>
                ))}
              </thead>
              <tbody>
                {table.getRowModel().rows.map((row) => (
                  <tr
                    key={row.id}
                    tabIndex={0}
                    onClick={() => router.push(`/products/${row.original.id}`)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        router.push(`/products/${row.original.id}`);
                      }
                    }}
                    className="cursor-pointer border-b border-[var(--border)] transition-colors hover:bg-[var(--bg)] focus-visible:bg-[var(--bg)] focus-visible:outline-none"
                  >
                    {row.getVisibleCells().map((cell) => (
                      <td key={cell.id} className="px-3 py-2.5 align-middle">
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
