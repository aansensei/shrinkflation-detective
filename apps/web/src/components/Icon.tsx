"use client";

import type { ComponentType } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowDown,
  ArrowLeft,
  ArrowUp,
  ArrowUpDown,
  CheckCircle2,
  Clock,
  Info,
  LineChart,
  Search,
  ShieldAlert,
  Table2,
  X,
} from "lucide-react";

const ICON_MAP = {
  activity: Activity,
  alert: AlertTriangle,
  arrowDown: ArrowDown,
  arrowLeft: ArrowLeft,
  arrowUp: ArrowUp,
  arrowUpDown: ArrowUpDown,
  check: CheckCircle2,
  clock: Clock,
  info: Info,
  lineChart: LineChart,
  search: Search,
  shieldAlert: ShieldAlert,
  table: Table2,
  close: X,
} as const satisfies Record<string, ComponentType<{ size?: number; strokeWidth?: number; className?: string; "aria-hidden"?: boolean }>>;

export type IconName = keyof typeof ICON_MAP;
export type IconSize = 16 | 20 | 24;

interface IconProps {
  name: IconName;
  size?: IconSize;
  className?: string;
  decorative?: boolean;
  label?: string;
}

export function Icon({
  name,
  size = 16,
  className,
  decorative = true,
  label,
}: IconProps) {
  const Component = ICON_MAP[name];
  if (decorative) {
    return (
      <Component
        size={size}
        strokeWidth={1.75}
        className={className}
        aria-hidden={true}
      />
    );
  }
  return (
    <span role="img" aria-label={label ?? name} className="inline-flex items-center">
      <Component size={size} strokeWidth={1.75} className={className} aria-hidden={true} />
    </span>
  );
}
