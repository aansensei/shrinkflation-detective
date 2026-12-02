"use client";

import { useEffect, useRef, useState } from "react";
import * as echarts from "echarts";
import type { EChartsOption } from "echarts";
import { Icon } from "@/components/Icon";

export interface ChartTableColumn {
  key: string;
  label: string;
  numeric?: boolean;
}

interface EChartBoxProps {
  title: string;
  source: string;
  option: EChartsOption;
  height?: number;
  tableColumns: ChartTableColumn[];
  tableRows: Array<Record<string, string | number>>;
}

export function EChartBox({
  title,
  source,
  option,
  height = 300,
  tableColumns,
  tableRows,
}: EChartBoxProps) {
  const [showTable, setShowTable] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (showTable || !containerRef.current) return;
    const chart = echarts.init(containerRef.current, undefined, { renderer: "canvas" });
    chart.setOption(option);

    const observer = new ResizeObserver(() => {
      chart.resize();
    });
    observer.observe(containerRef.current);

    return () => {
      observer.disconnect();
      chart.dispose();
    };
  }, [option, showTable]);

  return (
    <section className="panel p-4">
      <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-[var(--text)]">{title}</h2>
          <p className="mt-0.5 text-xs text-[var(--text-muted)]">Source: {source}</p>
        </div>
        <button
          type="button"
          onClick={() => setShowTable((prev) => !prev)}
          className="btn-flat shrink-0"
          aria-pressed={showTable}
        >
          <Icon name={showTable ? "lineChart" : "table"} size={16} />
          <span>{showTable ? "Chart" : "Table"}</span>
        </button>
      </div>

      {showTable ? (
        <div className="overflow-x-auto border border-[var(--border)]">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-[var(--border)] bg-[var(--bg)] text-[var(--text-muted)]">
                {tableColumns.map((col) => (
                  <th
                    key={col.key}
                    className={`px-3 py-2 font-medium ${col.numeric ? "text-right" : "text-left"}`}
                  >
                    {col.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {tableRows.map((row, idx) => (
                <tr key={idx} className="border-b border-[var(--border)] last:border-b-0">
                  {tableColumns.map((col) => (
                    <td
                      key={col.key}
                      className={`px-3 py-2 ${col.numeric ? "num text-right" : "text-left"}`}
                    >
                      {row[col.key]}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div
          ref={containerRef}
          style={{ height }}
          className="w-full"
          role="img"
          aria-label={title}
        />
      )}
    </section>
  );
}
