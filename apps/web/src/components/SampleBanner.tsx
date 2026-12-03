"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Icon } from "@/components/Icon";

interface SampleBannerProps {
  visible: boolean;
}

export function SampleBanner({ visible }: SampleBannerProps) {
  const pathname = usePathname();
  if (!visible || pathname === "/history") return null;

  return (
    <div
      role="status"
      className="border-b border-[var(--hairline)] bg-[var(--surface-2)] px-4 py-2 text-xs text-[var(--ink)]"
    >
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2">
        <div className="flex items-start gap-2 sm:items-center">
          <Icon name="info" size={16} className="mt-0.5 shrink-0 text-[var(--aqua-deep)] sm:mt-0" />
          <span>
            <strong className="font-semibold text-[var(--aqua-deep)]">Sample data:</strong>{" "}
            Catalog products, brands, retailers, and figures are fictional sample data. Only the
            opening Ho Chi Minh City bowl story is a real observation, illustrated.
          </span>
        </div>
        <Link
          href="/about#disclaimer"
          className="inline-flex min-h-[44px] -my-2 items-center px-1 text-xs font-medium text-[var(--aqua-deep)] underline underline-offset-4 hover:text-[var(--ink)]"
        >
          Sources and disclaimer
        </Link>
      </div>
    </div>
  );
}
