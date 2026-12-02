"use client";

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
      className="border-b border-[var(--border-strong)] bg-[var(--surface)] px-4 py-2 text-xs text-[var(--text)]"
    >
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Icon name="info" size={16} className="text-[var(--accent)] shrink-0" />
          <span>
            <strong className="text-[var(--accent)]">Sample data:</strong>{" "}
            Displaying deterministic fictional brands and prices. Set{" "}
            <code className="num text-[var(--text-muted)]">NEXT_PUBLIC_USE_MOCK_DATA=false</code>{" "}
            to connect the live FastAPI service.
          </span>
        </div>
      </div>
    </div>
  );
}
