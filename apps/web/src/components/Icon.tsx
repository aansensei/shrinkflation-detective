"use client";

import type { ComponentType } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  ArrowUpDown,
  Briefcase,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Code2,
  Download,
  ExternalLink,
  Eye,
  Globe,
  Info,
  LineChart,
  Moon,
  Pause,
  Play,
  Receipt,
  RotateCcw,
  Ruler,
  Scale,
  Search,
  ShieldAlert,
  Sun,
  Table2,
  X,
} from "lucide-react";

const ICON_MAP = {
  activity: Activity,
  alert: AlertTriangle,
  arrowDown: ArrowDown,
  arrowLeft: ArrowLeft,
  arrowRight: ArrowRight,
  arrowUp: ArrowUp,
  arrowUpDown: ArrowUpDown,
  briefcase: Briefcase,
  check: CheckCircle2,
  chevronLeft: ChevronLeft,
  chevronRight: ChevronRight,
  clock: Clock,
  code: Code2,
  download: Download,
  externalLink: ExternalLink,
  eye: Eye,
  globe: Globe,
  info: Info,
  lineChart: LineChart,
  moon: Moon,
  pause: Pause,
  play: Play,
  receipt: Receipt,
  reset: RotateCcw,
  ruler: Ruler,
  scale: Scale,
  search: Search,
  shieldAlert: ShieldAlert,
  sun: Sun,
  table: Table2,
  close: X,
} as const satisfies Record<
  string,
  ComponentType<{ size?: number; strokeWidth?: number; className?: string; "aria-hidden"?: boolean }>
>;

export type IconName = keyof typeof ICON_MAP;
export type IconSize = 14 | 16 | 18 | 20 | 24;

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
